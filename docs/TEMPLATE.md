# Research project conventions

Use this guide to start a reproducible study. Keep study-specific questions, data requirements,
commands and justified exceptions in the project README. Record measured cluster settings in
[VSC.md](VSC.md). The [canonical template](https://github.com/andreasgoethals/0.-Template)
contains a small, runnable example so the workflow can be tested before research begins.

[Layout](#layout) · [Local development](#local-development) · [Experiment 0](#experiment-0) ·
[Results](#results-and-recovery) · [Reports](#notebooks-and-figures) ·
[Protection](#data-models-and-credentials) · [Libraries](#shared-library-submodules)

## Layout

Keep a study's repository, manuscript and any presentations together in the numbered project
directory. Put disposable work in a separate physical directory outside synchronized storage.

```text
7. Risk Study/
  RiskStudy/                         Git checkout in synchronized storage
    config/experiment0/             YAML recipes and validation settings
    data/{raw,processed}/           approved inputs, excluded from Git
    docs/                           conventions, VSC instructions and decisions
    notebooks/experiment0/          analysis and interpretation
    output/
      experiment0/                  results, logs, manifests and figures
      manifests/submissions/        generated Slurm receipts
      All_Results.md                final text from every report
      CAPTIONS.md                   captions in figure order
    scripts/                        experiment entry points and slurm/ launchers
    src/{data,utils,visualize}/     reusable Python code
    tests/                          offline tests and fixtures
    vsc-library/                    pinned infrastructure reference
    _template/                      new-project initializer
    pyproject.toml                  dependencies and tool settings
    uv.lock                         created after initialization
  Risk Study Paper/                 create when needed
  Presentations/                    optional

~/Project Work/RiskStudy/           private to one checkout
  .project-root                     checkout ownership marker
  .venv/  cache/  temp/  tests/     environment and tool output
  agents/{codex,claude,other}/      temporary work by agent and session
  scratch/  models/  logs/  build/   create as needed
```

Match `experiment0`, `experiment1` and subsequent IDs across `config/`, `notebooks/` and
`output/`. Introduce stages such as `experiment0/0a` only when useful. Add folders when there is
work for them. Use stable task and run IDs independently of Slurm job numbers.

## Local development

### Initialize a new project

Create a new repository with GitHub **Use this template** and clone it. Run the following in
the fresh checkout. Substitute the study's names and review the preview before the second command.
Use an installed Python 3.11 or 3.12 and uv. Python 3.12 is the reference interpreter.

```powershell
python -B _template/init_project.py "Risk Study" --repo-name RiskStudy --package-name risk_study --description "Synthetic risk study" --dry-run
python -B _template/init_project.py "Risk Study" --repo-name RiskStudy --package-name risk_study --description "Synthetic risk study"
git diff
git submodule status
git submodule update --init -- vsc-library
```

Check the [library registration](#shared-library-submodules) if the gitlink is absent. The
initializer validates TOML and notebook JSON before writing. It leaves installations, sibling
directories and Git operations to you. Review the names, author, email, licence and public HTTPS
repository URL. Never include a credential in the URL.

| Setting | Meaning |
|---|---|
| Project name | Display title and basis for the environment variable prefix |
| `--repo-name` | Repository and unique VSC asset directory. Defaults to the project name |
| `--package-name` | Distribution metadata. Defaults to lowercase alphanumerics. Imports use `src.*` |
| `--work-name` | External work directory name. Defaults to the physical checkout's basename |
| `--paper-name` | Sibling manuscript directory. Defaults to the project name followed by ` Paper` |

### Lock and run

Initialize before resolving packages. From the project root, inspect the work location first.
Run `lock` **once for a new project**. A checkout with a committed lock starts at `sync`.

```powershell
project-uv paths
project-uv lock --python 3.12
project-uv sync --locked --extra dev
project-uv run --locked --extra dev python -m pytest -q
project-uv run --locked --extra dev python -m ruff check .
project-uv run --locked --extra dev python -m ruff format --check src scripts tests
project-uv run --locked --extra dev python -m scripts.experiment0
project-uv run --locked --extra dev python -m scripts.experiment0 --verify
project-uv run --locked --extra dev python -m src.utils.run_notebooks
```

`project-uv` is an optional Windows helper for matching checkout and work names. The portable
equivalent on Windows or Linux is `python -B -m src.utils.dev` in place of `project-uv` on each
line. Use it for custom locations. The default work directory is `~/Project Work/<work name>`.
To override it for one shell, set an absolute path **before** the first command.

```powershell
$env:PROJECT_WORK_DIR = Join-Path $HOME 'Project Work/RiskStudy-review'
python -B -m src.utils.dev paths
```

In Bash use `export PROJECT_WORK_DIR="$HOME/Project Work/RiskStudy-review"`. Stop if the
checkout marker differs, a link redirects the path or contents belong to someone else. Choose a
dedicated physical directory per checkout. Never link an environment back into the repository.

- Commit the reviewed `uv.lock`. Record the Python patch, uv version, lock hash and relevant
  hardware. For an intentional dependency change, inspect `lock --upgrade-package NAME`,
  repeat locked sync and check both tests and scientific outputs before accepting the new lock.
- The dev extra includes pytest, Ruff and Jupyter. This project runs from source. `package = false`
  prevents an editable install from writing metadata into the synchronized checkout. Test any
  distribution build in a separate working copy. Verify Python and numerical compatibility
  before changing the supported version range.
- Check modified Slurm scripts with `bash -n scripts/slurm/job.slurm`. The project uses LF for
  Bash and PowerShell 5.1-compatible local commands. Tests and lint run manually.
- After validation, customize the README above its template credit and the study-specific style.
  Remove `_template/` from the initialized project when setup is complete. For template work,
  test the initializer too, including `ruff format --check _template`, in a disposable copy.

### Editor and temporary work

Both launchers route the environment, bytecode, temporary files, pytest, coverage and Ruff
outside sync. The Windows helper shares its package download cache. The portable launcher also
routes mypy, Matplotlib, IPython, Jupyter runtime and model caches. Set any remaining cache
locations explicitly before importing the relevant packages.

In VS Code select the external `.venv/Scripts/python.exe` (Linux `.venv/bin/python`) and the
same notebook kernel. Check `sys.executable` after restart. An editor or named kernel started
separately also needs the cache settings. Use a unique kernel name per checkout if registering one.

For concurrent work use `paths.new_workspace()` or `paths.new_workspace("codex")`, substituting
`"claude"` or `"other"` as appropriate. Use pytest's `tmp_path` for generated fixtures. Preserve
valuable outcomes in the project before cleaning owned temporary files.

## Experiment 0

The bundled [configuration](../config/experiment0/example.yaml) exercises the whole local
workflow. The three variants are artificial distributions. Their scores provide no evidence
about a model's accuracy.

1. [The script](../scripts/experiment0.py) asks [the loader](../src/data/loaders.py) to draw
   2,000 values for each variant from a fixed seed. There is no training, download or private input.
2. [The result writer](../src/utils/results.py) stores all three variants in two compressed
   batches of 1,000 draws each. `--verify` checks completeness and prints the file hashes.
3. [The example notebook](../notebooks/experiment0/example_analysis.ipynb) reads the validated
   batches. The runner produces two PDFs in `output/experiment0/figures/example_analysis/`
   and rebuilds `output/All_Results.md` and `output/CAPTIONS.md`.
4. [Numerical tests](../tests/test_results.py) compare the arrays byte for byte with independent
   reference draws. A [fresh-kernel test](../tests/test_example_notebook.py) checks the report.

For a real study, use experiment 0 to validate the actual inputs, pre-processing, numerical
tolerances, resources, interruption recovery and collection on the target hardware. Replace the
example recipe, launcher, tests and report together. Set pass criteria before scaling. See the
[VSC validation steps](VSC.md#validate-on-the-target). A passing demonstration covers only
the paths it exercised.

## Results and recovery

```text
output/experiment0/results/synthetic-v1/
  batch-000000.npz    all variants, draws [0, 1000)
  batch-000001.npz    all variants, draws [1000, 2000)
```

Each NPZ contains a finite little-endian float64 matrix and a JSON manifest with schema,
configuration, batch ID, draw range, shape, dtype, generator, NumPy version, completion status
and SHA-256 of the score bytes. Pickled data are disabled. `load(cfg)` returns the named arrays
in YAML order. `read_batch` checks a single partition. Use the recorded runtime for each version.

- To run a single batch use `python -m scripts.experiment0 --batch 0` in the locked environment.
  With no arguments the script validates completed batches and fills gaps. Each writer claims one
  batch, flushes a temporary sibling, verifies the round trip and renames the file. Reserve one
  writing site per version. File synchronization cannot coordinate locks across machines.
- Once writers stop, run `--verify`. Preserve its inventory independently with the commit, library
  pins, inputs, resolved configuration, lock and runtime hashes, hardware, job IDs and timestamps.
  Follow [result collection](VSC.md#result-collection) for verified copies.
- If a run stops, check live workers, scheduler state and receipts. Preserve incomplete files
  and locks until ownership and contents are clear. Isolate confirmed stale files with approval,
  resume missing work and verify the full version. Preserve conflicts. Give a changed method a
  new version.
- The example regenerates a tiny random stream per worker to keep draw order deterministic.
  For expensive work, use scientifically valid independent streams, stable task IDs and batches
  sized for memory and affordable retries. Checkpoint long tasks, group tiny files and verify
  complete coverage. Dense arrays suit NPZ. Immutable Parquet partitions can suit tabular queries.
  Avoid shared writable SQLite/WAL databases on synchronized or parallel storage.

## Notebooks and figures

Keep reusable operations in `src/` and orchestration in `scripts/`. Notebooks explain results.
Import functions and classes, display figures inline and end with one code cell printing the
complete report in section order.

- Centralize colours, typography and dimensions in [style.py](../src/visualize/style.py).
  Use `figsize` with `WIDTH_FULL`, `WIDTH_HALF` or `WIDTH_THIRD`. Check legibility and colour
  accessibility at final A4 size. Document venue-specific exceptions.
- Give [FigureSaver](../src/visualize/figures.py) a relative notebook ID without `.ipynb`, such
  as `experiment0/0a/report`. Each report owns its numbered PDFs and `_figures.json`. Only
  manifest-owned PDFs with matching hashes can be cleared automatically. Preserve changed files.
- [The runner](../src/utils/run_notebooks.py) executes Python notebooks in separate processes.
  Use `--only experiment0/example_analysis` to select one or `--summaries-only` to rebuild from
  existing reports. `--workers` and `--threads` share the CPU budget. Only `%matplotlib inline`
  receives special handling. Use a Jupyter runner for kernel-specific features.
- Keep the final text in `_stdout.txt` and inspect `_failure.txt` on failure. Both aggregate
  Markdown files sort by notebook path. `All_Results.md` preserves the final text verbatim.
  `CAPTIONS.md` lists paper-ready descriptions in drawing order. Describe data, axes and
  conditions in captions and reserve interpretation for the paper.

## Data, models and credentials

Git holds source, configs, tests, reviewed notebooks, metadata, lock and approved summaries.
Google Drive can additionally protect permitted private inputs, results, figures, weights and
manuscripts. Respect licence and institutional restrictions. Verify synchronization and maintain
an independent, restorable copy of irreplaceable material.

| Asset | Rule |
|---|---|
| Raw data and annotations | Keep authorized originals immutable in `data/raw/`. Record provenance, licence, version, shape, checksum, ordering and preprocessing without exposing records. `raw_input(name, sha256)` checks identity. |
| Processed data | Keep reusable inputs in `data/processed/`. Protect curated or expensive versions. Cache reproducible transformations externally. Write completion markers last. |
| Pretrained weights | Use project checkpoints for modest assets and a dedicated `models_dir()` for large replaceable local copies. Keep an authorized, verified PROJECT copy for cluster use. Avoid downloads at job startup. |
| Trained weights | Protect the model, optimizer and required resume state on persistent storage with independent recovery. |
| Manuscripts | Reference approved figures and tables by sibling-relative path. Preserve sources, bibliographies, submissions, reviews and final PDFs. Leave Better BibTeX outputs untouched. |

Before staging a model, check licence, permissions, bytes and file limits. Record model ID,
revision, source, expected size, SHA-256 and logical location. Verify the staged digest and test
offline loading inside the target runtime. Document any missing permission or storage capacity.

Keep LaTeX intermediates outside sync. Check project settings before running
`latexmk -pdf -outdir="ABSOLUTE_WORK_PATH/build/paper" main.tex` from the manuscript folder.
For a release, copy selected assets to a fresh versioned submission folder and verify checksums.

### Secrets and publication

Call `src.utils.credentials.require_secret("HF_TOKEN")` inside the trusted operation that needs
the value. Use an OS credential store, approved scheduler mechanism or short-lived process
environment. The optional Windows helper supports `project-secret status HF_TOKEN` and
`project-secret run HF_TOKEN -- "ABSOLUTE_PYTHON_EXE" "ABSOLUTE_TRUSTED_SCRIPT"`. Scope access
to a reviewed executable and script. Use fake values in tests. Never copy credentials to VSC,
log the environment or put secret values in commands, configs, notebooks, receipts or Git.

Check `git check-ignore -v --no-index PATH`, `git ls-files -- PATH` and `git diff --cached`.
Ignore rules do not untrack files. Never force-add assets. Review cells, captions, logs and
summaries for private rows, identifiers, paths and secrets. Allowlist only exact paths for other
approved summaries or publication figures. Report exposure promptly for containment and rotation.

## Code and records

Use small functions with descriptive names. Keep numerical logic independent of schedulers
and editors. Test observable behavior, including failed writes, invalid inputs, reruns and
recovery. Explain assumptions and non-obvious decisions in comments. Avoid duplicating code
between scripts and notebooks.

| Location | Responsibility |
|---|---|
| `config/` | Explicit YAML schemas for recipes and sweeps. Save the resolved configuration with each run. |
| `scripts/` | Thin experiment entry points and Bash or Slurm launchers. |
| `src/data/` | Input validation, reusable loaders and sample generation. |
| `src/utils/paths.py` | One path resolver. Use `config_path("experiment1/baseline")`, `results_dir("scores.csv", experiment="experiment1")`, `logs_dir("experiment1")` and `manifests_dir("experiment1")`. |
| `src/utils/` | Configuration, credentials, development tools, logging, results, reports, Slurm submission and upkeep. `atomic.py` replaces a single completed file. Coordinate concurrent writers separately. |
| `src/visualize/` | Shared visual style, PDF export and captions. |
| `tests/` | Offline behavioral tests, synthetic fixtures and mocked Slurm. Use actual target validation for cluster claims. |
| `output/<experiment>/` | Keep compact `.log` files, manifests, figures and numerical results separate. Record IDs, shapes, timings and failures without sensitive rows. |

Use one project branch, normally `main`, locally, on GitHub and on VSC. Review the diff before
authorized commits and pushes. The [deployment procedure](VSC.md#deploy-on-leuven) protects
running jobs. Keep the following records short enough to use during a run.

- [README](../README.md) explains the study, inputs, commands and expected results.
- [CHANGELOG](CHANGELOG.md) records substantive changes in short bullets, newest date first
  (`DD-MM-YYYY`). [AGENTS_MEMORY](AGENTS_MEMORY.md) keeps the configuration, revision,
  job IDs, outcome, evidence paths, useful lessons and expensive failures.
- [AGENTS.md](../AGENTS.md) gives working boundaries. [CLAUDE.md](../CLAUDE.md) imports them.
  Editor settings aid local development. Neither instructions nor editor settings execute tests.

### Reviewed cleanup

Run `python -m src.utils.clean_run` in the locked environment to preview disposable output.
`--processed` adds processed inputs. Stop writers and inspect **every** listed file, including
logs, manifests and reports. If a whole root is authorized and recoverable, use the same scope
with `--clean --approve HASH` and its preview digest. A changed inventory needs another review.
Leave mixed roots alone. The hash detects changes and grants no permission.

The utility excludes results, submission receipts and protected asset trees. It does not manage
external environments or cluster scratch. Check all active, queued and recoverable users before
removing owned temporary work. Preserve unique evidence and verify recovery first.

## Shared library submodules

The [VSC Library](https://github.com/andreasgoethals/VSC_Library) is required and included. The
[TFM Library](https://github.com/andreasgoethals/TFM_Library) for tabular models and
[DM Library](https://github.com/andreasgoethals/DM_Library) for decision models are optional.
These are read-only references. Read guides, papers and implementation snapshots in place.
Cite paths and symbols and record the pin used for a decision.

`.gitmodules` records the URLs. Gitlinks pin exact revisions. Check `git ls-files --stage -- vsc-library`
for mode `160000`. Use `git submodule update --init -- vsc-library` for a registered pin.
If only the gitlink is missing, verify the existing URL and desired revision against the canonical
template before restoring the registration. For a wholly unregistered library choose only the
relevant command.

```powershell
git submodule add -b main https://github.com/andreasgoethals/VSC_Library.git vsc-library
git submodule add -b main https://github.com/andreasgoethals/TFM_Library.git tfm-library
git submodule add -b main https://github.com/andreasgoethals/DM_Library.git dm-library
```

Read the library changelog, inspect `python -m src.utils.update_library --library vsc-library`
and review `git diff --submodule=log` after an authorized `--update`. Review the registration
and pin before publishing. Dependabot can propose updates. Never change a pin in use by jobs.

Keep shared fixes in the canonical library checkout. Exclude consumer libraries from packaging,
testing, linting and formatting. Only TFM and DM allow the ignored `PROJECT_SPECIFIC.md`
described in their instructions. Keep durable decisions in the parent project's docs.
