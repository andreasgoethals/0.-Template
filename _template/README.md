# Repository template

This repository is the project starting point, with placeholders. All portable rules and
utilities are explained in [docs/TEMPLATE.md](../docs/TEMPLATE.md).

## New project

1. GitHub **Use this template** → new public/private repository; clone it. Use a template,
   not a fork of this public repository, when independent history/private visibility is needed.
2. Fill placeholders:

```powershell
python _template/init_project.py ProjectName --description "One sentence about the project."
```

3. Follow [local setup](../docs/TEMPLATE.md#local-development). Verify names, initialize the VSC
   submodule, create the initial lock, sync externally with the dev extra and review the diff.
   Keep the template-only folder through validation. Remove it only when its work is complete.
4. Configure project style and runtime/resource settings. Run tests, Ruff,
   `python -m scripts.experiment0` and `python -m src.utils.run_notebooks` in the locked environment.
   Review the results, both summaries and captions. This is a local synthetic demonstration.
5. Follow [docs/VSC.md](../docs/VSC.md) for user-run authentication, single-branch deployment,
   DATA checkout, PROJECT SIF requirements, Slurm validation, monitoring and cleanup.

`init_project.py` substitutes project/package/author/date/URL placeholders, validating TOML and
notebook JSON before writing. `--dry-run` previews. It skips libraries/assets/linked directories,
installs nothing, makes no Git changes and deletes nothing. The uninitialized package name is
intentionally not installable. After template edits, test an initialized throwaway copy.

## Existing project

Read [the migration procedure](../docs/TEMPLATE.md#migrating-an-existing-repository) alongside
the project's instructions and individual brief. Never run the initializer there. Preserve accepted
science and efficient systems. Inventory, protect and verify local and VSC copies independently.

Keep the template generic and concise. Submodule maintenance belongs in the canonical libraries;
propagating TEMPLATE.md alone does not migrate downstream code or storage.
For updates, use [Receiving template updates](../docs/TEMPLATE.md#receiving-template-updates):
publish the canonical change, copy this one document to selected consumers, compare hashes and
commit/push with authorization. This is separate from library-pin updates and never changes campaigns.
