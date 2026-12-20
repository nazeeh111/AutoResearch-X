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
