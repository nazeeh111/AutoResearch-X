# When should a rejected training run get another chance?

[Typeset report](../output/pdf/exchange.pdf) ·
[Self-contained LaTeX archive](../output/pdf/exchange-source.tar.gz) ·
[Linked results and precommits](../study/results/README.md)

The article has a blank byline. No account or submission step is involved.
The PDF and archive are for the same article. All plots and tables are
typeset in the source. The bibliography is in `references.tex`.

## Build from the archive

Extract the archive into an empty directory, then run `tectonic --untrusted main.tex`
or `pdflatex -no-shell-escape main.tex` three times. The archive does not need
Python, a repository, raster assets, BibTeX, or a shell escape. The typesetter
needs a local package set or access to its own package registry.

## Build and inspect the distributable files

From the repository root run

```sh
python3 -m manuscript.render --verify
./reproduce paper --exchange --out runs/article --render-pages
```

The [builder](../scripts/build_paper.py) verifies the generated rows
against the released evidence, makes the archive, unpacks a second copy,
compares every file and builds that copy. It rejects missing citations,
undefined references, missing characters and overfull boxes. With
`pdfinfo` installed it checks every link and the empty author field.
The page option needs `pdftoppm` and prints the preview location. Use
a new output directory each time. An existing Tectonic package directory
can be supplied with `--tex-bundle PATH`. Differences in TeX packages,
engines and creation dates can change a rebuilt PDF's bytes.

## Where the numbers come from

| Material | Records |
| --- | --- |
| Allocation and retained loss | [Methods](../study/results/methods.csv), [per-task results](../study/results/tasks.csv) and [paired intervals](../study/results/statistics.json) |
| Failures of early ranking | [Counts](../study/results/reversals.json), [census](../study/results/census-results.json) and [deadlines](../study/results/deadlines.json) |
| Replacement and replication | [Registered analysis](../study/results/refill/results.json) and [retrospective checks](../study/results/refill/sensitivity.json) |
| Optional signals and reject sampling | [Programs and six-pair tests](../study/results/boundary/) and [descriptive score check](../study/reliability.py) |
| Decoder applications | [Measurements](../study/results/decoders/summary.json), [target checks](../study/results/decoders/targets.json) and [uninterrupted reruns](../study/results/decoders/replay.json) |
| Resource totals | [Earlier stages](../study/results/repeat.json), [final panel](../study/results/boundary/repeat.json) and [command durations](../study/results/commands.csv) |

The [renderer](render.py) lists the authored and generated source files.
To update the data tables after an intentional evidence change, run it
without `--verify` and review the differences. The build command never
replaces a source file. A protocol or evidence change calls for a new
study identity and review of the surrounding text.
