"""Make the evidence-to-source step and the actual upload bundle testable offline."""

import io
import tarfile

import pytest

from scripts import build_paper, paper


def test_factorial_table_has_numeric_counts(monkeypatch):
    # Three samples have different inclusion rules. Exercise the numeric path even
    # when the rest of the manuscript has not yet been generated.
    outcome = {"mean": 0.004, "lo": -0.00001, "hi": 0.1}
    effects = {s: {"gain": outcome} for s in ("recall", "schedule", "interaction")}
    common = {
        "blocks": [3, 4],
        "effects": effects,
        "factorial": {
            s: {"blocks": list(range(n)), "effects": effects}
            for s, n in [("four_complete", 5), ("scheduled", 6)]
        },
    }
    monkeypatch.setattr(paper, "analysis", lambda key: common if key == "complete-blocks" else {})
    monkeypatch.setattr(paper, "METHOD", {})
    tex = paper.sensitivity(False)
    assert "Seven complete & 2" in tex
    assert "Four complete & 5" in tex and "All scheduled & 6" in tex
    assert "\\CompleteCount}{%\n2%" in tex
    assert "-0.0000" not in tex


def test_released_source_has_the_expected_inputs_and_measurements(tmp_path):
    # Compile separately in the release check. This offline test inspects the members.
    paper.render(verify=True)
    built = build_paper.archive(paper.PAPER)
    assert built == build_paper.archive(paper.PAPER)
    path = paper.ROOT / "output/pdf/confirmation-source.tar.gz"
    folder = tmp_path / "article"
    build_paper.unpack(path, folder)
    assert set(p.name for p in folder.iterdir()) == set(build_paper.MEMBERS)
    for member in build_paper.MEMBERS:
        assert (folder / member).read_bytes() == (paper.PAPER / member).read_bytes()
    assert build_paper.bibliography(folder)
    manifest = (folder / "main.tex").read_text()
    assert r"\author" not in manifest and "pdfauthor={}" in manifest
    assert r"\includegraphics" not in manifest
    assert r"\write18" not in manifest
    assert (paper.ROOT / "output/pdf/confirmation.pdf").read_bytes().startswith(b"%PDF-")


def test_unexpected_members_rejected_before_extraction(tmp_path):
    archive = tmp_path / "extra.tar.gz"
    with tarfile.open(archive, "w:gz") as out:
        member = tarfile.TarInfo("extra.tex")
        member.size = 1
        out.addfile(member, io.BytesIO(b"x"))
    with pytest.raises(ValueError, match="unexpected archive"):
        build_paper.unpack(archive, tmp_path / "out")
    assert not list((tmp_path / "out").iterdir())


def test_exchange_bundle_is_self_contained_and_tracks_the_published_records(tmp_path):
    import re

    from manuscript import render

    render.generate(verify=True)
    names = render.ARTICLES
    base = paper.ROOT / "output/pdf"
    archive = base / "exchange-source.tar.gz"
    assert archive.read_bytes() == build_paper.archive(render.HERE, names)
    folder = tmp_path / "exchange"
    build_paper.unpack(archive, folder, names)
    assert build_paper.bibliography(folder, names)
    included = set()
    for name in names:
        body = (folder / name).read_text()
        included.update(x + ".tex" for x in re.findall(r"\\input\{([^}]+)\}", body))
        assert "AutoResearch-X" not in body and r"\author" not in body
        assert r"\write18" not in body and r"\includegraphics" not in body
    assert included == set(names) - {"main.tex"}
    assert (base / "exchange.pdf").read_bytes().startswith(b"%PDF-")


def test_audit_source_and_every_reference_are_bundled(tmp_path):
    import re

    from manuscript.rescue import render

    render.generate(verify=True)
    names = render.ARTICLES
    base = paper.ROOT / "output/pdf"
    path = base / "rescue-source.tar.gz"
    folder = tmp_path / "audit"
    build_paper.unpack(path, folder, names)
    expected = set(names)
    assert {p.name for p in folder.iterdir()} == expected
    assert build_paper.bibliography(folder, names)
    included = set()
    for name in names:
        assert (folder / name).read_bytes() == (render.HERE / name).read_bytes()
        source = (folder / name).read_text()
        included.update(x + ".tex" for x in re.findall(r"\\input\{([^}]+)\}", source))
        visible = re.sub(r"\\href\{[^}]*\}", "", source)
        assert "AutoResearch-X" not in visible and r"\author" not in visible
        assert r"\write18" not in source and r"\includegraphics" not in source
    assert included == expected - {"main.tex"}
    assert (base / "rescue.pdf").read_bytes().startswith(b"%PDF-")
