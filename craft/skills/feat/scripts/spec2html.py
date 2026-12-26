#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["jsonschema>=4.18", "markdown-it-py>=3", "pyyaml>=6"]
# ///
"""Render a spec as one HTML page in a temp folder, so a human can check the plan.

The page reads top-down for someone new to the context: the goal in a line, the brief as label → point
rows, a map of the system with the changed parts lit, contract cards, the acceptance table. Everything
else is folded under "Details for the build". On the right, a tick per part the reader approves and
their comments on selected text. The script waits until they submit, then prints `Approved: <item>` or
the comments.

Usage: uv run spec2html.py .craft/draft/<item>.md [--no-open]
       uv run spec2html.py .craft/draft/<item>.md --out FILE     # a read-only page, no waiting
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "arch" / "scripts"))
import arch2html  # noqa: E402 — the component map
from html_utils import esc, fill, inline, md, pill, section, write  # noqa: E402
from md_utils import split_frontmatter, split_sections  # noqa: E402
from review_server import CLAUDE, serve  # noqa: E402

ARCHITECTURE_FILE = ".craft/architecture.yaml"
KEY_KINDS = {"schema", "data-writer", "data-copy", "api", "event"}
CONTRACT = re.compile(r"(?:\*\*)?(C\d+)\s+([\w-]+)\s*:\s*(?:\*\*)?\s*(.*)", re.S)
LABELED = re.compile(r"[-*]\s+\*\*(.+?):?\*\*:?\s*(.*)")


def subsections(text):
    """Split on ### headings outside code fences: [(title, md)], the untitled lead first."""
    out, fence = [["", []]], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fence = not fence
        m = None if fence else re.match(r"###\s+(.+?)\s*$", line)
        if m:
            out.append([m.group(1), []])
            continue
        out[-1][1].append(line)
    return [(t, "\n".join(b).strip()) for t, b in out if t or "\n".join(b).strip()]


def join_subsections(parts):
    return "\n\n".join(f"### {t}\n\n{b}" if t else b for t, b in parts)


def bullets(text):
    """Top-level list items as (text after the marker, dedented body), or None if the text isn't a list."""
    items = []
    for line in (text or "").splitlines():
        if re.match(r"[-*]\s", line):
            items.append([line[2:].strip(), []])
        elif items and (not line.strip() or line[:1].isspace()):
            items[-1][1].append(line)
        elif line.strip():
            return None
    out = []
    for head, body in items:
        lines = "\n".join(body).strip("\n").splitlines()
        pad = min((len(l) - len(l.lstrip()) for l in lines if l.strip()), default=0)
        out.append((head, "\n".join(l[pad:] for l in lines).strip()))
    return out or None


def labeled(text):
    """`- **Label:** text` items as {label lowercased: (label, md)} in order; None if not that shape."""
    out = {}
    for head, body in bullets(text) or []:
        m = LABELED.match("- " + head)
        if not m:
            return None
        out[m[1].strip().lower()] = (m[1].strip(), "\n\n".join(x for x in (m[2].strip(), body) if x))
    return out or None


def contract_card(text):
    m = CONTRACT.match(text)
    kind = m[2].lower() if m else ""
    what, _, why = (m[3] if m else text).partition(" — ")
    head = f'<div class="item-head"><span class="id">{esc(m[1])}</span>{pill(kind, "chip")}</div>' if m else ""
    return kind, (f'<div class="item {"red" if kind in KEY_KINDS else "yellow"}">{head}<div class="what">{inline(what)}</div>'
                  + (f'<div class="consequence">{inline(why)}</div>' if why else "") + "</div>")


def contract_cards(text):
    items = [" ".join([h, *b.split()]) for h, b in bullets(text) or []] or [text]
    cards = [contract_card(i) for i in items]
    key = [c for k, c in cards if k in KEY_KINDS]
    other = [c for k, c in cards if k not in KEY_KINDS]
    out = f'<h3>Data &amp; API — review first</h3><div class="cards">{"".join(key)}</div>' if key else ""
    if other:
        out += f'<h3>{"Other" if key else "All"}</h3><div class="cards">{"".join(other)}</div>'
    return len(cards), out


LINK = re.compile(r"`?(->|-x)\s*([\w.-]+)`?\s*[:—-]*\s*(.*)", re.S)


def changed_components(text):
    """'Changed components' as [{name, inside, change, new, links, extra}], or None if it isn't that list.
    `- **core** (what changes)`; `- **voice** [its main parts] (new: what it does)` for a new component. Nested: `-> other: how` adds or
    alters a link, `-x other` removes one; anything else is `extra`, which the map can't show."""
    out = []
    for head, body in bullets(text) or []:
        m = re.match(r"\*\*(.+?)\*\*\s*(?:\[([^\]]*)\])?\s*(.*)", head, re.S)
        if not m:
            return None
        change = re.sub(r"^\((.*)\)$", r"\1", m[3].strip(" -—:"), flags=re.S).strip()
        new = re.match(r"new\s*(?::\s*|$)", change, re.I)
        links, extra = {}, []
        for h, b in bullets(body) or []:
            link = LINK.match(h)
            if link:
                links[(m[1].strip(), link[2])] = (" ".join([link[3], *b.split()]).strip().replace("`", ""), link[1] == "-x")
            else:
                extra.append(h)
        out.append({"name": m[1].strip(), "inside": as_items((m[2] or "").replace("`", "")), "change": change[new.end():] if new else change, "new": bool(new), "links": links, "extra": extra})
    return out or None


def repo_root(start):
    r = subprocess.run(["git", "-C", str(start), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return Path(r.stdout.strip()) if r.returncode == 0 else None


def as_items(v):
    return [x.strip() for x in (v or "").strip("[]").split(",") if x.strip()]


class Spec:
    def __init__(self, path):
        self.fm, text = split_frontmatter(path.read_text(encoding="utf-8"))
        self.title, self.sections = split_sections(text)

    def take(self, pattern):
        """Remove and return the first ## section whose title matches."""
        for s in self.sections:
            if re.search(pattern, s["title"], re.I):
                self.sections.remove(s)
                return s["md"]
        return None

    def take_sub(self, pattern):
        """Remove and return the first ### subsection, in any section, whose title matches."""
        for s in self.sections:
            parts = subsections(s["md"])
            for i, (t, body) in enumerate(parts):
                if t and re.search(pattern, t, re.I):
                    s["md"] = join_subsections(parts[:i] + parts[i + 1:])
                    return body
        return None


def review_panel(checks, unsettled, state, revision):
    """The right-hand ticks and comments. A tick is kept per part and its text, so a revision clears only what changed."""
    rows = "".join(f'<li><label><input type="checkbox" value="{key}"></label><a href="#{anchor}">{esc(label)}</a></li>'
                   for anchor, label, key in checks)
    data = json.dumps({**state, "revision": revision, "ask": bool(CLAUDE)}, ensure_ascii=False).replace("<", "\\u003c")
    return (f'<aside class="checks"{" data-unsettled" if unsettled else ""}><h3>Your review</h3><ul>{rows}</ul>'
            f'<ul class="comments"></ul><button class="submit" disabled>Approve</button><p></p></aside>'
            f'<script type="application/json" id="review-state">{data}</script>'
            f'<script>{Path(__file__).with_name("review.js").read_text(encoding="utf-8")}</script>')


def tick_key(anchor, text):
    return f"{anchor}:{hashlib.sha256(text.encode()).hexdigest()[:12]}"


def page_body(path, state=None, revision=None):
    """(title, html, tick keys needed to approve or None if unsettled, what the change map lacks).
    Without `state` the page is read-only."""
    spec = Spec(path)
    fm = spec.fm
    targets = as_items(fm.get("target"))

    brief_md = spec.take(r"review brief") or ""
    brief = labeled(brief_md)
    acceptance = spec.take(r"acceptance")
    questions = spec.take_sub(r"open questions?")
    components_md = spec.take_sub(r"(changed|affected) components")

    def pop(name):
        return brief.pop(name)[1] if brief and name in brief else None

    goal, approach, diagram, contracts_md = pop("goal"), pop("approach"), pop("diagram"), pop("contract changes")
    pop("impact")  # the change map says it better

    # header: the title, the goal in a line, the facts
    meta = [pill("blocked", "red")] if fm.get("blocked") else []
    meta += [pill(f"priority {fm['priority']}", "yellow")] if fm.get("priority") else []
    if fm.get("depends_on"):
        meta.append(f'<span class="muted">needs {esc(", ".join(as_items(fm["depends_on"])))} first</span>')
    if fm.get("updated"):
        meta.append(f'<span class="muted">updated {esc(fm["updated"])}</span>')
    out = [f'<header class="narrow"><div class="kicker">Spec review</div><h1>{esc(spec.title or path.name)}</h1>'
           + (f'<div class="lead">{md(goal)}</div>' if goal else "")
           + f'<div class="meta">{"".join(meta)}</div></header><main class="narrow{" with-checks" if state else ""}"><div>']

    # unsettled: shown first, and the page can't be approved
    unsettled = [f"<li><b>Blocked:</b> {esc(fm['blocked'])}</li>"] if fm.get("blocked") else []
    if questions:
        unsettled += [f"<li>{inline(h)}{md(b) if b else ''}</li>" for h, b in bullets(questions) or []] \
            or [f"<li>{md(questions)}</li>"]
    if unsettled:
        out.append(f'<div class="problems warn"><b>Settle before approving</b><ul>{"".join(unsettled)}</ul></div>')
    checks = []  # (anchor, label, source text): what the reader ticks off

    # the brief as label → point rows
    rows = f"<dt>Approach</dt><dd>{md(approach)}</dd>" if approach else ""
    rows += "".join(f"<dt>{esc(label)}</dt><dd>{md(body)}</dd>" for label, body in (brief or {}).values())
    if brief is None and brief_md:
        rows = f'<dd class="full">{md(brief_md)}</dd>'
    if rows:
        out.append(f'<div class="card brief" id="brief"><h2>In short</h2><dl class="rows">{rows}</dl></div>')
        checks.append(("brief", "Approach, decisions, risks", tick_key("brief", brief_md)))
    if diagram:
        out.append(section("How it works", md(diagram)))

    # the change map: what is new, what changes and through which links
    arch_file = (repo_root(path.parent) or path.parent) / ARCHITECTURE_FILE
    m = arch2html.Architecture(yaml.safe_load(arch_file.read_text(encoding="utf-8")) or {}) if arch_file.exists() else None
    items = changed_components(components_md) if components_md else None
    changes = {c["name"]: c["change"].replace("`", "") for c in items or [] if c["change"]}
    links = {k: v for c in items or [] for k, v in c["links"].items()}
    inside = {c["name"]: c["inside"] for c in items or [] if c["inside"]}
    map_html, gaps = "", []
    if m and m.components:
        impact = arch2html.Impact(m, targets, links, changes, inside)
        map_html = impact.html()
        gaps = [f"{t}: say what changes in it, `- **{t}** (<what changes>)`" for t in targets if t not in changes]
        gaps += [f"{c['name']}: not in `target:`, so the map leaves it out; add it there or drop it" for c in items or [] if c["name"] not in targets]
        gaps += [f"{c['name']}: only links go under a component; drop `{x[:60]}`" for c in items or [] for x in c["extra"]]
        gaps += [f"{n}: new; name its main parts, `- **{n}** [<part>, <part>] (new: <what it does>)`"
                 for k, n in sorted(impact.new) if k == "c" and n not in inside]
        gaps += [f"{n}: new, but linked to nothing; add `-> <component or external>: <protocol>: <actions>`" for n in impact.unlinked()]
        gaps += [f"{a} -> {b}: label it `<protocol>: <actions>`, e.g. `https: speech to text and back`"
                 for (a, b), (label, removed) in links.items() if not removed and not re.match(r"[^:]+:\s+\S", label)]
    if components_md and not (map_html and items):  # nothing to draw it on, or not the expected list
        map_html += f'<div class="card">{md(components_md)}</div>'
    if map_html:
        out.append(section("Changed components", map_html, anchor="map"))
        checks.append(("map", "Changed components", tick_key("map", f"{components_md} {targets}")))

    if contracts_md:
        n_contracts, contracts_html = contract_cards(contracts_md)
        out.append(section("Contract changes", contracts_html, n_contracts, anchor="contracts"))
        checks.append(("contracts", f"Contract changes ({n_contracts})", tick_key("contracts", contracts_md)))
    if acceptance:
        out.append(section("Acceptance: when it's done", f'<div class="card">{md(acceptance)}</div>', anchor="acceptance"))
        checks.append(("acceptance", "Acceptance", tick_key("acceptance", acceptance)))

    # everything else, folded
    rest = [(f'{s["title"]} · {t}' if t and s["title"] else t or s["title"] or "Notes", body)
            for s in spec.sections for t, body in subsections(s["md"])]
    if rest:
        out.append('<h2 class="fold-head">Details for the build</h2>'
                   '<p class="muted">What the builder needs. Open only what you want to check.</p>')
        out += [section(t, f'<div class="card">{md(body)}</div>', open=False) for t, body in rest]
    panel = review_panel(checks, bool(unsettled), state, revision) if state else ""
    out.append(f'</div>{panel}</main><footer class="narrow">{esc(path)}</footer>')
    return spec.title or path.stem, "".join(out), None if unsettled else [key for _, _, key in checks], gaps


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--out", help="write a read-only page here instead of waiting for a review")
    ap.add_argument("--no-open", action="store_true")
    args = ap.parse_args()
    path = Path(args.file).resolve()
    title, body, _, gaps = page_body(path)
    if args.out:
        write(f"spec: {title}", body, f"spec-{path.stem}", args.out, not args.no_open)
        return

    if gaps:
        sys.exit("The change map is incomplete. Under 'Changed components':\n- " + "\n- ".join(gaps))

    def render(state, revision):
        title, body, keys, _ = page_body(path, state, revision)
        return fill(f"spec: {title}", body), keys

    try:
        print(serve(path, render, not args.no_open))
    except KeyboardInterrupt:
        sys.exit("Stopped without a verdict; ticks and comments are kept.")


if __name__ == "__main__":
    main()
