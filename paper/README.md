# Do early training gains survive longer runs?

The manuscript uses the standard LaTeX article class. The source bundle contains five plain-text files. It has no external figures, bibliography service, nonstandard fonts or shell commands. The byline and author metadata are intentionally empty.

## Use the source archive

Extract [the LaTeX archive](../output/pdf/confirmation-source.tar.gz) into an empty directory and compile `main.tex` with a current LaTeX installation. The tables and the scatter plot are already in the archive. It does not depend on a Git checkout, Python, training libraries or the data during typesetting. Use three passes of `pdflatex -no-shell-escape main.tex` for references, or one invocation of Tectonic. [Read the compiled report](../output/pdf/confirmation.pdf).

## Check from a Git checkout

```sh
python3 scripts/paper.py --verify
./reproduce paper --out runs/paper --render-pages
```

The first command compares the table and plot source with [the experiment records](../evidence/README.md). The second writes a deterministic tarball to a new directory, extracts only the expected source members, checks their bytes and compiles those extracted files. It prefers Tectonic, with a pdfLaTeX fallback. Use `--tex-bundle PATH` for an existing offline Tectonic bundle. With the Poppler tools installed it checks every external link and the blank author in the PDF. Rendering pages requires `pdftoppm`. The location of the rendered pages and build log is printed during the build.

The report distinguishes measured CPU training from simulation, original controls from upstream software and nominal allocations from elapsed time. The release includes no submission to a preprint server.
