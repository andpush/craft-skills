#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["jsonschema>=4.18", "markdown-it-py>=3", "pyyaml>=6"]
# ///
"""Render a spec as one HTML page in a temp folder, so a human can check the plan.

The page reads top-down for someone new to the context: the goal in a line, what needs the reader,
the brief as label → point rows, a map of the system with the changed parts lit, contract cards,
the acceptance table. Everything else is folded under "Details for the build".

Usage: uv run spec2html.py .craft/draft/<item>.md [--no-open] [--out FILE]
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "arch" / "scripts"))
import arch2html  # noqa: E402 — the component map
from html_utils import esc, inline, md, pill, section, write  # noqa: E402
from md_utils import split_frontmatter, split_sections  # noqa: E402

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


def affected(text, known):
    """'Affected components & files' as [{name, kind, new, files}], or None if it isn't that list.
    The kind is the author's note after the name (`- **core** (new module)`), else derived from the files."""
    out = []
    for head, body in bullets(text) or []:
        m = re.match(r"\*\*(.+?)\*\*\s*(.*)", head)
        if not m:
            return None
        name, note = m[1].strip(), m[2].strip(" -—:()")
        files = bullets(body) or []
        is_new = note.lower().startswith("new") or bool(known and name not in known)
        if not note:
            added = sum(bool(re.search(r"(^|[:—-]\s*)new\b", h, re.I)) for h, _ in files)
            changed = len(files) - added
            note = " · ".join(x for x in (f"{added} new" if added else "", f"{changed} changed" if changed else "") if x)
            note += f" file{'s' * (len(files) > 1)}" if files else ""
        out.append({"name": name, "kind": note, "new": is_new, "files": files})
    return out or None


def file_cards(items, targets):
    """One card per component; targets bright, its change kind next to the name."""
    cards = []
    for c in items:
        tone = "hit" if c["name"] in targets or c["new"] else "ctx"
        files = "".join(f"<li>{inline(h)}{md(b) if b else ''}</li>" for h, b in c["files"])
        cards.append(f'<div class="fcard {tone}"><div class="item-head"><b>{esc(c["name"])}</b>'
                     f'{pill(c["kind"], "yellow" if c["new"] else "") if c["kind"] else ""}</div><ul class="files">{files}</ul></div>')
    return f'<div class="fcards">{"".join(cards)}</div>'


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


def page_body(path):
    spec = Spec(path)
    fm = spec.fm
    targets = as_items(fm.get("target"))
    new_links = [tuple(x.strip() for x in e.split("->", 1)) for e in as_items(fm.get("new_links")) if "->" in e]

    brief_md = spec.take(r"review brief") or ""
    brief = labeled(brief_md)
    acceptance = spec.take(r"acceptance")
    questions = spec.take_sub(r"open questions?")
    files_md = spec.take_sub(r"affected components")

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
           + f'<div class="meta">{"".join(meta)}</div></header><main class="narrow">']

    # what needs the reader
    n_contracts, contracts_html = contract_cards(contracts_md) if contracts_md else (0, "")
    asks = [f"<li><b>Blocked:</b> {esc(fm['blocked'])}</li>"] if fm.get("blocked") else []
    if questions:
        asks += [f"<li>{inline(h)}{md(b) if b else ''}</li>" for h, b in bullets(questions) or []] \
            or [f"<li>{md(questions)}</li>"]
    if n_contracts:
        asks.append(f'<li>Check the <a href="#contracts">{n_contracts} contract change{"s" * (n_contracts > 1)}</a>:'
                    " they outlive the code.</li>")
    if acceptance:
        asks.append('<li>Confirm the <a href="#acceptance">acceptance criteria</a> say what "done" means.</li>')
    if asks:
        out.append(f'<div class="card asks"><h2>What this needs from you</h2><ul>{"".join(asks)}</ul></div>')

    # the brief as label → point rows
    rows = f"<dt>Approach</dt><dd>{md(approach)}</dd>" if approach else ""
    rows += "".join(f"<dt>{esc(label)}</dt><dd>{md(body)}</dd>" for label, body in (brief or {}).values())
    if brief is None and brief_md:
        rows = f'<dd class="full">{md(brief_md)}</dd>'
    if rows:
        out.append(f'<div class="card brief"><h2>In short</h2><dl class="rows">{rows}</dl></div>')
    if diagram:
        out.append(section("How it works", md(diagram)))

    # the change map: the system in gray, the changed parts lit, the files under each component
    arch_file = (repo_root(path.parent) or path.parent) / ARCHITECTURE_FILE
    m = arch2html.Architecture(yaml.safe_load(arch_file.read_text(encoding="utf-8")) or {}) if arch_file.exists() else None
    known = {*m.components, *m.root_modules, *m.externals} if m else set()
    items = affected(files_md, known) if files_md else None
    kinds = {c["name"]: c["kind"] for c in items or [] if c["kind"]}
    map_html = ""
    if m and m.components:
        map_html = arch2html.mermaid(arch2html.impact_map(m, targets, new_links, kinds=kinds)) \
            + arch2html.impact_legend(m, targets, new_links)
    files_html = (file_cards(items, targets) if items else f'<div class="card">{md(files_md)}</div>') if files_md else ""
    if map_html or files_html:
        out.append(section("What changes where", map_html + (f"<h3>Files</h3>{files_html}" if files_html else "")))

    if contracts_html:
        out.append(section("Contract changes", contracts_html, n_contracts, anchor="contracts"))
    if acceptance:
        out.append(section("Acceptance: when it's done", f'<div class="card">{md(acceptance)}</div>', anchor="acceptance"))

    # everything else, folded
    rest = [(f'{s["title"]} · {t}' if t and s["title"] else t or s["title"] or "Notes", body)
            for s in spec.sections for t, body in subsections(s["md"])]
    if rest:
        out.append('<h2 class="fold-head">Details for the build</h2>'
                   '<p class="muted">What the builder needs. Open only what you want to check.</p>')
        out += [section(t, f'<div class="card">{md(body)}</div>', open=False) for t, body in rest]
    out.append(f'</main><footer class="narrow">{esc(path)}</footer>')
    return spec.title or path.stem, "".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--out", help="output file (default: <tmp>/craft-views/)")
    ap.add_argument("--no-open", action="store_true")
    args = ap.parse_args()
    path = Path(args.file).resolve()
    title, body = page_body(path)
    write(f"spec: {title}", body, f"spec-{path.stem}", args.out, not args.no_open)


if __name__ == "__main__":
    main()
