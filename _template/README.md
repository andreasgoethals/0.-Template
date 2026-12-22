# Start a new project

1. Choose **Use this template** on GitHub, select the repository visibility and clone the new repository.
2. Follow [local development](../docs/TEMPLATE.md#local-development) from the root of that fresh copy.
   Preview the names with `--dry-run` before writing. The initializer checks TOML and notebook JSON,
   skips assets, linked directories and libraries, and leaves installation and Git operations to you.
3. Check the library pin and external work path. Create the initial lock, run the checks and review
   [experiment 0](../docs/TEMPLATE.md#experiment-0), including both summaries and the figure PDFs.
4. Replace the README above its template credit with the study question, input requirements,
   reproduction commands and expected outputs. Review authorship, licence, plotting style and
   [VSC settings](../docs/VSC.md#project-settings). Keep private details out of Git.
5. After verification, remove the template-only folder from the new project. Review the diff,
   including `uv.lock`, before the first commit.

The canonical template keeps its placeholders. Test changes to it in a fresh disposable copy.
