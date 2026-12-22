# {{PROJECT_NAME}} on VSC

Choose the site before planning the run. The supplied [Slurm launcher](../scripts/slurm/job.slurm)
and [submitter](../src/utils/submit_jobs.py) target **Leuven Tier-2**. **Tier-1 Sofia** has
a separate award, scheduler, filesystem and job environment.

| Task | Start here | Pinned VSC Library |
|---|---|---|
| Sign in or diagnose a connection | [Access](#access) | [SSH](../vsc-library/guides/HPC_AND_ACCESS.md) · [OnDemand](../vsc-library/guides/ONDEMAND.md) |
| Deploy code and data | [Leuven deployment](#deploy-on-leuven) | [Storage](../vsc-library/guides/STORAGE.md) · [Software](../vsc-library/guides/SOFTWARE.md) |
| Select hardware and budget | [Resource selection](#choose-resources) | [Clusters](../vsc-library/guides/CLUSTERS.md) · [Credits and support](../vsc-library/guides/OPERATIONS.md) |
| Size the queue and launch | [Limits](#queue-limits) · [Submission](#submit-ready-work) | [Slurm](../vsc-library/guides/SLURM.md) · [Examples](<../vsc-library/slurm templates/README.md>) |
| Apply for Tier-1 or run H200 jobs | [Tier-1 Sofia](#tier-1-sofia) | [Sofia and Globus](../vsc-library/guides/SOFIA.md) |
| Verify or recover a run | [Monitoring](#monitor-and-recover) · [Collection](#result-collection) | [Integration](../vsc-library/guides/INTEGRATION.md) |

Use the [pinned library](../vsc-library/README.md) for worked examples. Confirm changing
limits against the live scheduler, the award and current site documentation. Record any
discrepancy. Keep the library read-only.

## Project settings

Before a run, complete the following record in the project. Use logical names in public files.
Keep personal identifiers, absolute private paths, account names and access details in approved
private settings. The scripts do not automatically source local settings files.

| Record | Capture |
|---|---|
| Source | Branch, reviewed commit, submodule pins, config and input hashes, protected checkouts |
| Site | Cluster, partition, approved account, job and partition QoS, budget, expiry |
| Storage | Authoritative root, execution directory, verified access, used and allowed bytes and files per location, backup and restore checks |
| Runtime | Definition, lock, image digest, modules, driver, Python and numerical library versions |
| Work | Stable task IDs, dependencies, expected coverage, output ownership, checkpoints and restart criteria |
| Resources | Measured CPU, RAM, GPU, VRAM and elapsed time per task, array limits and submission scope |
| Acceptance | Commands, tolerances, required outputs, submission receipts, evidence paths and cleanup owner |

## Access

Check [Leuven service status](https://status.vscentrum.be/tier2_leuven.html) or
[Tier-1 status](https://status.vscentrum.be/tier1_compute.html). For Leuven, a managed
KU Leuven laptop needs the MFA certificate. On an unmanaged machine, also open the
[VSC firewall](https://firewall.vscentrum.be/) for new connections, including over VPN.
Check the [current location rules](https://docs.vscentrum.be/accounts/location_access_restrictions.html).

### Windows setup and login

Use the native Windows OpenSSH client under the account that runs the tools. If needed, follow
[Windows installation](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_install_firstuse)
and [VSC agent setup](https://docs.vscentrum.be/accounts/ssh_agent_windows.html). With installation
permission, enable the agent once in elevated PowerShell.

```powershell
Set-Service -Name ssh-agent -StartupType Automatic
Start-Service ssh-agent
Get-Service ssh-agent
```

Install the [Smallstep client](https://docs.vscentrum.be/accounts/mfa_login_smallstep.html)
and bootstrap the VSC context under the user's Windows account.

```powershell
winget install Smallstep.step
step ca bootstrap --context VSC --team VSC --team-url=https://hpc.vub.be/_static/VSC-CA.json
```

**The user runs `step ssh login --context VSC`** and completes the browser and authenticator
steps. Agents must never open or automate login, install automatic renewal hooks, bypass MFA or
schedule authentication reminders. If renewal is necessary, ask for that command and wait.

Use `ssh VSC_USER@login.hpc.kuleuven.be` for Leuven. Check the first server fingerprint
against a trusted VSC source before accepting it. Retain host-key verification. The local
Windows agent can serve permitted clients under the same account. WSL, cloud workers and other
machines may use different agents. Never export private keys to bridge them.

Check the relevant certificate's actual validity interval and time zone. Keep the output private.

```powershell
$openSsh = Join-Path $env:WINDIR 'System32\OpenSSH'
Get-Date -Format o
& "$openSsh\ssh-add.exe" -l
& "$openSsh\ssh-add.exe" -L | Select-String '\S+-cert-v01@openssh.com' | ForEach-Object {
    $_.Line | & "$openSsh\ssh-keygen.exe" -L -f -
}
```

### Verify the command channel

On some Leuven gateway routes, `ssh host command` returns success with no output or loses
stderr. The following bounded PowerShell probe sends LF input to native OpenSSH with no trailing
remote command. Replace the login locally after verifying the host key. It deliberately expects
**both markers and remote exit 7**. The first line of the remote script combines remote errors
with output. SSH's own diagnostics remain separate.

```powershell
@'
import os, subprocess, sys
from pathlib import Path
ssh = Path(os.environ["WINDIR"]) / "System32/OpenSSH/ssh.exe"
target = "VSC_USER@login.hpc.kuleuven.be"  # Replace locally.
args = [str(ssh), "-F", "none", "-T", "-o", "BatchMode=yes",
        "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=10",
        "-o", "ConnectionAttempts=1", "-o", "ServerAliveInterval=5",
        "-o", "ServerAliveCountMax=2", target]
# Merge remote streams explicitly on gateways that drop the separate error channel.
script = b"exec 2>&1\nprintf 'VSC_ACCESS_OK\\n'\nprintf 'VSC_ERROR_CHECK\\n' >&2\nexit 7\n"
p = subprocess.run(args, input=script, capture_output=True, timeout=30)
sys.stdout.buffer.write(p.stdout)
sys.stderr.buffer.write(p.stderr)
if p.returncode != 7 or b"VSC_ACCESS_OK" not in p.stdout or b"VSC_ERROR_CHECK" not in p.stdout:
    raise SystemExit(f"Unverified SSH command channel (status {p.returncode}). Diagnose before work.")
'@ | python -
```

`-F none` avoids login hooks. Use a reviewed noninteractive route if a proxy is necessary.
Never disable host-key checks. For normal remote scripts, check the return code and an explicit
completion marker. Use `set -eu`, a bounded timeout and verified stream handling. Empty output
alone proves nothing. Keep Slurm application errors in the job logs.

| Symptom | Check first |
|---|---|
| Expired certificate or permission denied | Account, agent, certificate interval and project membership |
| DNS error, timeout, refusal or portal outage | Network, firewall and site status |
| Host-key warning | Stop and verify the fingerprint independently with VSC |
| Missing marker or unexpected status | Transport, quoting and remote command failure. Reconcile any uncertain write before retrying |

After the probe, inspect relevant files, log tails, quotas, scheduler records and results directly
within the authorized task. Keep reads bounded. Use login nodes for light setup and scheduling.
Run computational debugging in an allocation and large transfers via approved transfer services.

## Deploy on Leuven

1. Edit and test locally. Review the diff, then commit and push the tested revision when authorized.
   Use the same single branch locally, on GitHub and on VSC. Keep code and build definitions in Git.
2. Check running, pending and resumable consumers before updating a checkout, library pin, image
   or configuration. Wait or use a separate frozen DATA checkout for a protected revision.
   Never change a job's source while it waits or runs.
3. In an unused, clean DATA checkout, replace the placeholders below. Use the project's branch
   if it differs from `main`. Check the upstream first. Stop on divergence or an unexpected pin.

```bash
set -eu
cd "$VSC_DATA/{{REPO_NAME}}"
BRANCH=main
EXPECTED_COMMIT=REVIEWED_FULL_COMMIT
test "$(git branch --show-current)" = "$BRANCH"
test -z "$(git status --porcelain)"
git branch -vv
git pull --ff-only
test "$(git rev-parse HEAD)" = "$EXPECTED_COMMIT"
git submodule update --init -- vsc-library
git submodule status
test -z "$(git status --porcelain)"
REVISION=$(git rev-parse HEAD)
PROJECT_ROOT=/allocated/shared/project/root
RUNTIME="$PROJECT_ROOT/{{REPO_NAME}}/runtimes/runtime-v1.sif"
```

Check each registered library against its recorded gitlink. Keep the checkout on DATA. Submit
from its root. Set these variables in the same shell as the later examples. Fix failures locally,
publish a reviewed revision and repeat the affected tests.

### Storage and runtime

| Location | Project policy |
|---|---|
| DATA | Actual Git checkout, specifications, compact logs, manifests and reports |
| PROJECT | Persistent inputs, weights, checkpoints, results, reusable caches and versioned SIF images |
| Native scratch | Isolated job work and disposable caches. Use Lustre for wICE and GPFS for Mindwell |
| `VSC_SCRATCH_NODE` | Fast local job space when available. Publish required work before the allocation ends |

Run `myquota` for Leuven HOME, DATA and scratch. Inspect the allocated PROJECT quota separately.
Check both bytes and inodes on every relevant filesystem, including staging, partial outputs
and checkpoints. Verify group permissions and independent recovery. A persistent mount alone
provides no recovery guarantee.

Set `VSC_PROJECT_ROOT` or `{{PROJECT_UPPER}}_PROJECT_ROOT` to the authorized **shared parent** on
Lustre or GPFS. [The resolver](../src/utils/paths.py) appends `{{REPO_NAME}}` once. Choose one
authoritative root per project. There is no automatic switch or DATA fallback. Read native PROJECT
assets directly where practical. Isolate writable databases and stage only required files.

For staged I/O, `VSC_EXECUTION_ROOT` or `{{PROJECT_UPPER}}_EXECUTION_ROOT` specifies a **full**
working directory for `execution_dir(...)`. Durable helpers still address PROJECT. The supplied
launcher expects direct visibility of the durable root. It does not stage files or forward this
override. wICE P100/V100 nodes cannot access GPFS. For such a combination, use a project launcher
with verified native inputs and runtime, explicit container bindings and a publication step on a
node that can see both filesystems.

Build a target-compatible Apptainer SIF from the reviewed definition and lock. Put **all project
dependencies inside the image** to limit file counts. Keep build caches on native scratch and
the versioned image under `PROJECT_ROOT/{{REPO_NAME}}/runtimes/`. Avoid unpacked venvs, Conda
trees or persistent sandboxes on the cluster. Verify the digest, CPU architecture, modules,
drivers, Python imports and any CUDA operations on the target. Preserve images needed for recovery.

## Choose resources

Optimize elapsed time to verified results within the approved budget. Measure queue delay,
startup, preprocessing, computation, checkpointing, transfer and merge time separately.
A faster GPU can lose its advantage to a longer wait or an input bottleneck.

| Workload | Leuven starting point | What to measure |
|---|---|---|
| CPU tasks | wICE `batch` or Mindwell `batch_graniterapids` | Peak RSS, CPU time, memory bandwidth, throughput across thread counts |
| High host memory | `bigmem` on either cluster or `hugemem` on wICE | Actual peak, per-core memory, availability and billing weight |
| GPU | wICE `gpu_a100` or `gpu_h100`, Mindwell `gpu_b200` | VRAM, GPU utilization, host RAM, input stalls, samples per second and queue time |
| Short functional test | Eligible wICE debug partition | Time to first valid output. Check the one-hour ceiling and debug submission limit |
| Exploration | [Leuven OnDemand](https://ondemand.hpc.kuleuven.be/) or `interactive` | Session lifetime and resource limits. End idle sessions explicitly |

The library lists maximum CPU cores per allocated GPU of 9 for P100, 4 for V100, 18 for A100,
16 for H100 and 24 for B200. Recheck the [hardware table](../vsc-library/guides/CLUSTERS.md)
and live partition. These are ceilings. Size the request from a pilot. Eight interactive CPUs,
a wICE A100 MIG slice or a Mindwell RTX 5000 Ada cannot establish production performance.
OnDemand apps consume scheduled allocations. The portal gives no queue priority. Leuven's
dedicated `interactive` partition is credit-free. Other partitions use their own rates.

For one ordinary Python process, use one task and size `--cpus-per-task`. Keep worker processes
× numerical threads plus loader and coordinator work within the allocation. The launcher
assigns all requested CPUs to each numerical thread pool for a single process. Reduce those
settings for multiple workers. Additional GPUs require application support and a measured gain.

On Leuven, combining explicit memory with `--cpus-per-task` can produce inconsistent CPU
settings when memory drives allocation. The launcher uses partition-default memory.
Check `DefMemPerCPU` and the per-GPU cap. If an explicit-memory variant is needed, remove
the CPU directive and adapt the launcher's required `SLURM_CPUS_PER_TASK` and thread settings.
Validate the resulting allocation and cost. Follow [site-specific guidance](https://docs.vscentrum.be/leuven/slurm_specifics.html)
for MPI and multi-node applications.

Run `sam-balance` and preview the planned job with `sam-quote sbatch` followed by the same
submission arguments. Check `TRESBillingWeights`. Actual allocated cores, GPUs and running time
drive charges. Memory requests can increase billed cores. Allow budget for pilots, retries and
validation. Confirm account access and remaining allocation before scaling.

## Queue limits

Check **what can enter the queue** separately from **what can start**. A partition's quality
of service (QoS) and a job's assigned QoS can differ. The account charged for the work can
also differ from the group of jobs counted against a user limit. See
[Leuven job limits](https://docs.vscentrum.be/leuven/slurm_specifics.html),
[Slurm QoS](https://slurm.schedmd.com/qos.html) and
[resource limits](https://slurm.schedmd.com/resource_limits.html).

### Inspect live limits

Use the actual cluster in every query. Repeat for Mindwell when relevant. Run these reads
before planning a large submission. The last two commands can expose private account details.

```bash
CLUSTER=wice
PARTITION=gpu_a100
sinfo --clusters="$CLUSTER" -o '%P %a %l %D %t %G'
scontrol --clusters="$CLUSTER" show partition "$PARTITION"
scontrol --clusters="$CLUSTER" show partition -o
scontrol --clusters="$CLUSTER" show config | grep -E 'MaxArraySize|SchedulerParameters'
sacctmgr -nP show qos normal,long,debug,interactive format=Name,MaxSubmitJobsPerUser,MaxJobsPerUser,MaxTRESPerUser
sacctmgr -nP show assoc where user="$USER" format=Cluster,Account,MaxSubmitJobs,MaxJobs,DefaultQOS
squeue --clusters="$CLUSTER" --me --array --noheader --format='%i %P %a %q %T %R'
```

Read `QoS=` from **each partition**. The usual Leuven classes are `normal`, `long`, `debug` and
`interactive`. Suffixes are hints. For example, a wICE check returned `normal` for
`gpu_p100_long` and `long` for `gpu_v100_long`. Inspect the assigned job QoS and any account,
association and group limits separately. Blank fields alone do not rule out inherited constraints.
Ask support to confirm a hidden or ambiguous scope.

| Limit | What counts | Planning consequence |
|---|---|---|
| `MaxSubmitJobsPerUser` | Active work, including pending and running jobs and each array element in the applicable scope | Subtract existing use across every project, account and partition sharing that limit |
| `MaxJobsPerUser` and `MaxTRESPerUser` | Running jobs and allocated resources such as cores, GPUs or nodes | Jobs can be accepted and wait for resources to be released |
| Association or group ceiling | Work charged to the relevant association or group, possibly including other users | Check actual aggregate use. A personal queue query cannot measure a shared group's remaining allowance |
| `MaxArraySize` | Largest legal zero-based index is one less than this value | Also check `max_array_tasks` in scheduler parameters for a separate element-count limit |

For each applicable submission ceiling compute `max(0, limit - active elements)`. Take the
smallest available count and respect array constraints separately. For example, with a verified
500-element ceiling and 430 active elements across the relevant partitions, at most 70 more
fit now. If another applicable ceiling leaves 12, submit at most 12. A request for `0-99%4`
still represents **100** submitted elements. The `%4` limits simultaneous runs within that
array. [Slurm array semantics](https://slurm.schedmd.com/job_array.html) apply even when a
compact `squeue` display shows a single row.

### Improve turnaround

1. **Keep ready work available.** Submit independent tasks together within site capacity.
   Refill as work leaves the queue. Preserve true preparation, validation and producer dependencies.
   For a same-cluster dependency use `afterok:JOB_ID` when appropriate. Verify handoffs between
   clusters explicitly. Avoid default `%N` throttles, artificial chains and application job pools.
2. **Fit work to the scheduler.** Split long separable CPU jobs into balanced, restartable shards.
   Group tiny units to amortize startup, file creation and queue slots. Keep seeds and splits stable
   and check exact coverage after merging. Use legal array indices with an explicit task map when
   the scientific IDs exceed `MaxArraySize - 1`. Splitting alone cannot legalize a high index.
3. **Request realistic time.** Use observed runtime spread plus setup, checkpoint and publication
   margin. A shorter credible request can fit a backfill window. Avoid repeated timeouts.
   Compare eligible partitions using expected finish time, transfer cost and hardware compatibility.
4. **Remove measured bottlenecks.** Prepare inputs before allocating GPUs. Stage hot files once
   per node when justified. Use distinct outputs and one verified merge writer. Apply a targeted
   concurrency cap only for an explicit request or demonstrated storage, service or correctness
   constraint. Document the reason and the measurement that would justify lifting it.
5. **Escalate a real limit.** Give VSC support the cluster, partition, job IDs, timestamps, exact
   reason, observed limits, resource measurements, required throughput and duration. Ask whether
   a different eligible partition, approved adjustment or Tier-1 grant fits. Keep within policy.
   Never rotate accounts, duplicate jobs or use debug queues to bypass restrictions.

## Validate on the target

Define pass criteria for experiment 0. Start with a bounded Slurm pilot on each relevant target.
Check image and input identity, import and device availability, path visibility, permissions,
thread use, peak memory, timing and numerical agreement. Test interrupted writes, independent
workers, restart and collection on the chosen filesystem. Verify that actual logs and artifacts
support each claim. An SSH probe, shell job or exit code alone cannot establish application
readiness.

For the supplied example, finish the module and resource placeholders in
[`job.slurm`](../scripts/slurm/job.slurm). Set cluster, account, partition, CPUs, time and the
verified Apptainer module. Keep GPU requests off for the synthetic CPU example.
`#SBATCH` directives do not expand shell variables. Create the log directories before submission.
For an authorized direct run, use the reviewed variables from [deployment](#deploy-on-leuven).

```bash
mkdir -p output/experiment0/logs
sbatch --parsable --clusters=wice --array=0-1 scripts/slurm/job.slurm \
  "$PWD" "$PROJECT_ROOT" "$RUNTIME" "$REVISION" -m scripts.experiment0
```

The two tasks own batches 0 and 1. Capture the returned job ID and cluster. Adapt the array
range, application mapping and log locations together for other configurations. Verify the
complete set in a separate non-array job after both tasks succeed. Use either direct submission
or a plan for a given task set. Reconcile any uncertain outcome before submitting again.

## Submit ready work

For repeated submissions, prepare a private JSON file containing a list of `sbatch` argument
lists. Each argument is one string. Replace placeholders with literal values. The helper does
no shell expansion. Use one cluster, account, submission limit and partition class per plan.

```json
[
  ["--partition=batch", "--array=0-1", "scripts/slurm/job.slurm",
   "/data/REPO", "/project/GROUP", "/project/GROUP/REPO/runtimes/runtime-v1.sif",
   "REVIEWED_FULL_COMMIT", "-m", "scripts.experiment0"]
]
```

Run the standard-library submitter from the reviewed DATA checkout with a compatible Python
and access to Slurm commands. The following **preview** contacts no scheduler and writes no receipt.
Set `LIMIT` to the verified per-user ceiling for the count, not the current free space.

```bash
python -m src.utils.submit_jobs /private/path/plan.json \
  --cluster wice --account "$ACCOUNT" --site-submit-limit "$LIMIT"
```

- By default it counts the user's expanded queue across the whole chosen cluster. For a verified
  partition class, add `--count-partitions "$PARTITIONS"` with **every** partition sharing that
  ceiling as one comma-separated list. Inspect the mapping above first. The filter only changes
  `squeue`. When filtering, include one explicit `--partition=NAME` from that list in every
  plan entry so newly submitted work is counted. The submitter cannot detect an omitted peer
  partition. Use the cluster-wide count if the mapping is unclear.
- Use `--qos` only for an explicitly assigned **job** QoS. It is passed to `sbatch`. The queue
  count spans billing accounts and job QoS values. Never infer `--qos` from a partition name.
- The helper models one per-user submission limit. Verify other constraints separately before
  using automatic refill. If a shared, cross-cluster or additional limit could bind, use a
  reviewed plan sized to all constraints or a project-specific admission check. Slurm remains
  authoritative. A snapshot cannot reserve slots.
- With authorization, append `--submit` to the reviewed command. Keep one submitter alive per
  plan under site rules. It checks capacity every 60 seconds by default when blocked, preserves
  absolute task IDs and splits unthrottled arrays to fit. An explicitly throttled array must fit
  intact. Do not mix multiple submitters that assume exclusive access to the same capacity.
- Review `output/manifests/submissions/` for accepted IDs, task ranges, locks and pending
  acknowledgements. Restart the **same** plan and submission identity to skip accepted work.
  Changing the account, job QoS or plan can create a separate receipt. Never use a new identity
  to retry uncertain tasks. Match the receipt to Slurm first. A failed queue query cannot be
  treated as an empty queue.

## Tier-1 Sofia

### Obtain access

Use the [current VSC Compute call](https://www.vscentrum.be/compute) for eligibility, forms,
limits and cut-off dates. A Leuven credit account or working SSH certificate alone cannot grant
Sofia access. Select the route that fits the proposed work.

| Situation | Action |
|---|---|
| An active Tier-1 project already covers the work | Ask the project moderator to confirm scope and membership. Check the award and resources in [VSC Hub](https://hub.vscentrum.be/). |
| New code needs a Tier-1 benchmark | Apply for a rolling **Starting Grant**. Use the current form, include a short public abstract and describe compatibility and scaling tests. For Sofia, send the completed application to `support@vscentrum.be` with the local VSC coordinator in copy, following the current call. |
| A full campaign has benchmark evidence | Prepare the regular application in English using the current form. Submit through the EasyChair link on the call page. Proposals are grouped at cut-off dates. Allow for review before the planned start. |

Benchmark a representative workload on Tier-1 at the proposed CPU or GPU counts. Keep problem
size and evaluation criteria comparable. Record throughput, elapsed time, memory, I/O and scaling
efficiency. For each job class, multiply measured hours by allocated GPUs or CPU cores and
planned repetitions, then sum by resource. For example, 40 runs of 3 hours on 2 GPUs require
240 GPU-hours. Justify validation and retry allowances separately. Include input, intermediate,
checkpoint and output storage plus transfer time. Explain where adding resources stops helping.

After approval, verify membership, approved work, remaining resources, storage allowance and end
date in Hub. Confirm the exact Slurm account in the award. A Hub label may differ from the
account string. Check [service status](https://status.vscentrum.be/tier1_compute.html), then use
[the portal](https://portal.sofia.vub.be/) or `ssh VSC_USER@login.sofia.vub.be` with VSC
authentication. Verify the first host fingerprint against the
[official Sofia guide](https://docs.vscentrum.be/brussel/tier1_sofia.html).

### Prepare Sofia jobs

**Use a separate site launcher and explicit path configuration.** Sofia has its own HOME and
allocated project scratch. Leuven `VSC_HOME` and `VSC_DATA` are unavailable as direct mounts.
The template's `on_vsc()` detects `VSC_DATA`. On Sofia it can select local paths accidentally.
Do not invent a DATA path or run the Leuven launcher or submitter unchanged.

Use the reviewed commit and pins, a compatible versioned SIF and a verified working set in
approved Sofia storage. Test path resolution, write isolation, device access, recovery and return
of results before scaling. Load the Sofia toolchain in the job. Jobs start in a clean environment.
Pass only necessary variables and avoid `--export=ALL`.

Use Sofia's own `sinfo`, `squeue --me --array`, `scontrol show partition` and `sacct -j JOB_ID`.
Inspect the local QoS, account, array limits and pending reasons. Omit Leuven cluster selectors
and credit tools. Check HOME and the awarded project directory separately for used and allowed
bytes and file counts. Confirm the project fileset with support if the shared quota is unclear.

| Partition | Intended use |
|---|---|
| `zen5_dense` | General CPU work |
| `zen5_himem` | High host-memory CPU work |
| `zen4_h200` | GPU batch work with **exactly 24 CPU cores per GPU** |
| `zen5_vis` | Visualization and light debugging. The default `vsc` account is credit-free, limited to one GPU and 32 CPUs per user across concurrent jobs |

For a one-GPU pilot, use the following resource directives in a Sofia-specific script. Replace
the account and time with award and pilot values. Two GPUs with one task per GPU require
48 CPU cores in total. Sofia rejects `--mem`, `--mem-per-cpu` and `--mem-per-gpu`.

```bash
#SBATCH --account=AWARDED_ACCOUNT
#SBATCH --partition=zen4_h200
#SBATCH --nodes=1
#SBATCH --gpus-per-node=1
#SBATCH --ntasks-per-gpu=1
#SBATCH --cpus-per-task=24
#SBATCH --time=HH:MM:SS
```

### Transfer and return

Use the [managed Globus collections](https://docs.vscentrum.be/globus/collections.html) and the
[library's preview example](../vsc-library/guides/SOFIA.md#powershell-preview). A managed
transfer can continue after the PC disconnects. Check listing, consent, case and permissions
on both sides. The Leuven GPFS project collection starts at `/GROUP/PROJECT/`. In **VSC sofia
projects**, locate `/sofia/projects/GRANT/PROJECT/` by listing the parent first.

1. Copy only authorized inputs to a fresh version directory. Use one-way transfers, checksum
   verification and no destination deletion. A dry run checks the requested paths only. Checksum
   synchronization can overwrite different files with the same name.
2. Record the task ID. Check `globus task show TASK_ID` or **Activity** until `SUCCEEDED`,
   then verify the destination manifest. For estimates use bytes divided by measured throughput
   in that direction. Include small-file and verification overhead.
3. Keep one writer site per run. Return closed checkpoints periodically and verified results,
   logs and receipts to the authoritative Leuven project. Preserve independent backups.
   Check the existing task before retrying an interrupted transfer.
4. Finish and verify return **before grant expiry**. Daily snapshots provide a short seven-day
   recovery window. At expiry compute and write access end. The documented 60-day Globus
   retrieval window ends in deletion of project data. Recheck the award and retention policy.

## Monitor and recover

For Leuven, replace the cluster and job ID below. On Sofia omit `--clusters`. Inspect the
application's actual log files, including stderr, and compare all expected tasks with receipts.

```bash
squeue --clusters="$CLUSTER" --me --array --format='%.20i %.18P %.12T %.12M %R'
scontrol --clusters="$CLUSTER" show job JOB_ID
sacct --clusters="$CLUSTER" -j JOB_ID --format=JobID,State,Elapsed,AllocCPUS,TotalCPU,MaxRSS,ExitCode
tail -n 80 output/experiment0/logs/JOB.log
```

Read step rows for memory use. Sampled `MaxRSS` can miss peaks. Measure GPU memory and
utilization in the application or allocation. A missing queue entry requires a check of terminal
accounting, exit codes, logs and outputs. A job may pass through several
[Slurm reason codes](https://slurm.schedmd.com/job_reason_codes.html).

| Observation | Response |
|---|---|
| `Priority`, `Resources`, reservation or maintenance | A valid request can wait. Inspect availability and constraints. Review the size and time of future submissions. Start estimates can change. |
| Submit limit or definite refusal | Recheck **all** relevant active elements and limits. Refill after capacity returns. A generic QoS error needs diagnosis before retrying. |
| Running job, CPU, GPU or node limit | Inspect allocated resources across running work. More pending jobs cannot release those resources. |
| `Dependency` or `DependencyNeverSatisfied` | Check producer state, exit code and output integrity before changing the workflow. |
| Account, association or QoS error | Verify account membership, balance, grant expiry, allowed partition, requested resources and assigned QoS. |
| Out of memory, timeout or node failure | Review step logs, measured host RAM and VRAM, walltime, checkpoints and remaining coverage. Correct the cause and resume only verified missing work. |
| Unknown submission outcome | Reconcile job IDs, timestamps, arguments, logs and receipts. Keep uncertain locks until resolved. Never submit a duplicate as a test. |

For a long wait an authorized agent may use one temporary **30-minute progress check**. Record
owner, monitor ID, cluster, jobs, evidence paths and termination criteria. Run it where the
approved SSH agent is available. Inspect state, accounting, log tails and expected artifacts.
Report meaningful changes. If access expires, request manual renewal once and pause as needed.
Monitoring grants no permission to submit, retry, cancel or delete work. After reporting all
terminal outcomes, remove the temporary monitor. Also remove it if monitoring is cancelled.

For long jobs, save application, RNG and data-order state periodically to protected storage.
Validate complete checkpoints before publishing a completion pointer. Test signal handling,
resume and any bounded requeue protocol under Slurm first. The stock launcher does not
implement these. The [checkpoint example](<../vsc-library/slurm templates/checkpoint.slurm>)
requires a cooperating application. Preserve logs across attempts.

## Result collection

1. Confirm terminal accounting, coverage and a quiescent source. Run the same launcher in a
   separate **non-array** allocation with `-m scripts.experiment0 --verify`. Compare the expected
   ranges, configuration, numerical reference and runtime. Save the emitted JSON inventory
   separately from wrapper output alongside the source and job evidence.
2. Transfer the complete verified version into fresh, approved staging. Obtain the trusted
   inventory independently. In the corresponding locked local checkout run
   `python -m scripts.experiment0 --collect STAGED_VERSION INVENTORY_JSON`.
   The collector checks source identity and local conflicts before publication and verifies
   the complete destination. Preserve both sides on any discrepancy.
3. Repeat `--verify`, run the analysis and check the actual figures, reports and captions.
   Record local checks, target tests, job IDs, validated outcomes, missing evidence and unresolved
   failures separately in [run history](AGENTS_MEMORY.md). Keep private details out of Git.
4. Verify retained results, checkpoints, receipts, backups and recovery before removing any
   temporary artifact. Check active, pending and resumable consumers on both GPFS and Lustre.
   Clean only exact, authorized, obsolete workspaces. Leave project scratch empty between
   workloads when recovery permits. Never wipe shared roots or depend on purge.
   [Local cleanup](TEMPLATE.md#reviewed-cleanup) is a separate previewed operation.
   Document what was cleaned and anything deferred.
