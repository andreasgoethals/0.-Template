# Agent instructions for {{PROJECT_NAME}}

## Start here

Read `_template/README.md` if present, then [README](README.md), [project conventions](docs/TEMPLATE.md)
and [run history](docs/AGENTS_MEMORY.md). For cluster work read [VSC.md](docs/VSC.md).
Check the working tree, active users of the files and project decisions before changing anything.
Preserve unrelated work. Obtain authorization for installs, cluster submissions, pushes and deletion
unless the task already covers them. Access alone grants no permission to change running work.

## Work locally

- Initialize only a fresh project copy. Keep the canonical template generic and test it in a
  disposable initialized copy. Explain project-specific choices in the project's own documentation.
- Use the locked development dependencies through `project-uv` for a matching checkout or
  `python -B -m src.utils.dev`. Use an absolute `PROJECT_WORK_DIR` for a custom location.
  Keep environments, caches, builds and temporary files outside sync. No links back into the repo.
  Use `paths.new_workspace("codex")`, `"claude"` or `"other"` for concurrent work.
- Read [pinned libraries](docs/TEMPLATE.md#shared-library-submodules) in place. Never edit, refresh,
  lint, format or test their contents. Only TFM/DM allow an ignored `PROJECT_SPECIFIC.md`.
- Keep secrets out of files, commands and logs. Inject them at point of use via `require_secret`.
  Never commit private rows, datasets, environments or weights. Leave Better BibTeX outputs alone.
- Organize configs, notebooks and output by experiment. Keep reusable logic in `src/`, launchers
  in `scripts/` and paths in `src/utils/paths.py`. Explain non-obvious decisions in comments.
- Keep notebooks free of function and class definitions. Display plots inline, use the shared
  style and `FigureSaver` for paper-sized PDFs and captions, then print the complete final report.
- Use PowerShell 5.1-compatible local commands and LF Bash scripts on Slurm.

## Run on VSC

- Test locally. When authorized, publish the reviewed commit on the single project branch.
  Pull on DATA only after checking consumers. Protect revisions and pins needed by queued,
  running and recoverable jobs. Verify the commit, test on the target through Slurm and fix locally.
- The user renews access with `step ssh login --context VSC` and MFA. Never open or automate login
  or schedule authentication reminders. Verify host identity and the [command channel](docs/VSC.md#access).
  Inspect relevant evidence directly. Ask for manual renewal only if needed.
- On Leuven, use versioned PROJECT SIFs for dependencies, a declared durable root and native I/O
  for each site. Keep scratch disposable. Sofia requires [separate preparation](docs/VSC.md#tier-1-sofia).
- Optimize time to verified results within the approved budget. Measure per-task resources,
  submit independent work together and refill verified capacity. Preserve genuine dependencies.
  Avoid arbitrary throttles. Reconcile uncertain submissions before retrying.
- Monitor logs, accounting and outputs. Remove any temporary progress monitor after reporting
  terminal outcomes. Protect unique evidence and verify publication before cleaning owned work.

## Before delivery

Run [the local checks](docs/TEMPLATE.md#lock-and-run), including relevant notebook and Slurm
checks. There is no automatic test hook. Review staged changes, notebooks and summaries for
private material. Record short dated changes in [CHANGELOG.md](docs/CHANGELOG.md) and useful
run evidence, failures and limitations in [AGENTS_MEMORY.md](docs/AGENTS_MEMORY.md).
Distinguish local tests, submission, completion and scientific validation. Report deferred cleanup.
