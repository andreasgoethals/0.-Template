# Getting started

Install Git, [uv](https://docs.astral.sh/uv/) and Python 3.12 or 3.11. The examples use
3.12. Make that interpreter available locally before starting. Run the commands from the
checkout root on Windows or Linux. No workstation-specific launcher is required.

For a clone with a committed `uv.lock`, go straight to [Running the checks](#running-the-checks).

## Initialize a new project

On the [template repository](https://github.com/andreasgoethals/0.-Template), choose
**Use this template → Create a new repository**. Select the owner, study name and visibility.
This creates an independent history and can be used for a private study.

Choose **Fork** under an eligible owner if you need the shared history. A fork of a public
repository is public and includes earlier revisions. In either case, record the source
revision and its library pin before initialization.

Clone the new repository and check `git remote -v`. Its `origin` must point to the study.
Run the initializer only there. Replace the example names below. Preview before applying.

```sh
python -B _template/init_project.py "My Study" --repo-name MyStudy --description "A short research question." --dry-run
python -B _template/init_project.py "My Study" --repo-name MyStudy --description "A short research question."
git diff
git ls-files --stage -- vsc-library
```

Use `--author` and `--email` to replace the generic contributor and contact placeholders with
approved public metadata. Without an origin, supply `--repo-url` to replace the placeholder URL.
Review the URL, author, licence and package name. The paper folder is a sibling of
the repository. Its name defaults to the display name followed by ` Paper`, for example
`My Study Paper/` beside `MyStudy/`. Create it when needed. See [Paper builds](#paper-builds)
for the separate build directory. The initializer only fills in
the project metadata and source placeholders. See `python -B _template/init_project.py --help`
for naming options.

The shared reference library is a pinned submodule. If the last command shows mode `160000`,
run `git submodule update --init -- vsc-library`. A file-only copy can retain `.gitmodules`
without the pin. In that case, verify the library URL against the source revision, then
restore the exact pin in the new repository. Replace `LIBRARY_COMMIT` with the full hash
from `git ls-tree SOURCE_REVISION -- vsc-library` in the template checkout.

```sh
git update-index --add --cacheinfo 160000,LIBRARY_COMMIT,vsc-library
git submodule update --init -- vsc-library
```

Check `git submodule status -- vsc-library` and review any staged change with `git diff --cached`.
After setup the study owns its code and dependencies. Review later changes individually.

## Environment and lock

First inspect the proposed paths. This command creates no directories or environment.

```sh
python -B -m src.utils.dev paths
```

| Location | Purpose |
|---|---|
| `~/Project Work/<work name>/` | One folder per project. The main checkout owns this workspace. The name is fixed at initialization. |
| `checkouts/<id>/` inside the project folder | One independent workspace per additional checkout or Git worktree. |
| `.venv/` inside that workspace | Created on demand by `sync`, `run` or `check`. Packages are copied from the cache. |
| `cache/`, `temp/` and `tests/` inside the workspace | Tool caches, temporary files and coverage data. |
| `models/` inside the workspace | Replaceable model downloads. Hugging Face authentication stays under the user's control. |
| `build/paper/` inside the workspace or current managed run | Optional manuscript build files. The launcher reports this path as `PAPER_BUILD_DIR`. |
| `~/Project Work/_Shared/Package Cache/uv` | Shared download and build cache. Each project keeps its own environment and lock. |

Run the first lock or sync from the main checkout to register its absolute path in
`.project-root`. A linked Git worktree, a second clone with the same local `origin` URL,
or a disposable source copy inside the registered project gets a stable ID from its
absolute path. Run `paths` in that checkout to verify the nested location. Each checkout
has its own marker, environment, tool caches, model downloads and scratch. Only the uv
package cache is shared. Never copy a marker or create a second top-level work folder.

Set `UV_CACHE_DIR` to change the package cache. For a custom location outside `Project Work`,
set `PROJECT_WORK_DIR` consistently from first use. A checkout-specific override must match
its computed location. Use separate absolute physical paths outside repositories and
synchronized folders. Stop on a missing parent registration, conflicting owner or link.

Create the initial dependency lock once for a new study. Review the resolved dependencies,
run the checks below and commit `uv.lock` with the initialized project.

```sh
python -B -m src.utils.dev lock --python 3.12
```

## Credentials

The template and its tests need no credentials. If a study requires a key, supply it only to
the process that needs it. In that operation, call `src.utils.credentials.require_secret("SERVICE_TOKEN")`
with the actual variable name. The helper reads the current process environment and raises
`RuntimeError` for an absent, empty or whitespace-only value. It does not load files or sign in.

For model downloads, use the provider's client. Prefer a token already supplied to the
process, then let the client use an existing authorized sign-in. Keep public downloads
usable without a token and store authentication separately from model caches.

Use placeholders only in examples such as `.env.example`. Never put keys in project files,
command arguments, notebooks or logs. Review staged changes before committing. Git ignore
rules do not protect files already tracked.

## Running the checks

```sh
python -B -m src.utils.dev check
```

This uses the locked development dependencies. It runs pytest, Ruff lint and a formatting
check in order, prints the results and returns the first failing exit code. It leaves source
formatting and the lock unchanged. The template tests use temporary fixtures and need no
datasets, model weights, cluster credentials or study notebooks. Git Bash on Windows or
Bash on Linux enables the Slurm script tests.

Use the following commands to install the development environment explicitly, inspect
dependencies or stop pytest at the first failure.

```sh
python -B -m src.utils.dev sync --extra dev
python -B -m src.utils.dev tree
python -B -m src.utils.dev run --extra dev python -m pytest -x
```

The launcher enforces `--locked` for `sync`, `tree`, `run` and `check`. Missing or stale locks
stop these operations. For an intentional dependency change, edit `pyproject.toml` and run
`python -B -m src.utils.dev lock`. To update a specific package within its constraints, use
`python -B -m src.utils.dev lock --upgrade-package NAME`. Review the diff, rerun the checks
and verify affected research outputs before accepting a new lock.

Use `from src.utils import paths` and `with paths.temporary_workspace("other") as scratch:`
for a fresh directory per task. Put disposable files inside `scratch`. Point child processes'
working directory and temporary paths there and wait for them to exit. Verify durable
outputs outside the run before returning. Set `PROJECT_RUN_DIR` to that scratch path for child
launcher calls so they keep their temporary files in the same run. Success removes
that run's disposable files.
If a task fails, nonempty scratch is retained and its path is printed. To retain only
selected diagnostics, prepare and verify them first, then rename their directory to
`scratch.parent / "recovery"` before raising the failure. Unexpected contents, protected
files or changed ownership defer cleanup. Review retained work before removing it.

Each run has a separate pytest temporary root. Leave `--basetemp` unset so pytest cannot
clear another session's files. Successful fixtures are discarded. On failure,
inspect the retained path printed in the terminal. Keep evidence until the failure is understood.
Package and checkout-specific tool caches persist. Use `--` before the executable to pass application flags
that overlap with launcher options.

Use the external Python interpreter and the same Jupyter kernel in your editor. Processes
started independently need their own cache and temporary-directory settings. Run entry points
as modules from the checkout root so `src.*` imports resolve.

After validating a new study, remove `_template/` and describe the research question,
approved inputs, reproduction commands and expected outputs in the README and public guides.

## Paper builds

Keep the manuscript in its sibling folder. Run `python -B -m src.utils.dev paths` from the
checkout and use the absolute `PAPER_BUILD_DIR` it reports for both LaTeX output and auxiliary
files. Check editor and `latexmk` settings for conflicting paths. Windows reserves names such
as `aux`, even with an extension. A file named `main.aux` is safe.

For example, with `latexmk` installed, run the following from the manuscript folder. Replace
both paths with the same reported directory and use your manuscript's entry point.

```sh
latexmk -pdf -outdir="ABSOLUTE_PATH/build/paper" -auxdir="ABSOLUTE_PATH/build/paper" main.tex
```

In a managed run the build directory is inside scratch. Verify the PDF and save any approved
deliverable with the manuscript before the run ends. Keep intermediates out of both source folders.

## Project layout

| Path | Purpose |
|---|---|
| `documentation/` | Public setup, usage and reproducibility instructions |
| `config/` | Study-defined YAML files. Pass a relative name to `load_config(name)` |
| `data/raw/` and `data/processed/` | Authorized local inputs and derived data, excluded from Git |
| `src/` | Reusable loaders, utilities and plotting code |
| `scripts/` | Entry points and job launchers, configured by the project |
| `notebooks/` | Analysis notebooks, executed in place with reviewed results and inline figures |
| `output/` | Generated results, reports, figures and logs |
| `tests/` | Automated tests for the reusable components |

Choose a flat layout or group related files under matching subdirectories. Study design, naming,
numbering and validation steps belong to each project. See the [utility reference](UTILITIES.md)
for the optional configuration, storage and plotting helpers.

## Optional cluster use

The supplied [Slurm script](../scripts/slurm/job.slurm) and [submitter](../src/utils/submit_jobs.py)
target Leuven Tier-2. For studies using VSC, Leuven holds the complete, authoritative project.
Sofia provides temporary compute space and requires a separate launcher and storage layout.

On Leuven each launch creates a private workspace on writable node-local scratch or, if
unavailable, native `VSC_SCRATCH`. The launcher puts `CUDA_CACHE_PATH`, `TRITON_CACHE_DIR`,
`TORCHINDUCTOR_CACHE_DIR` and `TORCH_EXTENSIONS_DIR` in separate directories under
`$WORK/cache/`. Every attempt starts with empty caches. Stage required models and inputs
on persistent storage independently.

The launcher passes the paths through `APPTAINERENV_` into `apptainer exec --cleanenv`.
Both the preflight and the `srun` task check the effective paths, ownership and write access
inside the image before starting Python. The image needs `/bin/sh`, `printenv`, `mktemp`
and `rm`. If a check fails, inspect the reported variable, scratch permissions and bind
mounts. Run a small Slurm test with the actual image and device before scaling up.

On Sofia, fetch code directly from Git at the published commit with its pinned submodules.
Build the environment there. Obtain every required input independently from an approved source
and verify it against the project record. Block the run if any input is unavailable or unverified.
Never transfer files from Leuven to Sofia.

Use Globus only from **Sofia to Leuven**. Return all artifacts, including checkpoints,
predictions, logs and manifests from complete or interrupted runs. Verify relative paths, counts,
sizes and checksums in Leuven. Keep the Sofia originals until recovery from Leuven is verified.
After initializing the submodule, see “Leuven and Sofia” in `vsc-library/guides/STORAGE.md`.

## Optional reports

After adding Python notebooks, run the following command to execute them and rebuild the reports.

```sh
python -B -m src.utils.dev run --extra dev python -m src.utils.run_notebooks
```

Keep each notebook under `notebooks/` and execute it in place. The runner starts a fresh
Python kernel in the notebook's own directory and saves successful results into the same
`.ipynb`. Never create an executed copy under `output/`. An empty project produces no reports.

Use the [shared figure style and saver](UTILITIES.md#notebook-outputs) for readable
110-DPI PNG previews embedded in the notebook and paper-sized PDFs under `output/`.
PDF text and lines stay vector where possible, with raster content exported at 300 DPI.
Print the complete summary in the final code cell.

Review the executed notebooks and both summaries (`output/All_Results.md` and
`output/CAPTIONS.md`) before committing them. Check that the figures display inline on
GitHub and that labels are legible. Keep standalone figure files, raw results and intermediate
files out of Git. Check cell outputs for restricted inputs, secrets, private paths and notes.
