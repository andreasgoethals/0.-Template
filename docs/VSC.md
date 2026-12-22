# {{PROJECT_NAME}} on VSC

This runbook turns [TEMPLATE.md](TEMPLATE.md#development-and-vsc-validation-loop) into project
commands. Fill the settings below; keep personal logins/allocations in private local configuration.
Shared infrastructure guidance is in the read-only [VSC Library](../vsc-library/README.md).
Check its [review flags](../vsc-library/UPSTREAM_CHANGES.md) and
[live service status](https://status.vscentrum.be/tier2_leuven.html) when diagnosing problems.

## 1. Record project settings

| Setting | Project value |
|---|---|
| Single branch | `main`, or the project's established branch; use the same locally/GitHub/VSC |
| SSH route and verified host key | TODO; actual username stays in private local configuration |
| DATA checkout and frozen revision/pins | TODO; include consumers that prevent updating it |
| Authoritative durable PROJECT root | TODO; choose allocated Lustre or GPFS, not inferred from cluster |
| Execution working root per cluster/job | TODO; native GPFS for Mindwell, Lustre for wICE; direct or staged |
| Container definition/lock, SIF hash, architecture/modules/driver | TODO; tested PROJECT image |
| Cluster, partition, account, QoS | TODO; verify live settings and approved resources |
| Per-task CPUs, memory, GPUs, walltime | TODO; measure requirements and startup/publication margin |
| Validation commands and pass criteria | TODO; experiment0, optionally 0a/0b/... |
| Shards, genuine dependencies and merge checks | TODO; exact coverage and separate writers |
| Submission ceiling/scope and MaxArraySize | TODO; user/account/QoS and broader applicable limits |
| Publication, resume, backup and cleanup checks | TODO; evidence paths and owned workspaces |
| Byte/file quotas and backup/restore destinations | TODO; verify independently for each storage tier |

## 2. Establish SSH access

### VSC access: Windows and agents

**The user renews access**, normally at the start of work, in Windows PowerShell:

```powershell
step ssh login --context VSC
```

Complete the browser sign-in and KU Leuven Authenticator approval. The tested lifetime is about
16 hours; inspect the certificate's actual validity below. Agents must not schedule authentication reminders,
open login flows, enable automatic renewal hooks or bypass MFA. If renewal is needed during a
task, tell the user to run this command and wait for confirmation before retrying.

**One-time setup**, performed by the user or with explicit installation permission, following
[VSC Windows agent](https://docs.vscentrum.be/accounts/ssh_agent_windows.html) and
[Smallstep](https://docs.vscentrum.be/accounts/mfa_login_smallstep.html) instructions:

1. Use the native Windows OpenSSH **client**, not Git's bundled SSH or Pageant. If absent, install
   the client using [Microsoft's instructions](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_install_firstuse).
   The elevated PowerShell command is `Add-WindowsCapability -Online -Name OpenSSH.Client~~~~0.0.1.0`.
   In an elevated PowerShell, enable the agent service once:

   ```powershell
   Set-Service -Name ssh-agent -StartupType Automatic
   Start-Service ssh-agent
   Get-Service ssh-agent
   ```

2. Install Smallstep, then bootstrap under the Windows account that will run the agents:

   ```powershell
   winget install Smallstep.step-ca
   step ca bootstrap --context VSC --team VSC --team-url=https://hpc.vub.be/_static/VSC-CA.json
   ```

3. Run the manual login command above. Native clients under the **same Windows account** can use
   that agent's valid certificate when permitted to reach its service. Other machines, cloud agents,
   WSL and separate SSH agents do not automatically inherit it. Never export private keys to bridge this.
   Verify the server host key against a trusted VSC source before accepting it on first connection;
   retain `known_hosts` verification. Do not install the optional Smallstep auto-login `ProxyCommand`.

Check certificates locally; compare the relevant VSC certificate's **Valid** interval with the
current time (including timezone). This does not renew access; keep identities/certificate output private:

```powershell
$openSsh = Join-Path $env:WINDIR 'System32\OpenSSH'
Get-Date -Format o
& "$openSsh\ssh-add.exe" -l
& "$openSsh\ssh-add.exe" -L | Select-String '\S+-cert-v01@openssh.com' | ForEach-Object {
    $_.Line | & "$openSsh\ssh-keygen.exe" -L -f -
}
```

**Direct inspection:** after a bounded read-only check, agents read relevant VSC files/logs/results,
quotas and Slurm state themselves instead of routinely requesting pasted terminal output. Keep reads
scoped and output bounded. Computational debugging belongs in Slurm within existing authorization
and resource limits; access grants no unrelated experiments, cancellations, downloads or deletions.

**Observed gateway behavior:** during setup, `ssh host command` returned no output with exit 0.
An LF-delimited script on stdin to native `ssh.exe -T`, **without a trailing remote command**, worked.
Treat this as an observed route-specific issue, not universal SSH behavior. A PowerShell example
using Python's standard library preserves LF bytes and bounds the whole check to 30 seconds:

```powershell
@'
import os, subprocess, sys
from pathlib import Path
ssh = Path(os.environ["WINDIR"]) / "System32/OpenSSH/ssh.exe"
target = "VSC_USER@login.hpc.kuleuven.be"  # Replace locally; never commit personal access details.
args = [str(ssh), "-F", "none", "-T", "-o", "BatchMode=yes",
        "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=10",
        "-o", "ConnectionAttempts=1", "-o", "ServerAliveInterval=5",
        "-o", "ServerAliveCountMax=2", target]
# A deliberate failure checks stdout, stderr and remote exit propagation without changing files.
script = b"printf 'VSC_ACCESS_OK\\n'\nprintf 'VSC_ERROR_CHECK\\n' >&2\nexit 7\n"
p = subprocess.run(args, input=script, capture_output=True, timeout=30)
sys.stdout.buffer.write(p.stdout)
sys.stderr.buffer.write(p.stderr)
if p.returncode != 7 or b"VSC_ACCESS_OK" not in p.stdout or b"VSC_ERROR_CHECK" not in p.stderr:
    raise SystemExit(f"Unverified SSH command channel (status {p.returncode}); diagnose before work.")
'@ | python -
```

`-F none` avoids config hooks that could launch MFA; use an explicit hostname/user and a reviewed
noninteractive route if a proxy is required. Host-key checks remain enabled. The probe intentionally
expects **remote exit 7**; ordinary read-only scripts should use `set -eu`, explicit completion/status
markers and checked exit status. Keep stdout/stderr separate; never equate empty output/exit 0 with success.
Expired/missing certificates or `Permission denied` require authentication diagnosis (renew only when
needed); DNS/timeouts/refused connections indicate network/service issues, not proof of expiry.
Host-key failures require trusted verification. Missing markers or a remote command error require channel/
command diagnosis. Do not retry uncertain mutations. Check live VSC status/firewall guidance when relevant.

If the gateway drops stderr even with stdin transport, first verify an explicit
`exec 2>&1` at the start of the remote script with both markers and exit 7. Check
both markers in the combined stream and the exact exit code. Keep scheduler stderr
in job logs. If either marker is missing, stop and diagnose the route.

## 3. Edit and test locally, then push

Keep **one branch**, normally `main`; do not create feature/test branches for this workflow.
Edit locally and use the [external environment](TEMPLATE.md#local-development). Run the relevant checks before publication, including these in the configured environment.

```powershell
python -m pytest -q
python -m ruff check .
python -m scripts.experiment0
```

Also run `python -m src.utils.run_notebooks` after notebook/visualization changes. Review the diff,
commit the tested files and `git push` when authorized. Record the published commit and library pins.
Fix cluster failures locally and repeat this loop rather than patching the remote implementation.

## 4. Pull safely on DATA

Before pulling, confirm the DATA checkout's branch, clean state and lack of active/queued/resumable
consumers of its revision. Wait or use a separate frozen DATA checkout at a recorded commit when
necessary; keep the same single-branch development history. Never update code/runtime still in use.
Send these **remote Bash** commands through the verified SSH stdin channel, replacing placeholders:

```bash
set -eu
cd "$VSC_DATA/{{REPO_NAME}}"
BRANCH=main
EXPECTED_COMMIT=COMMIT_SHA
test "$(git branch --show-current)" = "$BRANCH"
test -z "$(git status --porcelain)"
git pull --ff-only
test "$(git rev-parse HEAD)" = "$EXPECTED_COMMIT"
git submodule status
PROJECT_ROOT=/allocated/selected/durable/root
RUNTIME="$PROJECT_ROOT/{{REPO_NAME}}/runtimes/runtime-v1.sif"
REVISION=$(git rev-parse HEAD)
```

Use the established branch in `BRANCH` if different. Stop on mismatches; do not force-reset, merge
divergent histories or refresh consumer libraries incidentally. Git operations occur on DATA.
The launcher resolves site DATA and selected scratch mount aliases before passing paths to the container.
Use real project directories below those mounts. The launcher takes explicit paths because Leuven does not inherit arbitrary submission-shell exports.

## 5. Check storage and runtime

- **DATA:** actual Git checkout, dependency specifications and compact logs/manifests/reports.
- **PROJECT:** datasets, weights, checkpoints, retained results, reusable caches and versioned
  **SIF containers containing all project dependencies**. No unpacked venv/Conda trees or persistent
  container sandboxes: file counts are strict. Recreate from recorded definitions/locks for the
  destination; validate architecture, modules/drivers, dependencies and actual CPU/GPU behavior
  before retiring originals. Check bytes and file counts; keep independent backups.
- **SCRATCH, GPFS and Lustre:** temporary isolated job work only. Keep required copies durable;
  aim for no obsolete project workspaces between workloads. Build caches are disposable.

These are project policies, not universal VSC defaults. Use native GPFS for intensive Mindwell I/O,
Lustre for wICE. Read suitable native PROJECT assets directly; copy only necessary cross-mounted
working sets. Verify transfers and isolate/lock writable databases. Never silently fall back to DATA.
Set `VSC_PROJECT_ROOT` or `{{PROJECT_UPPER}}_PROJECT_ROOT` to a shared root; the resolver appends the
repository storage name once. Legacy `*_STAGING_ROOT` aliases remain supported. Record backups separately from
storage lifetime; do not assume PROJECT protection. `myquota` and allocation-specific tools check quotas.

Both Lustre PROJECT and GPFS PROJECT remain persistent options. Store this project's authority and
allocation in private/ignored deployment settings; `.env.local` is not sourced automatically.
Public examples are `/lustre1/project/ALLOCATION` and `/gpfs1/project/ALLOCATION`. Do not keep permanent
duplicate project trees by default; independent backup/outflow remains required.

For staged execution, explicitly set `{{PROJECT_UPPER}}_EXECUTION_ROOT` or `VSC_EXECUTION_ROOT` to
the **full job/project working directory**, then use `execution_dir(...)` for staged files. Unlike
the shared durable root, no project suffix is added. Durable helpers keep their original meaning.
Verify only necessary staged inputs/runtime, isolate writers, publish retained outputs periodically
and finally, then retire obsolete owned working copies after verification and consumer checks.
wICE P100/V100 cannot access GPFS: stage before compute and publish via a node that can see both
filesystems. The stock launcher needs durable-root visibility; adapt its binds, staged runtime,
explicit container environment and transfer dependencies for inaccessible roots. It performs no staging.

## 6. Validate on VSC and submit independent work

Fill `scripts/slurm/job.slurm` resource/Apptainer-module TODOs first. It requires the DATA checkout,
PROJECT root, PROJECT SIF and expected commit, followed by Python arguments. It rejects unpacked
runtimes, checks code state, creates isolated scratch caches and leaves workspaces for verified cleanup.
Its CPU request uses partition-default memory: check `DefMemPerCPU`, limits and actual allocation.
Do not combine explicit memory with `--cpus-per-task`; see the Leuven warning below.
An explicit-memory variant must remove that CPU directive and validate the resulting thread budget.

```bash
mkdir -p output/experiment0/logs
sbatch --clusters=wice --array=0-1 scripts/slurm/job.slurm "$PWD" "$PROJECT_ROOT" "$RUNTIME" "$REVISION" -m scripts.experiment0
```

Replace the module/config and log paths together. `#SBATCH` cannot expand shell variables. The
application must map `SLURM_ARRAY_TASK_ID` to distinct work; an array flag alone repeats a command.
Start bounded, then test extensively against the recorded criteria: container/architecture, native
I/O, numerical correctness, integration, resources, CPU/GPU operations and recovery/publication as
relevant. Local tests or Slurm exit 0 alone do not establish acceptance. Reuse valid successful evidence.

Submit independent work together with no default `%N` throttle or application running-job pool.
Preserve real preparation/validation/producer-consumer dependencies and measured per-task resources.
For work exceeding site submission capacity, prepare ready `sbatch` argument lists in JSON and preview:

```bash
python -m src.utils.submit_jobs config/experiment0/submissions.json --cluster wice --account ACCOUNT --qos QOS --site-submit-limit VERIFIED_LIMIT
```

Add `--submit` when authorized. See the scheduling details below for plan format, stable IDs and splitting.
Keep this submitter alive: its 60-second capacity polling is separate from the optional 30-minute
progress monitor below. Receipts/locks under `output/manifests/submissions/` survive cleanup. Resume
the same plan to skip accepted work; reconcile uncertain acceptance with Slurm before any retry.

### Speed-first execution: Open OnDemand and Slurm

Optimize **elapsed time to verified results**, not token usage or minimum credits, within the
authorized budget. Open OnDemand is an interface to scheduled resources; an editor allocation
does not add queue priority. Submit campaigns as batch jobs, keep heavy work off login nodes,
and stop unused interactive allocations.

- **Submit independent ready jobs together, with no artificial concurrency limit by default.**
  Use `--array=0-9`, not a percentage throttle. No application pool, `--wait`, dependency or
  small batch chosen solely to serialize independent work. Optional `%N`/other throttles are
  for explicit user requests or a proposed, evidence-backed storage/service/correctness limit.
- Preserve genuine preparation/validation gates, training-before-evaluation and producer/consumer
  dependencies. Use same-cluster `afterok` where suitable; verify cross-cluster hand-offs explicitly.
- Especially split separable CPU tests/evaluations: ten balanced roughly two-hour jobs can replace
  one twenty-hour job. Preserve scientific splits/seeds and exact shard coverage; validate merges.
  Batch tiny items to amortize startup. Two hours is an example, not a walltime rule.
- **Slurm/site limits** govern available resources, priority, account/QoS running resources,
  submitted pending+running jobs and array size. Inspect live limits; do not hard-code a universal
  cap. When submission capacity is full, automatically refill as slots become available.
  Split plans into site-admissible arrays with stable work IDs; do not split by an arbitrary
  desired number of running jobs. `%N` does not reduce the submitted-job count.
- Request measured CPUs, RAM, GPUs and realistic walltime **per task**. Short suitable jobs can
  backfill; oversized allocations can queue longer. Worker processes × numerical threads must
  fit the allocation; more Slurm tasks/GPUs do not parallelize code that cannot use them.
  Leuven currently warns against combining explicit memory with `--cpus-per-task` (`srun` can fail).
  The launcher requests CPUs and partition-default memory: verify `DefMemPerCPU`/limits and actual
  allocation. An explicit-memory variant must remove the CPU directive and validate its thread budget.
- Give shards distinct outputs and temporary paths; use one validated merge writer. Measure
  queue/setup/run/merge time and I/O. For a demonstrated bottleneck, explain evidence and propose
  a targeted limit. Preserve successful work; never duplicate a pending or ambiguously submitted job.

The template's `submit_jobs.py` has no running-job cap. Its **explicit site submission ceiling**
is a queue-admission setting, verified for the supplied user/account/QoS/cluster scope, not a
project speed preference. It polls every 60 seconds while full/unavailable, records accepted IDs,
and resumes without resubmitting them. RPCs are serialized only to record acceptance safely;
jobs are not awaited. The plan contains ready `sbatch` argument lists, with no shell evaluation.
Preview is default; `--submit` requires authorization. Unthrottled arrays split to available
submission slots, preserving their original task IDs; IDs must fit the site's MaxArraySize.
Declare arrays in the plan, not hidden script/environment defaults. Select work from a stable
task-ID manifest, never a chunk's `SLURM_ARRAY_TASK_COUNT`/`MIN`/`MAX`, which change when split.
Explicitly throttled arrays wait for whole-array admission; oversized ones require a reviewed
split so their requested running limit is not silently multiplied.
Broader association/partition limits may still reject admission: definite capacity refusals retry;
generic QoS/resource errors or uncertain acceptance stop for reconciliation, never blind retries.
Keep the submitter alive while filling the queue; restart with the same plan/receipt after interruption.

`run_notebooks.py` uses available CPUs (and Slurm's per-task budget), with one numerical thread
per notebook by default; `--threads` and optional lower `--workers` share that budget. This is
**allocation safety**, not a cap on independent Slurm jobs. Its 1,800-second per-notebook timeout
is adjustable with `--timeout`. There is no four-worker default.

Template references reviewed 22-12-2026 at VSC Library pin
`7d55b8038a52be6edc0ad3bf46a29f06c79fb4d8`: `guides/HPC_AND_ACCESS.md`, `STORAGE.md`,
`SOFTWARE.md`, `SLURM.md`; snapshot `source/accounts/{mfa_login_smallstep,ssh_agent_windows}.rst` and
`source/leuven/{slurm_specifics,tier2_hardware/parallel_filesystems}.rst`.
Live sources: [storage](https://docs.vscentrum.be/leuven/tier2_hardware/parallel_filesystems.html),
[Leuven Slurm](https://docs.vscentrum.be/leuven/slurm_specifics.html),
[arrays](https://slurm.schedmd.com/job_array.html),
[containers](https://docs.vscentrum.be/compute/software/installing_software/containers.html).
Library auto-login, DATA-environment and throttled-array examples are **not our project policy**;
adapt them in the project, never edit the reference submodule.

## 7. Inspect progress, including long waits

Use the project's actual cluster/job IDs; keep log reads bounded and inspect required artifacts:

```bash
squeue --clusters=all --me
sacct --clusters=all -j JOB_ID --format=JobID,State,Elapsed,AllocCPUS,TotalCPU,MaxRSS,ExitCode
tail -n 80 output/experiment0/logs/JOB.log
sacctmgr show qos normal,long,debug,interactive format=Name,MaxSubmitJobsPerUser,MaxTRESPerUser
scontrol --clusters=wice show config | grep MaxArraySize
sam-balance
myquota
```

Read logs/stderr, resource use, warnings, coverage and output integrity for every test. Record
revision/image/config, job IDs, outcomes and evidence in manifests and `AGENTS_MEMORY.md`.

### Long waits and progress monitoring

For a long GPU queue or running campaign, an agent may set up a **temporary check every 30 minutes**
within the authorized task rather than hold the session open. Record its ID, owner, exact job IDs,
cluster, evidence paths, last state and completion criteria in the task/run record. Reuse an existing
monitor instead of duplicating it. Run it where the approved SSH access is available: cloud tasks do
not inherit the local Windows certificate, and a local scheduler requires its host to stay available.

Each check uses bounded read-only SSH to inspect `squeue`/`sacct`, relevant log tails, progress and
expected artifacts. Do not treat an absent queue entry as success: confirm terminal accounting status
and required outputs. Report meaningful changes/failures or completed results; stay quiet when unchanged.
On expired/missing authentication, tell the user to run `step ssh login --context VSC`, wait for them,
and pause the monitor if necessary; never automate MFA or send repeated renewal requests.

Once all tracked jobs have terminal outcomes and their evidence has been assessed, report the outcome,
record unresolved failures/cleanup, then **delete the temporary monitoring task automatically**.
Stop/remove it also when monitoring is cancelled or abandoned; record why. Monitoring cannot authorize
new submissions, retries, cancellations or deletion of remote work. This job-progress scheduling is
allowed; the separate ban on scheduled authentication reminders still applies.

## 8. Publish, clean up and report

Publish required results/checkpoints to PROJECT periodically and at completion; verify content and
write completion pointers last. Test checkpoint/signal/requeue behavior before enabling it; the
launcher provides no automatic checkpoint or requeue protocol. Scratch loss must not erase required work.

Track every temporary checkout/script/transfer/test artifact/workspace created on all tiers.
After verified publication and confirmation that no active/queued/resumable job needs it, delete
only the exact obsolete owned path. Review both GPFS and Lustre project scratch; preserve recovery
state. Never wipe shared roots or rely on purge/touching. Node-local scratch can vanish at job end.
Record cleanup done/deferred and why; preserve required DATA evidence, PROJECT assets/images and backups.

```bash
python -m src.utils.clean_run                     # preview disposable output
python -m src.utils.clean_run --clean --approve HASH  # one fully reviewed set
python -m src.utils.clean_run --processed        # also preview processed inputs
```

Stop writers and retain useful logs first. These commands do not retire scratch workspaces or delete
raw inputs, checkpoints, runtimes, reusable caches or libraries. Report local checks and actual VSC
acceptance separately, including remaining failures, deferred cleanup and monitor removal.

## 9. Change durable storage only through an accepted migration

Plan separately with authorization: inventory jobs/resume consumers, databases, locks, links, quotas
and permissions; agree a safe cutover. Snapshot databases consistently rather than copying live files.
Verify checksums and required links; review destination group/ACL access before exposing private data.
Update private roots, runtime pointers, binds and validation rules while preserving historical receipts.
Run bounded target-node execution, resume and periodic/final publication checks. Preserve rollback
copies until acceptance, independent recovery copies and absence of old-path consumers are verified;
then retire only scoped obsolete copies. Record justified project-specific exceptions. A new allocation
or a template-document update does not authorize migration or change an active campaign.

## Result collection

For the unmodified synthetic configuration use **two** array tasks, indices 0 and 1.
The application reads the absolute task index even if submission is split. Each batch
includes all three variants. The full draw stream is cheap to regenerate here. Group tiny
items in real workloads, stage large inputs and models once per node when appropriate,
and benchmark throughput, peak memory, thread counts and publication time before scaling.

1. Initialize the project locally, review the lock and build a versioned target-compatible
   PROJECT SIF. Install locked dependencies inside the image. Keep package caches and build
   intermediates on native scratch. Verify the SIF digest, Python, NumPy and imports inside
   the actual container. Never copy a Windows environment. Record the Git revision, locks,
   runtime hash, pin, config and array mapping in a protected receipt.
2. Check that the selected PROJECT tree is writable, disjoint from DATA and visible on target
   nodes. Use one producer per planned batch. A writer claims a batch exclusively and flushes,
   reopens and validates before rename. Check these semantics on the chosen filesystem.
   Local and remote processes must never concurrently write into a synced replica.
   Preserve job logs while reconciling, compact accepted logs into a reviewed archive if useful.
3. After successful terminal accounting and a quiescent tree run a separate non-array job
   with the same launcher and `-m scripts.experiment0 --verify`. Preserve the emitted JSON
   line separately as the trusted SHA-256 inventory, excluding wrapper output. Compare the
   job IDs, expected complete ranges, runtime versions and scientific values with known
   fixtures. Verify interrupted runs, missing-batch resume and conflicts before scaling.
4. Transfer only validated complete version directories to a separate authorized staging
   area. Independently retrieve and authenticate the inventory. In the corresponding locked
   local environment run `python -m scripts.experiment0 --collect STAGED_VERSION INVENTORY_JSON`.
   It validates the source and local conflicts before publication and rechecks the local tree.
   Rerun verification and analysis. Preserve both sides on any mismatch. No deletion or
   automatic cross-site reconciliation is performed.
5. For existing studies follow [both-site migration](TEMPLATE.md#migrating-an-existing-repository)
   independently on each authoritative copy. Retain intermediate evidence until acceptance,
   restore checks, consumer reconciliation and explicit cleanup authorization.

### Evidence boundaries

A standalone shell probe can test Slurm and native file operations without installing any
project dependencies. It cannot certify a SIF, CUDA, runtime imports, PROJECT publication,
scientific equivalence or full application recovery. Record which gates actually ran.
