"""Build the distributable TeX archive, unpack it, and compile only those bytes."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

if __package__:
    from .paper import PAPER, ROOT, render
else:
    from paper import PAPER, ROOT, render

MEMBERS = ("main.tex", "interpretation.tex", "measurements.tex", "scatter.tex", "references.tex")


def bibliography(source, members=MEMBERS):
    article = (source / "main.tex").read_text()
    refs = (source / "references.tex").read_text()
    if r"\begin{abstract}" not in article or r"\end{abstract}" not in article:
        raise ValueError("missing abstract")
    if r"pdfauthor={}" not in article or r"\author" in article:
        raise ValueError("expected an empty author field")
    keys = re.findall(r"\\bibitem\{([^}]+)\}", refs)
    all_text = "\n".join((source / member).read_text() for member in members)
    cited = {
        key for group in re.findall(r"\\cite\{([^}]+)\}", all_text) for key in group.split(",")
    }
    if len(set(keys)) != len(keys) or not keys or cited != set(keys):
        raise ValueError("orphaned, duplicated or missing references")
    links = re.findall(r"\\href\{([^}]+)\}", all_text)
    macro = "https://arxiv.org/abs/#1"
    if macro in links:
        links.remove(macro)
        links.extend(
            "https://arxiv.org/abs/" + item
            for item in re.findall(r"\\arxiv\{([0-9]{4}\.[0-9]{4,5})\}", refs)
        )
    if not links or not all(link.startswith("https://") for link in links):
        raise ValueError("expected explicit HTTPS citations")
    return set(links)


def check_pdf(source, pdf, members=MEMBERS):
    expected = bibliography(source, members)
    if shutil.which("pdfinfo"):
        info = subprocess.check_output(["pdfinfo", pdf], text=True)
        if any(
            x.lower().startswith("author:") and x.split(":", 1)[1].strip()
            for x in info.splitlines()
        ):
            raise ValueError("unexpected PDF author")
        urls = subprocess.check_output(["pdfinfo", "-url", pdf], text=True)
        observed = {x.split()[-1] for x in urls.splitlines() if "Annotation" in x}
        if expected != observed:
            raise ValueError("different source and PDF links: " + str(expected ^ observed))
        print("Verified", len(observed), "distinct hyperlinks and blank author in PDF")


def archive(source, members=MEMBERS):
    bio = io.BytesIO()
    with tarfile.open(fileobj=bio, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name in members:
            item = source / name
            if item.is_symlink() or not item.is_file():
                raise ValueError("invalid source: " + name)
            data = item.read_bytes()
            if not data or any(
                x in data for x in [b"Development layout", b"/Users/", b"/private/", b"write18"]
            ):
                raise ValueError("check source: " + name)
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o644
            info.mtime = 0
            tar.addfile(info, io.BytesIO(data))
    return gzip.compress(bio.getvalue(), compresslevel=9, mtime=0)


def unpack(path, folder, members=MEMBERS):
    folder.mkdir()
    with tarfile.open(path, "r:gz") as tar:
        if tuple(tar.getnames()) != members or any(Path(m).name != m for m in members):
            raise ValueError("unexpected archive contents")
        for member in tar:
            if not member.isfile():
                raise ValueError("nonregular archive member")
            with (folder / member.name).open("xb") as output:
                output.write(tar.extractfile(member).read())


def build(out, bundle, render_pages, exchange=False, rescue=False):
    if rescue:
        from manuscript.rescue.render import ARTICLES, HERE, generate

        generate(verify=True)
        base, members, title = HERE, ARTICLES, "rescue"
    elif exchange:
        from manuscript.render import ARTICLES, generate

        generate(verify=True)
        base, members, title = ROOT / "manuscript", ARTICLES, "exchange"
    else:
        render(verify=True)
        base, members, title = PAPER, MEMBERS, "confirmation"
    bibliography(base, members)
    data = archive(base, members)
    out.mkdir(parents=True, exist_ok=False)
    source = out / f"{title}-source.tar.gz"
    source.write_bytes(data)
    work = ROOT / "work"
    work.mkdir(exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="paper-", dir=work))
    folder = stage / "unpacked"
    unpack(source, folder, members)
    for name in members:
        if (folder / name).read_bytes() != (base / name).read_bytes():
            raise ValueError("source mismatch " + name)
    env = {**os.environ, "TZ": "UTC"}
    if bundle or shutil.which("tectonic"):
        cmd = ["tectonic", "--untrusted", "--keep-logs"]
        if bundle:
            cmd += ["-C", "-b", str(bundle.resolve())]
        commands = [cmd + ["main.tex"]]
    elif shutil.which("pdflatex"):
        commands = [
            [
                "pdflatex",
                "-interaction=nonstopmode",
                "-no-shell-escape",
                "-halt-on-error",
                "main.tex",
            ]
        ] * 3
    else:
        raise SystemExit("Install Tectonic or pdflatex to compile the source bundle.")
    print("Compile in", folder, flush=True)
    with (stage / "build.log").open("wb") as log:
        for cmd in commands:
            subprocess.run(
                cmd, cwd=folder, env=env, check=True, stdout=log, stderr=subprocess.STDOUT
            )
    report = (folder / "main.log").read_text(errors="replace")
    problems = [
        line
        for line in report.splitlines()
        if any(
            x in line
            for x in (
                "Overfull ",
                "undefined references",
                "undefined citations",
                "undefined on input",
                "Missing character:",
                "multiply defined",
            )
        )
    ]
    if problems:
        raise ValueError("unresolved typesetting problems: " + str(problems))
    pdf = out / f"{title}.pdf"
    shutil.copyfile(folder / "main.pdf", pdf)
    check_pdf(folder, pdf, members)
    if render_pages:
        preview = stage / "pages"
        preview.mkdir()
        subprocess.run(["pdftoppm", "-png", "-r", "106", pdf, preview / "page"], check=True)
        print("Inspect every page in", preview)
    for item in (pdf, source):
        print(hashlib.sha256(item.read_bytes()).hexdigest(), item.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True, help="new output directory")
    parser.add_argument(
        "--tex-bundle", type=Path, help="optional offline Tectonic package directory"
    )
    parser.add_argument("--render-pages", action="store_true", help="also rasterize with pdftoppm")
    study = parser.add_mutually_exclusive_group()
    study.add_argument(
        "--exchange", action="store_true", help="build the confirmation exchange paper"
    )
    study.add_argument("--rescue", action="store_true", help="build the rejected-trial audit paper")
    args = parser.parse_args()
    build(args.out.resolve(), args.tex_bundle, args.render_pages, args.exchange, args.rescue)
