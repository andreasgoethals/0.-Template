# Getting started

Use Python 3.11 or 3.12, Git and uv. Run commands from the repository root.
For a project with an existing `uv.lock`, go straight to [Running the checks](#running-the-checks).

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

Review the repository URL, author, licence and package name. Run `python -B _template/init_project.py --help`
for optional names and paths. The initializer leaves Git, package installation and file removal to you.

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

Inspect the external work path and create the initial dependency lock. Use a separate directory
for each checkout. The default is `~/Project Work/<checkout name>`. To customize it, set
`PROJECT_WORK_DIR` to an absolute directory outside the checkout and synchronized folders.

```sh
python -B -m src.utils.dev paths
python -B -m src.utils.dev lock --python 3.12
```

Keep the reviewed `uv.lock` with the project. After checking the new copy, remove `_template/`
when setup is complete. Adapt the README and public documentation to explain the study question,
where authorized inputs come from, how to reproduce the analysis and which outputs to expect.

## Running the checks

From the repository root, run the following command after creating or restoring `uv.lock`.

```sh
python -B -m src.utils.dev check
```

The launcher uses the locked development dependencies. It runs pytest, Ruff lint and
Ruff's formatting check in order. You see the output in your terminal. It stops at the
first failure and returns that exit code. It leaves source formatting and the lock unchanged.
To investigate a particular failure, run a single check, for example
`python -B -m src.utils.dev run --locked --extra dev python -m pytest -x`.

The launcher keeps the environment and tool caches outside the checkout. Select its Python
interpreter and the same Jupyter kernel in your editor. The project imports `src.*` from the
checkout. Run entry points with `python -m` from the root. Tests use temporary fixtures and
require no datasets, model weights, cluster credentials or existing notebooks.

## Project layout

| Path | Purpose |
|---|---|
| `documentation/` | Public setup, usage and reproducibility instructions |
| `config/` | Study-defined YAML files. Pass a relative name to `load_config(name)` |
| `data/raw/` and `data/processed/` | Authorized local inputs and derived data, excluded from Git |
| `src/` | Reusable loaders, utilities and plotting code |
| `scripts/` | Entry points and job launchers, configured by the project |
| `notebooks/` | Optional analysis notebooks |
| `output/` | Generated results, reports, figures and logs |
| `tests/` | Automated tests for the reusable components |

Choose a flat layout or group related files under matching subdirectories. Study design, naming,
numbering and validation steps belong to each project. See the [utility reference](UTILITIES.md)
for the optional configuration, storage and plotting helpers.

## Optional reports

After adding Python notebooks, run the following command to execute them and rebuild the reports.

```sh
python -B -m src.utils.dev run --locked --extra dev python -m src.utils.run_notebooks
```

The runner uses a separate Python process per notebook. Each notebook can use `FigureSaver`
to write PDFs with captions. The last code cell prints the summary. With no notebooks the
command exits without creating reports. Review `output/All_Results.md` and `output/CAPTIONS.md`
before committing either file. Keep restricted inputs, secret values and private notes out of
public files and notebook outputs.
