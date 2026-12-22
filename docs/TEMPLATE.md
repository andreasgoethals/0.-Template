# Research repository template

Andreas Goethals · KU Leuven · machine learning for tabular data
Contact: andreas.goethals@kuleuven.be · [Canonical template](https://github.com/andreasgoethals/0.-Template)

**A starting point, not a compliance contract.** Keep project-specific decisions in the project's
README/docs. Adapt deliberately and explain deviations. This file contains the portable policy;
copying it into an existing repository does not authorize moving data or changing active campaigns.

[Local development](#local-development) · [Results](#native-results-and-recovery) ·
[Existing projects](#migrating-an-existing-repository) · [Cleanup](#cleanup-and-retirement) ·
[Cluster runbook](VSC.md) · [Library pins](#shared-library-submodules)

## Layout

```text
├── config/experiment0/example.yaml    replace with validation configs
├── data/
│   ├── raw/                          immutable inputs, outside Git
│   └── processed/                    reusable, rebuildable cache
├── docs/
│   ├── TEMPLATE.md                   this policy
│   ├── VSC.md                        project commands, storage and measured settings
│   ├── CHANGELOG.md                  short dated changes
│   └── AGENTS_MEMORY.md              run evidence and reusable lessons
├── notebooks/experiment0/example_analysis.ipynb
├── output/
│   ├── All_Results.md                all final notebook summaries
│   ├── CAPTIONS.md                   all paper captions
│   ├── manifests/submissions/        generated submission receipts; preserve
│   └── experiment0/                  add experiment1, experiment2, ... as needed
│       ├── figures/<notebook>/       PDF figures and report metadata
│       ├── logs/                     compact .log files
│       ├── manifests/                resolved configuration and provenance
│       └── results/                  retained numerical results
├── scripts/experiment0.py            synthetic batch execution and verification
├── scripts/slurm/job.slurm           experiment launcher; adapt resource/runtime TODOs
├── src/
│   ├── data/loaders.py               verified inputs and synthetic generation
│   ├── utils/
│   │   ├── paths.py                  storage policy and path resolution
│   │   ├── dev.py / credentials.py      local uv routing and credential access
│   │   ├── results.py / migrate_example.py   native batches and rehearsal
│   │   ├── atomic.py                 complete-file text replacement
│   │   ├── clean_run.py              preview/cleanup of disposable output
│   │   ├── run_notebooks.py          notebook subprocesses and aggregate reports
│   │   ├── submit_jobs.py            resumable submission of independent ready jobs
│   │   ├── logging_setup.py          console and .log output
│   │   ├── update_library.py         inspect/update one registered library pin
│   │   └── config.py                 example YAML loader
│   └── visualize/
│       ├── style.py                  shared project style, A4 dimensions
│       └── figures.py                PDF FigureSaver
├── tests/                           behavioral tests, not template compliance
├── vsc-library/                     pinned read-only reference
├── _template/                       initializer and adoption guide; remove after setup
├── .github/dependabot.yml            VSC pin-update proposals
├── .vscode/settings.json             imports, notebooks, tests and library protection
├── .gitignore  .gitattributes  .gitmodules
└── AGENTS.md  CLAUDE.md  README.md  LICENSE  pyproject.toml  uv.lock (after initialization)
```

`__init__.py` files mark packages; `.gitkeep` retains empty directories. Create extra source
packages as needed. `checkpoints/`, `runtimes/` and `cache/` are generated asset namespaces,
not tracked scaffolding; their cluster locations are on PROJECT.

## Local development

### Initialize a new project

Use the GitHub template for independent history. Clone into the numbered research project.
The canonical template and literature folders are exceptions to this layout.

```text
7. Risk Study/
  RiskStudy/                 Git checkout in synchronized storage
    config/ data/ docs/ notebooks/ output/ scripts/ src/ tests/
    pyproject.toml  uv.lock  AGENTS.md  CLAUDE.md
  Risk Study Paper/          create when starting the paper
  Presentations/ Archive/    only if needed
~/Project Work/RiskStudy/    separate physical location outside both sync roots
  .project-root  .venv/  cache/  temp/  tests/
  agents/{codex,claude,other}/  scratch/  models/  logs/  build/
```

From that fresh checkout, use an installed Python 3.11 or 3.12 and uv. Review the dry run,
repeat without `--dry-run`, check the diff, then initialize the registered VSC pin. If the gitlink
is missing, follow [library registration](#shared-library-submodules). No sibling, Git changes,
package installs or deletions are performed by the initializer.

```powershell
python -B _template/init_project.py "Risk Study" --repo-name RiskStudy --package-name risk_study --description "Synthetic risk study" --dry-run
git submodule update --init -- vsc-library
```

The display name determines the heading and sanitized environment prefix. The repository
identifier defaults to that name and selects the VSC asset namespace. Set it explicitly to
the actual repository name when different. Keep it unique within the allocation. Distribution
metadata defaults to lowercase alphanumerics, while Python imports remain `src.*`.
`--paper-name` defaults to the display name plus ` Paper`. `--work-name` defaults to the physical
checkout basename. Supply author, email and a public HTTPS `--repo-url` where needed. Review
authorship and licence before release. Do not use the project name as a credential or include private identifiers. Keep the initializer until validation, then retire only
the reviewed template-only files and adjust README links.

### Lock and run

The placeholder package cannot be locked. **Initialize first**. With the optional Windows
helper, from a matching checkout and work folder, use the commands below. Inspect its paths
before syncing. For a custom work name, explicit override, Linux or no helper, substitute
`python -B -m src.utils.dev` for `project-uv` throughout. Both launch uv directly and use
the same checkout marker. Only the helper uses the shared package download cache.

```powershell
project-uv paths
project-uv lock --python 3.12
project-uv sync --locked --extra dev
project-uv run --locked --extra dev python -m pytest -q
project-uv run --locked --extra dev python -m ruff check .
project-uv run --locked --extra dev python -m scripts.experiment0
project-uv run --locked --extra dev python -m scripts.experiment0 --verify
project-uv run --locked --extra dev python -m src.utils.run_notebooks
```

Commit the initialized project's reviewed `uv.lock`. Subsequent clones skip lock creation.
Keep the existing 3.11–3.12 window, NumPy <3 and pandas <3 until compatibility and scientific
regressions have been tested. Python 3.12 is the reference here. Adapt that choice to the study.
Record the Python patch, uv version, lock hash and relevant hardware. Update intentionally
with `lock --upgrade-package NAME`, inspect the lock diff and repeat locked sync and validation.
The dev extra includes testing, lint, kernel and clean notebook checks. Source imports resolve
from the checkout. uv package installation is disabled to avoid editable build files in Drive.
Normal packaging metadata remains available. Do packaging work from a disposable source copy.

### Work ownership and editor setup

- Default to `%USERPROFILE%\Project Work\<work name>` or `~/Project Work/<work name>`.
  For a different checkout set **an absolute full path** in process-local `PROJECT_WORK_DIR`
  and use the portable launcher. For example, in PowerShell use
  `$env:PROJECT_WORK_DIR = Join-Path $HOME 'Project Work/RiskStudy-review'`, in Bash
  `export PROJECT_WORK_DIR="$HOME/Project Work/RiskStudy-review"`. Never share a venv across
  worktrees. Stop on marker mismatch or unmanaged contents. Inspect ownership before recovery.
  Do not set global project overrides. Avoid bare uv, manual links and Git Bash path conversion.
- Both routes set `UV_PROJECT_ENVIRONMENT`, copy mode, temp, bytecode, pytest, coverage and
  Ruff locations. The portable launcher also routes mypy, Matplotlib, IPython, Jupyter runtime
  and model caches. When using the helper, set application-specific cache paths explicitly
  before importing those frameworks. Use a project-only model location, never a global model pool.
  Verify real paths from the running process. Select the printed external environment's
  `Scripts/python.exe` (Linux `bin/python`) in VS Code via **Python: Select Interpreter** and
  select the same notebook kernel. Editor subprocesses need the same environment variables.
- Register a named kernel only when needed with
  `project-uv run --locked --extra dev python -m ipykernel install --user --name risk-study --display-name "Risk Study"`.
  Check `sys.executable` after restarting. Keep kernel names distinct across worktrees. Remove only
  a verified obsolete kernelspec. Registration alone does not persist launcher environment variables.
  Launch the editor from a configured shell or use local user settings for caches and bytecode.
- Use `paths.new_workspace()` for concurrent temporary outputs and
  `paths.new_workspace("codex")` (or `"claude"`, `"other"`) for isolated agent work. Retain
  valuable discoveries in project docs. Clean only owned, validated disposable artifacts.
  Keep fixtures in tests, temporary repositories and synthetic files in pytest's external tmp_path.
  Tools may create internal links inside disposable environments. Never link the repository to them.
- No junction conversion by deletion. Inventory each link and actual target, all consumers and
  current files. Protect and independently verify the target. Configure explicit paths, test all
  replacement workflows, then with authorization remove only the link entry using the appropriate
  platform primitive. Verify target identity and contents again. Never recursively delete a link.

### Paper, data and models

Use sibling-relative references to stable approved PDFs and tables. For a release, copy only
selected assets into a **new versioned** submission folder and verify checksums. From the paper
folder run e.g. `latexmk -pdf -outdir="ABSOLUTE_WORK_PATH/build/paper" main.tex` with that
placeholder replaced. Check the project's latexmk configuration first. Preserve manuscript,
bibliography sources, submission assets, reviewer responses, historical versions and final PDFs
in protected storage. Never overwrite Better BibTeX outputs. Zotero Desktop's local API supports
routine reading. Optional project-zotero checks Web API access only when authorized.

| Asset | Protection and access |
|---|---|
| Raw or valuable annotations | Keep authorized originals in data/raw and curated inputs under data. Record source, licence, version, shape, checksum, ordering and preprocessing without records. Use `raw_input(name, sha256)` for verified raw files. Missing inputs fail. |
| Processed data | Keep expensive, curated and irreproducible versions protected. Use external cache for reproducible transformations and downloads. Publish completion markers last. |
| Modest pretrained weights | Project checkpoints locally when permitted and a verified persistent VSC project copy. |
| Large replaceable weights | Persistent project-specific VSC copy and optionally local `models_dir()` for execution. No startup downloads. |
| Trained or fine-tuned weights | Persistent PROJECT and independent verified recovery, including optimizer and resume state where needed. Local copies as necessary. |

Before staging weights verify licence, permissions, bytes and inode headroom. Record model ID,
revision, version, source, licence, expected bytes, SHA-256 and logical locations in a small
manifest. Copy to separate staging, compare the digest, test offline loading in the target runtime
and record acceptance. Keep sensitive paths private. If quota or terms block a VSC copy, stop
and document the gap. Neither PROJECT nor a synchronized folder is an independent recovery plan.

### Credentials and Git

Call `src.utils.credentials.require_secret("HF_TOKEN")` only inside a trusted operation.
Inject just the requested variable with an OS credential store, approved scheduler mechanism
or short-lived process environment. The optional Windows helper supports
`project-secret status HF_TOKEN` and
`project-secret run HF_TOKEN -- "ABSOLUTE_PYTHON_EXE" "ABSOLUTE_TRUSTED_SCRIPT"`.
Use a reviewed executable and script, never wrap a general shell or whole test suite.
Other example names are `ZOTERO_API_KEY` and `TYPESAFE_API_KEY`. Never log values or dump
environments. No secrets in arguments, files under sync, notebook outputs, receipts, Slurm
scripts or shared configuration. Never transfer local credentials or private keys to VSC.

Git tracks tests, code, reviewed notebooks, metadata, lock and approved human-readable summaries.
Google Drive additionally protects permitted private assets. Verify sync independently and follow
institutional restrictions even if that requires a different authorized physical location.
Add only exact reviewed exceptions to .gitignore for other summaries or publication figures.
Review all cells, captions, logs and summaries for private rows, identifiers, paths and secrets.
Use `git check-ignore -v --no-index PATH`, `git ls-files -- PATH` and `git diff --cached`.
Ignore rules cannot untrack files or undo exposure. Never force-add assets. Stop and report
any exposure for appropriate recovery and rotation.

## `config/`

YAML files may describe runs or sweeps and may be flat or nested within an experiment.
The example uses a strict schema. Define the real study schema explicitly. Save the resolved configuration with each run.

### Experiments

Default to matching **`experiment0`, `experiment1`, `experiment2`, ...** folders under
**`config/`, `notebooks/` and `output/`**, with experiment first. Add only experiments that exist.
Shared `general/` folders, flat small projects and established layouts remain valid deviations.
Preserve existing results, run identities and resume paths when adopting this organization.

**Experiment 0 is VSC validation**, before expensive research: exercise relevant input/config,
CPU/GPU, numerical/output, resource and recovery behavior on the actual target environment.
Split into `experiment0/0a/`, `experiment0/0b/`, ... as useful, mirroring stages across all three
trees. Define coverage, pass criteria and commands in `docs/VSC.md`; keep evidence with outputs
and outcomes in agent memory. Revalidate affected behavior after changes. Local tests, a
synthetic example notebook or Slurm exit 0 alone do not establish VSC acceptance.

## `data/`

- `raw/`: immutable datasets; never commit, force-add, clean automatically or paste private rows into docs.
- `processed/`: reusable derived inputs; delete only when deliberately rebuilding them.
- Weights and resumable checkpoints belong in `checkpoints/`; reusable caches in `cache/`.
  Use `paths.py` so these resolve to PROJECT on VSC. Keep assets outside Git and retain licences.

## `docs/`

Use Markdown and uppercase filenames. `TEMPLATE.md` is generic; the other files describe this project.

- **`CHANGELOG.md`**: newest date first, `DD-MM-YYYY`; one concise bullet per substantive change.
  Be as short as possible while remaining complete; large changes may need more explanation.
- **`AGENTS_MEMORY.md`**: read before working. Keep compact run records (config/revision, job IDs,
  outcome, key result/evidence path), failed attempts and other reusable lessons. Record uncertainty;
  submission is not completion. Keep it organized, newest first, without losing useful evidence.
- **`VSC.md`**: fill in this project's paths, runtime specifications, quotas, cluster/partition,
  measured resources, validation gates, submissions, publication, resume, cleanup and backup steps.
  Shared infrastructure references remain in the read-only VSC Library.

### Development and VSC validation loop

**Use one Git branch throughout the project**, normally `main`, locally, on GitHub and on VSC.
Do not create feature/test branches or switch branches to deploy. Preserve an existing project's
chosen branch. A frozen DATA checkout at a recorded commit may protect active jobs without creating
another branch; otherwise wait until that checkout is unused before pulling.

1. **Edit locally**, then run relevant local tests, lint and any affected notebooks. Fix failures
   before deployment; keep dependency/container specifications reproducible in Git.
2. **Review, commit and push** the tested revision when authorized. Record its commit and library
   pins. Do not use ad hoc remote edits or untracked file copies as the deployed implementation.
3. **Use SSH to update the DATA checkout** with `git pull --ff-only`; first verify its branch,
   clean state and that no active/queued/resumable job needs its current revision. Otherwise use
   a separate DATA checkout. Verify the remote commit equals the intended published revision and
   inspect pinned submodules before testing; never pull into a checkout still used by jobs.
4. **Test extensively on the actual VSC target through Slurm**, within the task's authorization.
   Local passes do not replace container/architecture, CPU/GPU, native I/O, numerical, integration,
   checkpoint/restart and publication tests relevant to the change. Define coverage and pass criteria;
   start bounded, then expand after gates pass. Parallelize independent checks under the speed policy.
   Keep dependencies in PROJECT containers, retained assets/results on PROJECT and temporary work
   on native SCRATCH. Consult the read-only VSC Library and current official guidance when unsure.
5. **Inspect the evidence directly**: read `.log` files, stderr, Slurm states/exit codes, resource
   use and required artifacts for every submitted test. Investigate warnings, incomplete coverage
   and failed/missing outputs; submission or exit 0 alone is insufficient. Record revision, image
   hash, configs, job IDs, results and unresolved limits in manifests and agent memory. Fix locally
   and repeat this loop, preserving successful evidence and compatible resume state.
6. **Finish with cleanup**, not abandoned files: track temporary checkouts, scripts, transfers,
   test artifacts and workspaces created on every tier. Publish/verify retained evidence first,
   confirm no active/queued/resumable consumer, then remove only the exact obsolete owned paths.
   Keep a compact ledger of cleanup completed or deferred, with the reason and next action.
   Preserve required DATA records, PROJECT assets/containers and backups; never wipe shared roots.

Use the task's existing compute/install/migration authorization; scoped cleanup of its own disposable
work is part of finishing it, after the checks above. A documentation-only change needs local document
checks rather than an unrelated VSC campaign. Report local and actual VSC
validation separately; if required cluster testing is blocked or unauthorized, state what remains.


For SSH, manual MFA, monitoring, storage choices, staging, resource measurement, site limits and submission recovery, use [docs/VSC.md](VSC.md).

## Native results and recovery

The original example simulated scores in the notebook and persisted **no** numerical files.
Now `scripts/experiment0.py` reproduces the same seeded sequence through the data loader.
`src/utils/results.py` is the single reader and publisher. The synthetic example uses

```text
output/experiment0/results/synthetic-v1/
  batch-000000.npz    all variants, draws [0,1000)
  batch-000001.npz    all variants, draws [1000,2000)
```

- Plan by fixed draw ranges, independent of job count. The YAML list defines variant order.
  Each compressed NPZ contains a little-endian float64 matrix (variants × draws) and canonical
  JSON with schema, experiment, resolved config and version, batch ID, zero-based half-open
  range, shape, dtype, generator, NumPy version, status and SHA-256 of C-order score bytes.
  No pickled data. Invalid scores, unknown members, mismatched configs and incompatible
  NumPy versions fail closed. Use the recorded runtime for historical results.
- `python -m scripts.experiment0 --batch 0` runs one batch. Without arguments, existing
  validated batches are reused and gaps filled. A per-batch exclusive claim protects cooperating
  writers. The writer flushes a unique sibling, verifies the round trip, then renames.
  A completed run has exactly the planned files. `--verify` prints a JSON inventory of
  file hashes. Preserve that inventory independently with the source commit, library pins,
  input and lock hashes, runtime/SIF, hardware, allocation, job IDs and timestamps.
- Use one authoritative writer site per version. A sync client cannot coordinate locks
  between machines. Quiesce before verifying or collecting. An interruption may leave
  a claim or partial file. Check live workers, scheduler state and receipts. Inventory
  and preserve remnants, compare their contents, isolate only reconciled stale files with
  permission, then rerun missing work and verify the whole version. Never replace a
  conflicting file. Use a new version for methodological changes.
- For collection use [VSC publication](VSC.md#result-collection). `load(config)` returns
  the variant arrays in original order. Use `read_batch` for one validated partition.
  Keep the YAML small and public. Operational metadata belongs outside the numeric arrays.
- This is an example for dense arrays, not a universal database. Each synthetic worker
  cheaply regenerates the same small draw stream to preserve historical order. For expensive
  work use stable task IDs and independent, scientifically valid RNG streams. Choose batches
  that fit memory and limit lost work. Publish checkpoints to protected storage during a long
  task. Group small tasks per worker, compact validated shards before collection and retain
  a verified coverage index. For tabular queries consider immutable Parquet partitions.
  Preserve efficient existing layouts. Avoid a constantly rewritten monolith or shared
  SQLite/WAL on synchronized or parallel storage.

## Migrating an existing repository

**For a project agent:** read its instructions, implementation, the template, this guide and
the individualized brief. Compare capabilities and identify project-specific deviations.
Do not run the initializer in an existing project. Keep the existing design when it already
meets coverage, safety, reproducibility, file-count and usability needs. Never replace research
logic with synthetic examples. Treat migration, publication and cleanup as separately scoped
operations. Review the plan before moving anything.

| Gate | Required evidence before continuing |
|---|---|
| A. Inventory | Map all local, VSC, backup and recovery locations and consumers, including ignored files, databases, historical branches, worktrees, links, job queues and resume paths. Record original trees, file counts, logical bytes and per-file hashes. Classify authoritative, derived, unique local, unique VSC, duplicate and conflicting versions by scientific identity. |
| B. Protection | Quiesce mutable sources or take consistent snapshots. Establish independent, authorized recovery copies of irreplaceable material and prove a restore. Check permissions, quotas, sync state and headroom for parallel representations. Freeze published versions. |
| C. Dry run | Show before/after trees, mapping of every identity, expected counts and bytes, proposed changes, exclusions, risks, proposed eventual retirements, owners, rollback paths and stop conditions. Record old dependency and runtime details. |
| D. Convert | Write alongside originals or in separate protected staging, locally and on VSC. Keep source inventories immutable. Record each partition's inputs, schema, output hashes, progress and errors. Make retries idempotent and reject duplicate identities. |
| E. Validate | Compare with an independent reader against the source inventory and scientific checklist below. Prove complete coverage in both directions. Preserve all conflicting or uncertain representations. |
| F. Exercise native code | Change producers, readers, resume/completeness checks, collection, analysis, cleanup and reporting together. Regenerate representative cases, interrupt and resume, compare with conversion and test invalid inputs. |
| G. Rebuild analysis | Run notebooks from clean kernels with new dependencies. Inspect all cells, tables, figures, captions, printed reports and published numbers. Reconcile every discrepancy. |
| H. Verify both sites | Independently check local and VSC authority, runtime, provenance, coverage, recovery, collection checksums and permissions. Run authorized target-node validation through Slurm. Never use one site to silently overwrite the other. |
| I. Accept | Record exact revisions, commands, accepted evidence, unresolved differences and explicit cutover decision. Test rollback by restoring old readers, paths, environment and known-good results in isolation. Keep rollback usable. |
| J. Retire | Only after acceptance, recovery and authorization, verify every consumer and retire exact redundant files or environments. Record retained exceptions and reasons. |
| K. Recheck | Repeat inventories, integrity, completeness, resume, notebook and report checks after cleanup. Verify targets of removed links and retained recovery copies. |

Compare dataset IDs and versions, sample identifiers and row order, train/validation/test
membership, models and versions, folds, seeds, hyperparameters and trials. Compare predictions,
probabilities, labels, thresholds, metrics, training and inference times, status, missing values,
failures and partial runs, shapes, dtypes, metadata, checkpoints, historical versions and
reproducibility provenance. Never infer equivalence from filenames or sizes. Even identical
hashes do not prove a consumer can lose its path. An empty Drive queue is insufficient proof
of sync, and Git cannot recover ignored assets.

No silent drops, deduplication, averaging, relabeling, reordering, rounding or overwrites.
Compare deterministic bytes directly. When compression, timestamps or container metadata
differ, document the cause and check exact decoded values, order, dtypes, missing masks and
metadata separately. New nondeterministic runs need independently justified predeclared criteria.
Never use a tolerance to hide conversion differences. If evidence fails, stop cutover, keep
both copies, restore the previous pointers and report the discrepancy.

### Rehearse on synthetic evidence

Run `python -m pytest -q -s tests/test_results.py` inside the locked dev environment.
The fixture independently recreates the original 6,000 scores, 60 ordered NPY chunks and
a JSON inventory. The example importer only understands that explicit schema. Run
`python -m src.utils.migrate_example SOURCE SEPARATE_STAGE` for preflight, then add
`--apply` only for an authorized synthetic fixture. It validates before writing, never removes
sources, uses native batches and rechecks both representations. Never point it at real studies.
Adapt a reviewed converter and independent comparator for the actual historical schemas.

### Cleanup and retirement

`python -m src.utils.clean_run` lists candidates. `--processed` additionally previews processed
inputs. Stop all writers. Inspect ownership, value and recoverability of **every** listed file.
Only if the whole listed set for one root is disposable and authorized, repeat with
`--clean --approve HASH` using its preview digest and the same scope. A changed inventory
needs a new review. Leave mixed roots alone. This is a deliberate tightening of the old
`--clean` interface. It never cleans external environments or scratch. Protect custom
evidence trees explicitly before adopting it. A digest is a change detector, not permission.

Before retiring any venv, Conda environment, interpreter, kernel, cache, QA checkout or
worktree, capture interpreter and package versions, lock and build details. Rebuild separately,
verify dependencies and reproducibility, run tests, validate relevant experiments and rerun
every notebook. Switch VS Code, Jupyter, agents, scheduled tasks and automation. Check active,
queued and recoverable consumers, including other projects and shared helpers. Protect any
unique data and preserve rollback. Only then remove verified obsolete items with authorization.
Rebuild virtual environments from the lock instead of relocating them. For recovery set a new
external root, sync the known-good lock and recheck before retiring the broken environment.

### Troubleshooting

| Symptom | Action |
|---|---|
| uv reports invalid package or interpreter | Check initialization, installed Python versions, lock and selected extras. Avoid installing into the template. |
| Work marker conflict or linked folder | Stop, inspect physical targets and owners, then use a new dedicated absolute work path. |
| Missing inputs, incomplete results, changed PDF | Check source permissions, configuration, receipts, hashes and current writers. Preserve changed or historical files separately before regeneration. |
| Different notebook numbers | Check the kernel executable, version, data and lock against the manifest. Restart and run every cell in order. |
| New repository caches | Inspect the actual launching process, editor and tool-specific settings. Correct routing before reviewing cleanup. |

## `notebooks/`

Thin reports of finished computation: import logic from `src/`; no `def` or `class`.
Use the same experiment/stage folders as configs. Pass a relative path without `.ipynb`
to `FigureSaver`, e.g. `experiment0/0a/report`, so equal filenames cannot overwrite each other.
Display figures inline; save PDFs through the saver. The final code cell prints the complete
text report in notebook section order. When real reports exist, replace the synthetic example and its matching recipe, fixtures and tests together.

## `output/`

Use the resolver on every tier. Experiment/stage folders precede these categories:

- `logs/`: `.log` only; useful debugging context, IDs, paths, shapes, timings and failures.
  Keep compact and avoid secrets/raw rows; large detailed traces belong on PROJECT.
- `manifests/`: resolved config, code/library/runtime identities, progress and publication evidence.
- `results/`: retained scores, predictions and detailed numerical evidence on PROJECT; protected
  from routine cleanup. Archive/retire deliberately with backups, not as incidental "clean run" output.
- `figures/<notebook>/`: one PDF per figure, `_figures.json` captions, retained `_stdout.txt`
  final summary and `_failure.txt` when incomplete. The saver clears only manifest-owned PDFs with matching hashes. Review legacy manifests before replacement.

Two project-wide files stay directly under `output/`: **`CAPTIONS.md`**, grouped alphabetically
by relative notebook path and then drawing order; **`All_Results.md`**, one verbatim final-summary
block per relative notebook path, alphabetically sorted, retaining notebook section order.
Captions are paper-ready descriptions of axes/data/conditions; interpretation belongs in the paper.
The global `manifests/submissions/` holds submission receipts/locks and is protected from cleanup.

## `scripts/`

Long experiment entrypoints, Bash and Slurm launchers belong here; unrelated maintenance utilities
belong in `src/utils/`. `slurm/job.slurm` takes explicit DATA checkout, shared PROJECT root,
PROJECT SIF image, expected Git commit and Python arguments. It rejects unpacked runtimes, checks revision/dirty state,
uses isolated scratch caches, appends `.log` output, and never installs, pulls, checkpoints,
requeues or deletes workspaces automatically. The project implements and tests publication/resume.
Fill resource/module TODOs; adapt paths and experiment arguments together. Slurm Bash is Linux;
local commands use PowerShell 5.1 (no `&&`, ternary or `??`).
The stock launcher supports direct access to the selected durable root on either filesystem;
it does not implement cross-filesystem staging/publication or pass an execution-root override.
Adapt project launchers for that workflow, explicitly forwarding execution roots into containers;
retain native staged runtime bindings and publication dependencies where durable storage is inaccessible.

## `src/`

Importable logic; add packages freely. Generic defaults are editable, not a mandatory framework.

### `utils/`

- `paths.py`: central resolver; DATA reports, PROJECT assets, SCRATCH workspaces. Off-cluster,
  unset persistent roots resolve inside the repo; local scratch uses the external work directory.
  `results_dir("scores.csv", experiment="experiment1")`, `logs_dir("experiment1")` and
  `manifests_dir("experiment1")` align outputs; stage IDs such as `experiment0/0a` also work.
  `config_path("experiment1/baseline")` locates YAML; `figures_dir` mirrors notebook parents.
  `raw_dir`, `processed_dir`, `checkpoints_dir`, `cache_dir`, `runtimes_dir` use PROJECT;
  Local cache is external. `workspace_dir(run_id)` names disposable work. `resolve_writable` probes and fails without fallback.
  `execution_root`/`execution_dir` address explicitly selected working files independently of durable
  helpers; `describe()` logs both roots. No path-prefix rule assumes PROJECT means Lustre.
- `atomic.py`: sibling-temp then replace for text/metadata; not locking or a multi-file transaction.
- `clean_run.py`: list by default, require a reviewed digest with `--clean`. Optional `--processed` includes
  processed inputs. Across all experiments/tiers, preserve `results/`, `submissions/`, `workspaces/`,
  raw inputs, checkpoints, runtime images/environments, reusable `cache/`, libraries and markers.
  Reject linked paths/junctions and validate targets first. Stop writers and retain needed logs
  before cleaning; scratch cleanup needs its separate publication/ownership check.
- `run_notebooks.py`: recursively discover nonhidden Python notebooks, execute in subprocesses,
  capture final-cell stdout and rebuild reports. Partial reruns preserve other reports; failures
  are explicit. `--only experiment1/report` selects an ID. Only `%matplotlib inline` is ignored;
  kernel-specific features need a project Jupyter runner.
- `submit_jobs.py`: preview/submit a ready-job plan, maintain receipts and refill site capacity;
  see the VSC runbook for usage and failure recovery. No scientific workflow or gate is inferred.
- `logging_setup.py`: console and `.log`; call `setup(experiment="experiment1", run_id="...")`.
- `update_library.py`: inspect by default; explicit update/commit for one registered pin, never push.
- `config.py`: validates the synthetic recipe. Extend deliberately for real studies.

### `visualize/`

`style.py` centralizes sizes, typography, grid and colours **within this project**. The template
supplies A4 geometry/print settings; the project defines its own look/palette. Use `WIDTH_FULL`,
`WIDTH_HALF` or `WIDTH_THIRD` with `figsize`; make labels legible at final paper size and avoid
rescaling that shrinks text. Split dense panels; check grayscale/colour accessibility.
`figures.py` supplies `FigureSaver`: clear only the notebook's owned files before drawing,
number PDFs in drawing order, record captions atomically and leave figures open for inline display.

### `data/`

`loaders.py` separates synthetic examples and verified real inputs. Use the resolver; publish cache completion markers last,
so interrupted preparation cannot look complete.

## `tests/`

As many meaningful tests as needed, not one per module. Headers explain intent. Defaults cover
storage boundaries, cleanup, container-only launch/exit handling, concurrency budgets, mocked Slurm admission/recovery, notebook
reports, PDF/A4 behavior, atomic writes, initialization and library updates. `conftest.py` sets
imports/headless plotting and isolates storage in temporary directories. No real jobs are submitted.
There is no test CI/hook: agents run `python -m pytest -q` and `python -m ruff check .` before delivery,
plus experiment generation and `python -m src.utils.run_notebooks` after notebook/visualization changes. Local passes do not
certify VSC/runtime compatibility. Do not lint, format or test shared library contents.

## Shared library submodules

The template includes **VSC Library**; TFM/DM are independent optional references, not runtime packages.

| Library | Repository | Mountpoint / purpose |
|---|---|---|
| VSC | [VSC_Library](https://github.com/andreasgoethals/VSC_Library) | `vsc-library/`: infrastructure guides and Slurm examples |
| TFM | [TFM_Library](https://github.com/andreasgoethals/TFM_Library) | `tfm-library/`: tabular-model literature and upstream implementations |
| DM | [DM_Library](https://github.com/andreasgoethals/DM_Library) | `dm-library/`: decision-model literature and upstream implementations |

Initialize registered pins from the **DATA checkout** (locally, from the local repo):

```powershell
git submodule update --init -- vsc-library
git submodule status
```

To add a missing library, use only the needed command:

```powershell
git submodule add -b main https://github.com/andreasgoethals/VSC_Library.git vsc-library
git submodule add -b main https://github.com/andreasgoethals/TFM_Library.git tfm-library
git submodule add -b main https://github.com/andreasgoethals/DM_Library.git dm-library
```

`.gitmodules` records URLs; gitlinks pin exact revisions. Review and commit only the registration
and chosen mountpoint, then push when authorized. Never update a checkout used by active/queued jobs.
Read papers/snapshots in place, cite paths/symbols rather than snapshot line numbers, and record pins
with dependent evidence. Consumer submodules are read-only: no edits, refreshes, linting or tests.
Only TFM/DM's ignored `PROJECT_SPECIFIC.md`, made from their own template, is an exception;
durable project decisions belong in the parent's docs. VSC has no local-file exception.

Corrections belong in canonical `0. Literature` checkouts. That workspace's `scripts/maintain.py`
maintains libraries; after review/commit/push, `scripts/propagate_to_downstream.py --dry-run`
previews pin propagation and `--push` publishes it. It discovers existing registrations, never
adds unrequested libraries; pass `--root` for consumers outside the searched Projects tree.
For one consumer: `python -m src.utils.update_library --library vsc-library --update --commit`,
then an authorized `git push`. Alternatively update with `git submodule update --remote -- <mountpoint>`
and review `git diff --submodule=log`. Preserve local changes and read the library changelog first.

## Root files and tooling

- `README.md`: downstream project front page; retain only the short template-credit chapter at its end.
- `AGENTS.md`: shared agent instructions. `CLAUDE.md` imports it with `@AGENTS.md`; configure other
  agents explicitly if needed. Do not assume tests or instructions execute automatically.
- `LICENSE`: MIT, Andreas Goethals; third-party materials retain their own licences.
- `pyproject.toml`: Python 3.11–3.12, project metadata/dependencies and pytest/Ruff settings.
  Record reproducible environment specifications alongside it; package ranges are not a lockfile.
- `.gitignore`: exclude assets/environments/caches; keep only selected small reports. Root-specific
  rules start with `/`; unanchored `figures/` would also match nested output folders.
- `.gitattributes`: UTF-8 text with LF checkout for Linux scripts; avoid CRLF Slurm failures.
- `.gitmodules`: independent library registrations; exclude new mounts from packaging/lint/tests.
- `.vscode/settings.json`: source imports, root-relative notebooks, pytest/Ruff and read-only libraries.
- `.github/dependabot.yml`: proposes VSC pin updates; does not merge them or run project tests.
- `_template/README.md`: new/existing-project instructions. `init_project.py` validates and substitutes
  placeholders, skipping assets, submodules and linked directories; no install, Git mutation or deletion.
  Remove `_template/` after setup; verify template edits in an initialized throwaway copy.

Comments explain non-obvious **why**, not obvious mechanics. Keep docs short, structured and consistent.
All access/storage examples use placeholders for personal logins, allocations, paths and accounts;
never publish credentials, certificate contents or temporary authentication links.

### Receiving template updates

After the canonical update is reviewed and pushed, copy its `docs/TEMPLATE.md` byte-for-byte into
each explicitly selected downstream repository; compare hashes, review the one-file diff, commit
and push when authorized. New projects receive it with **Use this template**. Existing projects
do not update automatically: this document-copy workflow is separate from library-pin propagation.
It does not authorize changing downstream code, active campaigns or storage. Review adoption separately.
