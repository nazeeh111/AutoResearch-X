from pathlib import Path

import pytest

from scripts import verify_assets as assets


def test_checksums_bind_release_to_published_sources():
    root = Path(__file__).resolve().parents[1]
    assert len(assets.inventory()) == 12
    assets.verify([root / "media/demo.vtt", root / "output/pdf/confirmation.pdf", assets.MANIFEST])


def test_modified_download_or_manifest_fails(tmp_path, monkeypatch):
    bad = tmp_path / "demo.mp4"
    bad.write_bytes(b"broken")
    with pytest.raises(ValueError, match="mismatch"):
        assets.verify([bad])
    with pytest.raises(ValueError, match="Unknown release"):
        assets.verify([tmp_path / "unknown.txt"])
    original = assets.MANIFEST.read_text()
    listing = tmp_path / "SHA256SUMS"
    monkeypatch.setattr(assets, "MANIFEST", listing)
    for text in (
        original + original,
        original.replace("demo.mp4", "../other"),
        original.splitlines()[0],
    ):
        listing.write_text(text)
        with pytest.raises(ValueError, match="manifest"):
            assets.inventory()


def test_exact_repacking_and_resume_with_a_published_pair(tmp_path):
    import hashlib
    import zipfile

    from scripts.fetch_checkpoints import make_archive, write

    base = assets.ROOT / "evidence/bytes/checkpoints"
    names = sorted(p.name for p in base.glob("*.safetensors"))[:2]
    assert len(names) == 2
    expected = tmp_path / "expected.zip"
    make_archive(base, expected, names)
    with zipfile.ZipFile(expected) as z:
        assert z.namelist() == ["checkpoints/" + n for n in names]
        assert all(z.read("checkpoints/" + n) == (base / n).read_bytes() for n in names)
    checksum = hashlib.sha256(expected.read_bytes()).hexdigest()
    write(tmp_path, "study.zip", checksum, lambda f: make_archive(base, f, names))
    write(tmp_path, "study.zip", checksum, lambda f: pytest.fail("rewrote verified file"))
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"other")
    with pytest.raises(ValueError, match="differs"):
        write(tmp_path, bad.name, checksum, lambda f: pytest.fail("replaced an existing file"))
    assert bad.read_bytes() == b"other"


def test_archive_checks_wrong_and_incomplete_sources(tmp_path):
    from scripts.fetch_checkpoints import files, make_archive, write
    from scripts.verify_assets import PANELS

    assert [len(files(k)) for k in PANELS] == [448, 48, 40, 80, 109, 100]
    fake = "0" * 64 + ".safetensors"
    (tmp_path / fake).write_bytes(b"incorrect")
    with pytest.raises(ValueError, match="corrupt"):
        write(tmp_path, "result.zip", "0" * 64, lambda out: make_archive(tmp_path, out, [fake]))
    assert not (tmp_path / "result.zip").exists()
    with pytest.raises(ValueError, match="unknown"):
        files("../app")
    with pytest.raises(ValueError, match="unsafe"):
        make_archive(tmp_path, tmp_path / "missing.zip", ["../" + fake])


def test_wrong_remote_revision_is_never_checked_out(monkeypatch, tmp_path):
    from scripts import fetch_checkpoints as fetch

    calls = []
    monkeypatch.setattr(fetch.subprocess, "run", lambda args, **kwargs: calls.append(args))
    monkeypatch.setattr(fetch.subprocess, "check_output", lambda *args, **kwargs: "0" * 40)
    with pytest.raises(ValueError, match="different checkpoint"):
        fetch.download(tmp_path / "data", ["bytes"])
    assert len(calls) == 1 and "clone" in calls[0] and "--no-checkout" in calls[0]


def test_preserved_exchange_manifest_and_sources():
    files = [assets.ROOT / n for n in assets.DOWNLOADS]
    assets.verify(files + [assets.CURRENT], exchange=True)


def test_wheel_rejection_cleans_only_its_own_stage(tmp_path, monkeypatch):
    from scripts import package

    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "1.0"\n')
    work = tmp_path / "work"
    sibling = work / "pack-existing" / "receipt"
    sibling.parent.mkdir(parents=True)
    sibling.write_bytes(b"retain")
    monkeypatch.setattr(package, "ROOT", tmp_path)
    monkeypatch.setattr(package.subprocess, "check_output", lambda *args, **kwargs: b"")
    with pytest.raises(ValueError, match="package inventory"):
        package.build(tmp_path / "dist")
    assert list(work.iterdir()) == [sibling.parent]
    assert sibling.read_bytes() == b"retain"


def test_current_wheel_has_the_runtime_and_no_other_payload(tmp_path):
    import base64
    import csv
    import hashlib
    import io
    import subprocess
    import zipfile

    files = [assets.ROOT / n for n in assets.AUDIT_FILES]
    assets.verify(files + [assets.RESCUE], rescue=True)
    (wheel,) = [p for p in files if p.suffix == ".whl"]
    sources = set(
        subprocess.check_output(["git", "ls-files", "arx"], cwd=assets.ROOT, text=True).splitlines()
    )
    assert "arx/priors/fresh.json" in sources
    info = "autoresearch_x-0.3.0.dist-info/"
    metadata = {
        "entry_points.txt",
        "METADATA",
        "licenses/LICENSE",
        "top_level.txt",
        "WHEEL",
        "RECORD",
    }
    with zipfile.ZipFile(wheel) as z:
        expected = sources | {info + k for k in metadata}
        assert set(z.namelist()) == expected and len(z.namelist()) == len(expected)
        rows = list(csv.reader(io.StringIO(z.read(info + "RECORD").decode())))
        assert len(rows) == len(expected) and {k for k, *_ in rows} == expected
        for name, checksum, size in rows:
            if name == info + "RECORD":
                continue
            raw = z.read(name)
            sha = base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).decode().rstrip("=")
            assert checksum == "sha256=" + sha and int(size) == len(raw)
            if name in sources:
                assert raw == (assets.ROOT / name).read_bytes()
        assert z.read(info + "licenses/LICENSE") == (assets.ROOT / "LICENSE").read_bytes()
        assert b"arx = arx.cli:main" in z.read(info + "entry_points.txt")
    bad = tmp_path / wheel.name
    bad.write_bytes(b"wrong wheel")
    with pytest.raises(ValueError, match="mismatch"):
        assets.verify([bad], rescue=True)


def test_command_costs_include_repeat_work_and_preserve_the_failed_launch():
    import csv
    import json

    records = assets.ROOT / "study/results"

    def read(name):
        return json.loads((records / (name + ".json")).read_bytes())

    with (records / "commands.csv").open() as f:
        rows = list(csv.DictReader(f))
    by_id = {(r["panel"], r["operation"]): r for r in rows}
    assert len(rows) == len(by_id)
    assert all(float(r["wall_s"]) > 0 and float(r["cpu_s"]) >= 0 for r in rows)

    def work(panel):
        return sum(int(r["training_units"]) for r in rows if r["panel"] == panel)

    price = read("resources")["physical"]
    assert (
        work("primary")
        == sum(price[k] for k in ("search_units", "baseline_check_units", "confirmation_units"))
        + 100 * 49 * 5 * 48
    )
    assert work("regression") == read("refill/results")["bill"]["physical_units"]
    assert "failed" in by_id["regression", "search"]["outcome"]
    assert int(by_id["regression", "verify seal on restart"]["training_units"]) == 0
    dec = read("decoders/summary")
    repeat = read("decoders/replay")["replay"]
    assert work("decoders") == sum(
        dec[t]["search"]["training_units"]
        + dec[t]["confirm"]["training_units"]
        + repeat[t]["units"]
        for t in ("nanochat", "rtl")
    )
    assert work("repeat") == sum(map(work, ("primary", "regression", "decoders")))
    assert work("verification") == 18 * (20 * 48 + 6 * 96) + 40 * 48 + 20 * 48 + 6 * 96
    boundary = read("boundary/repeat")
    for panel, run in [("proxy", "original"), ("proxy repeat", "repeat")]:
        assert work(panel) == boundary[run]["training_units"]
        for name, timer in boundary[run]["elapsed"].items():
            r = by_id[panel, name.replace("_", " ")]
            assert float(r["wall_s"]) == timer["wall_s"]
    for name in ("byte", "rtl"):
        assert work(name + " CLI") == read(name + "/recheck")["verdict"]["units"]
    assert work("packing") == read("packing/verdict")["units"]


def test_release_rebuilds_match_scientific_content_with_distinct_timed_receipts():
    import json

    public = assets.ROOT / "study/results"
    data = json.loads((assets.CURRENT.parent / "reproduction.json").read_bytes())
    expected = {}
    for file in (public / "repeat.json", public / "boundary/repeat.json"):
        groups = json.loads(file.read_bytes())["matches"]
        assert expected.keys().isdisjoint(groups)
        expected.update(groups)
    assert data["matches"] == expected and len(expected) == 22
    first, second = data["runs"]
    assert data["checker"] == second["checkout"] != first["checkout"]
    assert first["training_units"] == second["training_units"]
    a, b = first["receipts_sha256"], second["receipts_sha256"]
    assert a.keys() == b.keys() and len(a) == 13
    for name in a:
        original = public / name.removeprefix("run/")
        assert len({a[name], b[name], assets.sha(original)}) == 3
    for record in data["runs"]:
        meters = record["phase_meters"].values()
        assert sum(row["cpu_s"] for row in meters) == pytest.approx(record["phase_cpu_s"])
        assert (
            max(row.get("rss_bytes", 0) for row in meters) == record["largest_reported_rss_bytes"]
        )
