# {{PROJECT_NAME}}

{{DESCRIPTION}}

| Project setting | Name |
|---|---|
| Repository and VSC asset directory | `{{REPO_NAME}}` |
| Python distribution | `{{PACKAGE_NAME}}` (import from `src`) |
| External work directory | `{{WORK_NAME}}` |
| Sibling manuscript directory | `{{PAPER_NAME}}` |

## Getting started

In a fresh template copy, follow [initialization and local setup](docs/TEMPLATE.md#local-development).
In an initialized checkout, use the committed lockfile and start at [running the checks](docs/TEMPLATE.md#lock-and-run).

Experiment 0 generates artificial scores, checks the saved batches and builds an analysis notebook's
figures, captions and results summary. It needs no research data or model weights. See the
[worked example](docs/TEMPLATE.md#experiment-0) for expected outputs and the
[VSC guide](docs/VSC.md) for cluster validation, queue limits and Tier-1 access.

## Based on the repository template

Based on [andreasgoethals/0.-Template](https://github.com/andreasgoethals/0.-Template).
[Project conventions](docs/TEMPLATE.md) describe the directory structure and shared utilities.
