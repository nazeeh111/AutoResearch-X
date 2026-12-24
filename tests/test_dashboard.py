"""Test the HTTP handler over in-memory streams, without a browser or network."""

import gzip
import io
import json
from types import SimpleNamespace

from test_protocol import project  # noqa: F401

from arx import run
from arx.bridges import exports
from arx.dashboard import Handler, Snapshot, export, watch
from arx.metrics import analyze, interval


def request(snap, path, host="127.0.0.1:8739", headers=""):
    response = bytearray()
    req = f"GET {path} HTTP/1.0\r\nHost: {host}\r\n{headers}\r\n\r\n"
    sock = SimpleNamespace(makefile=lambda *a: io.BytesIO(req.encode()), sendall=response.extend)
    Handler(sock, ("127.0.0.1", 22), SimpleNamespace(server_port=8739), snapshot=snap)
    header, _, body = bytes(response).partition(b"\r\n\r\n")
    return header.decode(), body


def test_snapshot_data_and_http(project, tmp_path):  # noqa: F811
    plan, repo, out = project
    plan["protocol"]["history"] = 0
    result = run(plan, repo, out)
    snap = Snapshot(out)
    header, body = request(snap, "/api/study", headers="Accept-Encoding: gzip")
    assert "200 OK" in header and "Content-Encoding: gzip" in header
    data = json.loads(gzip.decompress(body))
    assert data["verified"] and data["campaigns"][0]["decision"] == result["r000-arx"]
    assert "private" not in data and "raw" not in data and "runtime" not in data
    assert "304" in request(snap, "/api/study", headers="If-None-Match: " + snap.current()[0])[0]
    for path in ("/", "/app.css", "/app.js"):
        assert "200 OK" in request(snap, path)[0]
    assert "403" in request(snap, "/", "remote.example")[0]
    assert "404" in request(snap, "/../study.json")[0]
    html = tmp_path / "offline.html"
    export(out, html)
    page = html.read_text()
    assert 'src="app.js"' not in page and 'id="record"' in page and "r000-arx" in page
    watch(out, tmp_path / "latest")
    update = (tmp_path / "latest/updates.js").read_text()
    assert result["r000-arx"]["head"] in update
    info = exports(out, "r000-arx", tmp_path / "adapters")
    assert info["spans"] == 27
    assert analyze(out)["methods"]["arx"]["complete"] == 1


def test_paired_intervals():
    assert interval([2, 4]) == {"n": 2, "mean": 3, "lo": 2, "hi": 4}
    assert interval([2])["lo"] is None
    assert interval([])["n"] == 0


def test_multi_study_export_checks_every_input(project, tmp_path):  # noqa: F811
    import re

    import pytest

    plan, repo, one = project
    other = tmp_path / "another"
    run(plan, repo, one, seed=88)
    run(plan, repo, other, seed=99, freeze_only=True)
    page = tmp_path / "combined.html"
    with pytest.raises(ValueError, match="finish all"):
        export([one, other], page)
    assert not page.exists()
    run(plan, repo, other, seed=99)
    with pytest.raises(ValueError, match="duplicate"):
        export([one, one], page)
    export([one, other], page)
    raw = re.search(r'<script id="record" type="application/json">(.*?)</script>', page.read_text())
    items = json.loads(raw[1])["studies"]
    assert len(items) == 2 and all(c["verified"] for c in items)
    assert items[0]["freeze"] != items[1]["freeze"]


def test_server_accepts_exchange_and_rechecks_changed_policy(tmp_path, monkeypatch):
    import shutil
    from pathlib import Path

    import pytest

    from arx import dashboard

    source = Path(__file__).resolve().parents[1] / "study/results/packing"
    target = tmp_path / "local"
    shutil.copytree(source, target)
    monkeypatch.setattr(dashboard, "ThreadingHTTPServer", lambda bind, handler: (bind, handler))
    with pytest.raises(ValueError, match="missing study"):
        dashboard.server(tmp_path, 8739)
    bind, factory = dashboard.server(target, 8739)
    assert bind == ("127.0.0.1", 8739)
    state = factory.keywords["snapshot"]
    header, body = request(state, "/api/study")
    assert "200 OK" in header and json.loads(body)["verified"]
    path = target / "policy/0.json"
    record = json.loads(path.read_bytes())
    record["action"] = "changed"
    path.write_text(json.dumps(record))
    assert "409" in request(state, "/api/study")[0]
