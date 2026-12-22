# Agent memory

Read before working. Keep useful run evidence, failed attempts and other lessons compact and
organized, newest first (`DD-MM-YYYY`). Preserve useful evidence; changes belong in CHANGELOG.md.

## Runs

| Date | Config / revision / job IDs | Outcome | Key result / evidence / next step |
|---|---|---|---|
| 22-12-2026 | Template synthetic-v1, Python 3.12.10 | Local native, migrated and rebuilt outputs matched | 61 files / 61,010 bytes to 2 / 46,038. Both summaries reproduced. See tests/test_results.py and tests/test_example_notebook.py. |
| 22-12-2026 | Template infrastructure probe on wICE | Standalone Slurm shell job completed, 1 CPU, 21 seconds | Node-local scratch, exclusive claim, rename and checksum verified. Temporary files retired. Application SIF and PROJECT acceptance remain project-specific. |

Submission is not completion; distinguish local checks, actual VSC runs and unresolved failures.

## Lessons and dead ends

For costly failed attempts, record **Tried**, **Result**, **Why**, **Instead**.
Include reusable successes/operating decisions when they prevent repeated work.

Template history is separate from project acceptance. Initialize before locking.
A missing stderr marker on the Leuven route required explicit remote stream merging
and a repeated exit-code probe. Resolve site mount aliases on the host. See VSC.md.
