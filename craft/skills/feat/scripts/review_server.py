"""Serve a spec page on localhost until the human submits: ticks and comments in, one verdict out.

"?" on selected text asks a separate read-only `claude`; the button is hidden where that CLI is missing.

Every change is saved at once under <tmp>/craft-views/: comments as markdown for the agent, the page's
state as JSON, so a closed tab or a re-run loses nothing.
"""
import hashlib
import json
import secrets
import shutil
import subprocess
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

MAX_BODY = 1_000_000
CLAUDE = shutil.which("claude")
ASK = """Someone reviewing the spec below selected a passage and wants it explained. They know the product, not the code.
Say what it means and why it matters here, in at most 80 words of plain text, no markdown. Look into the repository
only if the spec doesn't answer it. Say so if you are guessing.

<spec>
{spec}
</spec>

<selected where="{where}">
{quote}
</selected>
"""


def ask(spec, where, quote):
    """Explain a passage: ("answer", text) or ("error", text)."""
    prompt = ASK.format(spec=spec.read_text(encoding="utf-8"), where=where, quote=quote)
    try:
        run = subprocess.run([CLAUDE, "-p", "--safe-mode", "--no-session-persistence", "--model", "sonnet",
                              "--tools", "Read,Grep,Glob"],
                             input=prompt, capture_output=True, text=True, encoding="utf-8", timeout=120)
    except subprocess.TimeoutExpired:
        return "error", "No answer within two minutes."
    except OSError as e:
        return "error", f"Could not run claude: {e}"
    text = run.stdout.strip()
    if run.returncode or not text:
        return "error", f"claude failed: {(run.stderr.strip() or text or 'no output')[-500:]}"
    return "answer", text


class Review:
    def __init__(self, spec):
        self.spec = spec
        folder = Path(tempfile.gettempdir()) / "craft-views"
        folder.mkdir(exist_ok=True)
        base = f"{spec.stem}-{hashlib.sha256(str(spec).encode()).hexdigest()[:6]}"  # same name in two repos
        self.comments_file = folder / f"{base}.comments.md"
        self.state_file = folder / f"{base}.state.json"
        try:
            self.state = json.loads(self.state_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.state = {"ticks": [], "comments": []}

    def revision(self):
        return hashlib.sha256(self.spec.read_bytes()).hexdigest()[:12]

    def save(self, data):
        self.state = {
            "ticks": [str(t) for t in data["ticks"]],
            "comments": [{**{k: str(c.get(k, "")) for k in ("where", "quote", "raw", "text")}, "at": int(c.get("at", 0))}
                         for c in data["comments"]],
        }
        self.state_file.write_text(json.dumps(self.state, ensure_ascii=False), encoding="utf-8")
        if self.state["comments"]:
            self.comments_file.write_text(self.markdown(), encoding="utf-8")
        else:
            self.comments_file.unlink(missing_ok=True)

    def markdown(self):
        out = [f"# Comments on {self.spec.stem}"]
        for i, c in enumerate(self.state["comments"], 1):
            quote = "\n".join(f"> {line}".rstrip() for line in c["quote"].splitlines())
            out.append(f"## {i}. {c['where'] or 'Page'}\n\n{quote}\n\n{c['text']}")
        return "\n\n".join(out) + "\n"

    def submit(self, keys):
        """The verdict: comments ask for changes; every part ticked approves; else None. `keys` is None if unsettled."""
        comments = self.state["comments"]
        if comments:
            verdict = f"Changes requested: {self.spec.stem}\nSaved in {self.comments_file}\n\n{self.markdown()}"
            self.state["comments"] = []  # handed over; the ticks stay for the next revision
            self.state_file.write_text(json.dumps(self.state, ensure_ascii=False), encoding="utf-8")
            return verdict
        if keys and set(keys) <= set(self.state["ticks"]):
            return f"Approved: {self.spec.stem}"
        return None


def serve(spec, render, show=True):
    """Block until the human submits, then return the verdict. `render(state, revision)` gives (html, keys)."""
    review, token, lock, verdict = Review(spec), secrets.token_urlsafe(16), threading.Lock(), []

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, body, kind="application/json"):
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path != f"/{token}/":
                return self.reply(404, "{}")
            with lock:
                page, _ = render(review.state, review.revision())
            self.reply(200, page, "text/html")

        def do_POST(self):
            size = int(self.headers.get("Content-Length") or 0)
            if self.path not in (f"/{token}/save", f"/{token}/submit", f"/{token}/ask") or size > MAX_BODY:
                return self.reply(404, "{}")
            body = self.rfile.read(size)
            if self.path.endswith("/ask"):  # outside the lock: saving goes on while it thinks
                return self.explain(body)
            with lock:
                if verdict:
                    return self.reply(410, "{}")
                try:
                    data = json.loads(body)
                    review.save(data)
                except (ValueError, KeyError, TypeError, AttributeError):
                    return self.reply(400, "{}")
                if self.path.endswith("/save"):
                    return self.reply(200, "{}")
                if data.get("revision") != review.revision():
                    return self.reply(409, "{}")  # what they read is no longer what's on disk
                result = review.submit(render(review.state, data["revision"])[1])
                if not result:
                    return self.reply(422, "{}")
                verdict.append(result)
            self.reply(200, "{}")
            threading.Thread(target=server.shutdown).start()

        def explain(self, body):
            try:
                data = json.loads(body)
                where, quote = str(data["where"]), str(data["quote"])
            except (ValueError, KeyError, TypeError):
                return self.reply(400, "{}")
            if not CLAUDE:
                return self.reply(404, "{}")
            kind, text = ask(spec, where, quote)
            self.reply(200, json.dumps({kind: text}, ensure_ascii=False))

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    url = f"http://127.0.0.1:{server.server_port}/{token}/"
    print(f"Waiting for the review at {url}", flush=True)
    if show:
        webbrowser.open(url)
    try:
        server.serve_forever(poll_interval=0.2)
    finally:
        server.server_close()
    return verdict[0]
