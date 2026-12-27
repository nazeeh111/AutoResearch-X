# Finding overlooked experiments under a hard verification budget

[PDF](../../output/pdf/rescue.pdf) · [LaTeX source](../../output/pdf/rescue-source.tar.gz) ·
[Experiment records](../../study/results/rescue/) · [Earlier paper](../README.md)

## Compile the bundle

Extract the archive to an empty directory. From that directory run
`tectonic --untrusted main.tex`, or run `pdflatex -no-shell-escape main.tex`
three times. The seven TeX files include the abstract, proofs, tables,
vector figures and bibliography. No Python, external figures, bibliography
processor or shell escape is needed. A typesetter may need to install
missing TeX packages.

## Check the link to the evidence

From the repository root, use Python 3.12 or later.

```sh
python3 -m manuscript.rescue.render --verify
./reproduce paper --rescue --out runs/article --render-pages
```

The [builder](../../scripts/build_paper.py) checks the generated numbers
against the records and solver. It creates a new archive, extracts it,
compares every member to the input and compiles the extracted copy. It
checks the citations, references, glyphs and layout warnings. With
`pdfinfo` available, it also compares embedded hyperlinks to source
URLs and checks the empty PDF author. Preview images use `pdftoppm`.
Choose a fresh output folder for each build. For an existing Tectonic
package cache add `--tex-bundle PATH`. The exact PDF bytes depend on
the typesetter and build time.

Read the [paired comparisons](../../study/results/rescue/comparisons.csv)
for the first study and [the ten-table follow-up](../../study/results/rescue/rare/comparisons.csv)
for the second. The [overlap analysis](../../study/results/rescue/sensitivity.json)
is exploratory. [The worker study](../../study/dispatch.md) compares
schedules on identical purchases. Each trial must pass every required
check. The reserve bound applies to one complete audit with fixed outcomes
and equally priced checks.
