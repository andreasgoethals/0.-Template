# Agent memory

Read before working. Keep useful run evidence, failed attempts and other lessons compact and
organized, newest first (`DD-MM-YYYY`). Preserve useful evidence; changes belong in CHANGELOG.md.

## Runs

| Date | Config / revision / job IDs | Outcome | Key result / evidence / next step |
|---|---|---|---|
| 22-12-2026 | Windows receipt write | Reproduced access denial with a file open for reading | Releasing the reader allowed the next replacement. A lasting denial preserved the prior file. Verified 500 further writes. |
| 22-12-2026 | Template review, Python 3.12.10 | Tested template and initialized copy | Batch bytes and report content reproduced. Missing inputs preserved both PDFs. Collection verified twice. |
| 22-12-2026 | Leuven, read-only scheduler checks | Checked both clusters and expanded queue counts | Partition names can misidentify the limit. Check partition QoS separately from job QoS. Submission tests used a mock scheduler. |
| 22-12-2026 | Template synthetic-v1, Python 3.12.10 | Local results reproduced | Two compressed batches, 6,000 scores and both summaries. See tests/test_results.py and tests/test_example_notebook.py. |
| 22-12-2026 | Template infrastructure probe on wICE | Standalone Slurm shell job completed, 1 CPU, 21 seconds | Node-local scratch, exclusive claim, rename and checksum verified. Temporary files retired. Application SIF and PROJECT acceptance remain project-specific. |

Distinguish local checks, job submission, terminal status and verified results. Record unresolved failures.

## Lessons and dead ends

For costly failed attempts, record **Tried**, **Result**, **Why**, **Instead**.
Include reusable successes/operating decisions when they prevent repeated work.

Template history is separate from project acceptance. Initialize before locking.
A missing stderr marker on the Leuven route required explicit remote stream merging
and a repeated exit-code probe. Resolve site mount aliases on the host. See VSC.md.
