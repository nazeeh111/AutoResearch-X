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
