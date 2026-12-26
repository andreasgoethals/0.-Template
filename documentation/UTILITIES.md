# Utility reference

[Setup and checks](README.md) · [Project layout](README.md#project-layout)

The helpers are independent of any particular dataset, model or analysis. Import the ones
the project needs. No folder naming or experiment numbering is required.

## Inputs and settings

- [`load_config(name)`](../src/utils/config.py) reads a YAML mapping relative to `config/`.
  The extension is optional. Duplicate keys, empty mappings and non-mapping documents fail.
  Validate the study's required fields and allowed values before starting work.
- [`raw_input(name, sha256)`](../src/data/loaders.py) returns a path under `data/raw/` after
  checking its contents against a trusted digest. It raises on a missing file or mismatch.
- [`paths`](../src/utils/paths.py) resolves inputs and output locations without relying on the
  current working directory. `results_dir()`, `logs_dir()` and `manifests_dir()` accept an
  optional `experiment=` grouping. A flat project can omit it.
  The default layout supports local work and Leuven. An explicit `SLURM_CLUSTER_NAME=sofia`
  stops storage resolution. Shells without scheduler variables can look local. Always configure
  separate paths for [Sofia jobs](README.md#optional-cluster-use).

## Numeric results

Keep approved local inputs and durable results in the project's physical `data/` and
`output/` directories. Choose a few restartable, lossless batches for dense arrays or
versioned Parquet partitions for tables. Avoid a separate file per observation. Retain
the identities, labels, ordering and precision needed to reproduce the reported numbers.

[`src.utils.results`](../src/utils/results.py) stores a numeric NumPy array per batch.
Choose the destination, the total number of batches (`count`) and a nonempty, JSON-compatible
`metadata` dictionary identifying the run. Use the same metadata for all batches. Include
input and configuration identifiers and the code revision needed to interpret the arrays.

| Function | Behavior |
|---|---|
| `publish(root, index, values, *, count, metadata)` | Write a compressed batch at a zero-based index. Reuse an identical batch and refuse conflicts. |
| `read_batch(root, index, *, count, metadata)` | Return a checked array with its recorded dtype and shape. |
| `verify(root, *, count, metadata)` | Require the complete set with no extra files. Return a mapping from filename to SHA-256 digest. |
| `collect(source, destination, expected, *, metadata)` | Compare with a separately saved inventory, check local conflicts, copy missing batches and verify the destination. |

`collect` works on accessible numeric batch directories. For Sofia results, complete the
[Globus return to Leuven](README.md#optional-cluster-use) and verify the entire run first.

Keep only batches in the version directory. Size each batch so the array, compressed bytes
and verification copy fit in memory. Keep the NumPy version consistent when reading the data.
The project defines the scientific checks, including valid ranges, missing values and ordering.
Before recovering a partial run, establish which writers are active and preserve unresolved
files. A new method or input version should use a new directory.

## Notebook outputs

The [runner](../src/utils/run_notebooks.py) discovers Python notebooks under `notebooks/`.
It runs each one in its own directory with the project's Python interpreter and saves the
results in that same file. Import shared functions from `src/` and use the project's path
helpers for inputs and exports. Save editor changes before running. Only run trusted notebooks.

For `notebooks/analysis/report.ipynb`, use `analysis/report` as the notebook ID. After
validating the inputs, configure the [style](../src/visualize/style.py) and the
[saver](../src/visualize/figures.py) once in the setup cell.

```python
%matplotlib inline
from src.visualize import style
from src.visualize.figures import FigureSaver

style.apply()
save = FigureSaver("analysis/report")
```

Call `_ = save(fig, "name", caption="Describe the axes and conditions.")` in the drawing
cell. Leave the figure open for inline display. The assignment keeps the local export path
out of the rendered cell. The saver clears only previously recorded, unchanged PDFs.

| Destination | What to keep |
|---|---|
| `notebooks/analysis/report.ipynb` | The original notebook with results and a single readable 110-DPI PNG per plot. Review and commit it for inline display on GitHub. |
| `output/analysis/figures/report/` | Numbered print PDFs with 300-DPI raster elements, a caption manifest and run records. Keep these out of Git. |
| `output/All_Results.md` and `output/CAPTIONS.md` | The final printed reports and ordered captions. Review both before committing. |

Never save an executed notebook under `output/` or commit separate figure files. Inspect
the embedded plots at normal viewing size. Simplify crowded panels and remove duplicate
displays before increasing resolution. Keep verbose logs and large tables out of cell outputs.

Print the complete summary in the last code cell. Use `--only analysis/report` for a partial
run or `--summaries-only` to rebuild reports from saved records without running code.
Automated reports support `%matplotlib inline` and reject other magics and shell commands.
On failure, the notebook retains its previous contents, which may be stale. Review the
failure marker and any partial exports, fix the cause and rerun before publication.
