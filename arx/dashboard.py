"""Read-only local dashboard with a portable, network-free snapshot."""

import functools
import gzip
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .audit import replay
from .common import atomic, check, digest, encode, read
from .contract import validate
from .ledger import Ledger
from .metrics import spend
from .study import campaign_names

SITE = Path(__file__).with_name("site")
ASSETS = {"index.html": "text/html", "app.js": "text/javascript", "app.css": "text/css"}


def exchange_summary(root, verified):
    """Project the whole campaign once. Every nomination shares the search and baseline."""
    from .campaign import replay_exchange, validate_header
    from .exchange import plan_of

    header = read(root / "exchange.json")
    validate_header(header)
    profile = plan_of(header["model"])
    seal = read(root / "freeze.json") if (root / "freeze.json").is_file() else None
    freeze = digest(seal) if seal else None
    report = None
    if (root / "verdict.json").is_file():
        report = replay_exchange(root) if verified else read(root / "verdict.json")
        check(report["freeze"] == freeze, "wrong release")
    jobs = []
    for phase, origin in (("search", digest(header)), ("confirm", freeze)):
        if origin:
            part = [
                r
                for path in sorted((root / "traces").glob(phase + "-*.json"))
                for r in Ledger(root, path.stem, origin).rows
            ]
            jobs.extend(sorted(part, key=lambda r: r["id"]))
    clean = []
    for r in jobs:
        row = {
            k: r[k]
            for k in (
                "id",
                "phase",
                "trial",
                "action",
                "parent",
                "role",
                "split",
                "seed",
                "score",
                "start",
                "end",
                "cost",
                "curve",
                "checkpoint",
                "hypothesis",
                "patch",
                "peak_rss_bytes",
                "error_type",
            )
            if k in r
        }
        row.update(tokens=0, samples=r.get("details", {}).get("tokens", 0))
        clean.append(row)
    totals = spend(jobs)
    policy_s = sum(read(p)["wall_s"] for p in (root / "policy").glob("*.json"))
    totals["wall_s"] += policy_s
    totals["memory_s"] += policy_s
    totals["usd"] += (
        header["proposal_usd"] + policy_s * header["plan"]["budget"]["hourly_usd"] / 3600
    )
    # Overlay orchestration time only once. The baseline is shared across finalists.
    if seal:
        value = report if report else seal
        overhead = max(
            0.0,
            value["wall_s"]
            - (
                totals["wall_s"]
                if report
                else sum(r["cost"]["wall_s"] for r in jobs if r["phase"] == "search") + policy_s
            ),
        )
        totals["overhead_s"] += overhead
        totals["wall_s"] += overhead
        totals["usd"] += overhead * header["plan"]["budget"]["hourly_usd"] / 3600
    original = seal["selected"] if seal else []
    nominees = report["queue"]["started"] if report else original
    outcomes = report["outcomes"] if report else {}
    chosen = (report["promoted"] if report else []) or nominees or [None]
    c = {
        "name": "r000-exchange",
        "policy": "exchange",
        "block": 0,
        "rows": clean,
        "cost": totals,
        "seal": freeze,
        "candidate": None,
        "head": digest(jobs),
        "decision": outcomes.get(str(chosen[0])),
        "nominees": nominees,
        "original": original,
        "units": 2 * (profile.total + profile.restarts * profile.horizon) + 8,
        "queue": report["queue"] if report else None,
        "outcomes": outcomes,
        "primary": chosen[0],
        "audit": seal["audit"]["chosen"] if seal and seal["audit"] else None,
        "paid": sum(
            (r["end"] - r["start"]) // header["plan"]["protocol"]["quantum"]
            for r in clean
            if r["phase"] == "search" and "end" in r
        ),
    }
    return {
        "plan": header["plan"],
        "commit": header["base"]["commit"],
        "history": [],
        "repeats": 1,
        "prior": spend([]),
        "campaigns": [c],
        "freeze": freeze,
        "verified": verified and bool(report),
        "model": "Supplied proposals" if header["supplied"] else "Seeded proposals",
    }


def summary(root, *, verified=False):
    root = Path(root)
    if (root / "exchange.json").is_file():
        return exchange_summary(root, verified)
    header = read(root / "study.json")
    validate(header["plan"], header["base"]["recipe"])
    origin = digest(header)
    freeze = read(root / "freeze.json") if (root / "freeze.json").is_file() else None
    reports = {}
    if (root / "decisions.json").is_file():
        reports = replay(root) if verified else read(root / "decisions.json")
    history = Ledger(root, "history", origin)
    prior = spend(history.rows)
    if (root / "calibration.json").is_file():
        tuning = read(root / "calibration.json")["seconds"]
        prior["wall_s"] += tuning
        prior["memory_s"] += tuning
        prior["usd"] += tuning * header["plan"]["budget"]["hourly_usd"] / 3600
    campaigns = []
    for name, repeat, policy in campaign_names(header):
        trace = Ledger(root, name, origin)
        seal = freeze["campaigns"][name] if freeze else {}
        rows = []
        for r in trace.rows:
            row = {
                k: r[k]
                for k in (
                    "id",
                    "role",
                    "phase",
                    "action",
                    "parent",
                    "score",
                    "curve",
                    "start",
                    "end",
                    "split",
                    "seed",
                    "cost",
                    "hypothesis",
                    "patch",
                    "retrieved",
                    "error_type",
                    "peak_rss_bytes",
                    "stopped",
                    "checkpoint",
                    "preferred",
                )
                if k in r
            }
            row["tokens"] = r.get("agent", {}).get("tokens", 0)
            row["samples"] = r.get("details", {}).get("tokens", 0)
            rows.append(row)
        if reports:
            check(trace.head == reports[name]["head"], "changed decision ledger")
        campaigns.append(
            {
                "name": name,
                "block": repeat,
                "policy": policy,
                "rows": rows,
                "seal": seal.get("head"),
                "candidate": seal.get("candidate"),
                "decision": reports.get(name),
                "head": trace.head,
                "cost": spend(trace.rows),
            }
        )
    return {
        "plan": header["plan"],
        "commit": header["base"]["commit"],
        "repeats": header["repeats"],
        "history": [
            {k: r[k] for k in ("id", "score", "recipe", "cost") if k in r} for r in history.rows
        ],
        "prior": prior,
        "verified": verified and bool(reports),
        "campaigns": campaigns,
        "model": "Qwen3 0.6B"
        if "ranker" in header["runtime"]
        else ("Custom ranker" if "agent" in header["runtime"] else "Seeded proposals"),
        "freeze": digest(freeze) if freeze else None,
    }


def export(root, path, *, live=False):
    path = Path(path)
    check(path.suffix == ".html" and not path.exists(), "choose a new .html path")
    if isinstance(root, (tuple, list)):
        check(root and (not live or len(root) == 1), "live mode requires a single study")
        selected = [summary(directory, verified=True) for directory in root]
        if len(selected) == 1:
            snapshot = selected[0]
        else:
            check(all(s["verified"] for s in selected), "finish all studies before combining")
            check(len({s["freeze"] for s in selected}) == len(selected), "duplicate study")
            snapshot = {"studies": selected}
    else:
        snapshot = summary(root, verified=True)
    data = encode(snapshot).replace("<", "\\u003c").replace(">", "\\u003e")
    page = (SITE / "index.html").read_text()
    page = page.replace(
        '<link rel="stylesheet" href="app.css">',
        "<style>" + (SITE / "app.css").read_text() + "</style>",
    )
    page = page.replace(
        '<script src="app.js" defer></script>',
        '<script id="record" type="application/json">'
        + data
        + "</script>\n<script>"
        + (SITE / "app.js").read_text()
        + "</script>",
    )
    if live:
        page = page.replace('id="record" type=', 'id="record" data-watch="true" type=', 1)
    atomic(path, page.encode())
    return {"snapshot": str(path)}


class Snapshot:
    def __init__(self, root):
        self.root, self.lock = Path(root), threading.Lock()
        self.key = self.payload = None

    def current(self):
        with self.lock:
            key = []
            for pattern in ("*.json", "traces/*.json", "policy/*.json", "patches/*.patch"):
                for path in sorted(self.root.glob(pattern)):
                    stat = path.stat()
                    key.append((path.relative_to(self.root), stat.st_mtime_ns, stat.st_size))
            if key != self.key:
                raw = encode(summary(self.root, verified=True)).encode()
                self.payload = ('"' + digest(raw) + '"', raw, gzip.compress(raw, compresslevel=3))
                self.key = key
            return self.payload


class Handler(BaseHTTPRequestHandler):
    def __init__(self, *args, snapshot, **kwargs):
        self.snapshot = snapshot
        super().__init__(*args, **kwargs)

    def log_message(self, *args):
        pass

    def do_GET(self):
        port = self.server.server_port
        if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            self.send_error(403)
            return
        path = urlsplit(self.path).path
        name = "index.html" if path == "/" else path[1:]
        tag = None
        compress = False
        if name == "api/study":
            try:
                tag, body, zipped = self.snapshot.current()
            except (OSError, ValueError, KeyError, TypeError):
                self.send_error(409, "A study record could not be verified")
                return
            if tag == self.headers.get("If-None-Match"):
                self.send_response(304)
                self.end_headers()
                return
            kind = "application/json"
            if "gzip" in self.headers.get("Accept-Encoding", ""):
                body, compress = zipped, True
        elif name in ASSETS:
            kind, body = ASSETS[name], (SITE / name).read_bytes()
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'self' 'unsafe-inline'; img-src data:; base-uri 'none'; frame-ancestors 'none'",
        )
        if tag:
            self.send_header("ETag", tag)
        if compress:
            self.send_header("Content-Encoding", "gzip")
        self.end_headers()
        self.wfile.write(body)


def server(root, port):
    check(
        any((Path(root) / name).is_file() for name in ("exchange.json", "study.json")),
        "missing study",
    )
    return ThreadingHTTPServer(
        ("127.0.0.1", port), functools.partial(Handler, snapshot=Snapshot(root))
    )


def serve(root, port=8739):
    with server(root, port) as srv:
        print(f"http://127.0.0.1:{srv.server_port}/", flush=True)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            return None


def watch(root, destination, interval=4):
    """Keep a local dashboard up to date on hosts without HTTP listeners."""
    target = Path(destination)
    target.mkdir(parents=True, exist_ok=False)
    snap = Snapshot(root)
    tag, raw, _ = snap.current()
    export(root, target / "index.html", live=True)
    print((target / "index.html").resolve().as_uri(), flush=True)

    def write(raw):
        data = raw.replace(b"<", b"\\u003c").replace(b">", b"\\u003e")
        script = b'window.dispatchEvent(new CustomEvent("arx-snapshot",{detail:' + data + b"}));"
        atomic(target / "updates.js", script)

    write(raw)
    closing = "verdict.json" if (root / "exchange.json").is_file() else "decisions.json"
    while not (root / closing).exists():
        time.sleep(interval)
        new, raw, _ = snap.current()
        if new != tag:
            write(raw)
            tag = new
    _, raw, _ = snap.current()
    write(raw)
    return {"dashboard": str(target / "index.html")}
