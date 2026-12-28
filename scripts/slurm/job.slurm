#!/bin/bash -l
# Leuven Tier-2 only. Fill resource directives and submit from the DATA checkout.
# Arguments: DATA_CHECKOUT SHARED_PROJECT_ROOT PROJECT_RUNTIME EXPECTED_COMMIT PYTHON_ARGS...
# Runtime: a versioned PROJECT SIF; dependencies stay inside it to respect file-count quotas.
#SBATCH --job-name={{PACKAGE_NAME}}
#SBATCH --account=TODO_credit_account
#SBATCH --clusters=TODO_cluster
#SBATCH --partition=TODO_partition
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=TODO_cpus_per_task
# Use verified partition-default memory; explicit memory + CPUs can break Leuven srun.
#SBATCH --time=TODO_walltime
##SBATCH --gpus-per-node=1
# Create output/logs before submission. Slurm opens logs before Bash runs.
#SBATCH --output=output/logs/%x_%A_%a.log
#SBATCH --error=output/logs/%x_%A_%a_error.log
#SBATCH --open-mode=append
set -euo pipefail

cluster=${SLURM_CLUSTER_NAME:-}
if [[ "${cluster,,}" == sofia ]]; then
    echo "This launcher requires Leuven storage. Use a project-specific launcher on Sofia." >&2
    exit 2
fi

[[ $# -ge 5 ]] || { echo "Usage: job.slurm CHECKOUT PROJECT_ROOT IMAGE.sif COMMIT PYTHON_ARGS..." >&2; exit 2; }
for path in "$1" "$2" "$3"; do
    [[ "$path" = /* ]] || { echo "Paths must be absolute: $path" >&2; exit 2; }
done
REPO=$(realpath "$1")
VSC_PROJECT_ROOT=$(realpath -e "$2")
export VSC_PROJECT_ROOT
export "{{PROJECT_UPPER}}_PROJECT_ROOT=$VSC_PROJECT_ROOT"
RUNTIME=$(realpath "$3")
[[ "$RUNTIME" == *.sif && -f "$RUNTIME" ]] || { echo "Runtime must be an existing PROJECT .sif container; unpacked environments are not allowed." >&2; exit 2; }
EXPECTED_COMMIT=$4
shift 4
ASSETS="$VSC_PROJECT_ROOT/{{REPO_NAME}}"
DATA=$(realpath -e "${VSC_DATA:?}")
export VSC_DATA="$DATA"
[[ "$REPO/" == "$DATA/"* ]] || { echo "Checkout must be on DATA." >&2; exit 2; }
for protected in "$DATA" "${VSC_HOME:-}" "${VSC_SCRATCH:-}" "${VSC_SCRATCH_NODE:-}" \
                 "${VSC_SCRATCH_GPFS1:-}" "${VSC_SCRATCH_LUSTRE1:-}"; do
    [[ -n "$protected" ]] || continue
    protected=$(realpath -m -- "$protected")
    if [[ "$VSC_PROJECT_ROOT/" == "$protected/"* || "$protected/" == "$VSC_PROJECT_ROOT/"* ]]; then
        echo "PROJECT must be separate from DATA/HOME/SCRATCH." >&2; exit 2
    fi
done
[[ "$RUNTIME/" == "$ASSETS/runtimes/"* ]] || { echo "Runtime must be under PROJECT/<project>/runtimes/." >&2; exit 2; }
[[ -d "$ASSETS" ]] || { echo "Missing PROJECT assets; no fallback to DATA." >&2; exit 2; }
cd "$REPO"
# Refuse a checkout changed while the job waited; keep this revision frozen throughout execution.
[[ "$(git rev-parse HEAD)" == "$EXPECTED_COMMIT" ]] || { echo "Checkout revision changed." >&2; exit 2; }
[[ -z "$(git ls-files --others --exclude-standard -- src scripts config)" ]] || { echo "Untracked source." >&2; exit 2; }
git diff --quiet HEAD || { echo "Tracked files or submodule pins changed." >&2; exit 2; }

REPORTS="$DATA/{{REPO_NAME}}/output"
[[ ! -L "$ASSETS" && ! -L "$REPORTS" ]] || { echo "Refusing linked project directories." >&2; exit 2; }
[[ ${SLURM_JOB_ID:-} =~ ^[0-9]+$ && ${SLURM_ARRAY_TASK_ID:-0} =~ ^[0-9]+$ ]] || {
    echo "Invalid Slurm job or array task ID." >&2; exit 2
}

# Resolve site aliases before checking containment. Each attempt owns a fresh directory.
reserve_workspace() {
    local key root protected path
    for key in VSC_SCRATCH_NODE VSC_SCRATCH; do
        [[ ${!key:-} == /* ]] || continue
        root=$(realpath -e -- "${!key}" 2>/dev/null) || continue
        [[ "$root" != / && -d "$root" && -w "$root" && -x "$root" ]] || continue
        WORK_ROOT="$root/{{REPO_NAME}}"
        for protected in "$HOME" "${VSC_HOME:-}" "$DATA" "$VSC_PROJECT_ROOT"; do
            [[ -d "$protected" ]] || continue
            path=$(realpath -e -- "$protected") || return 2
            [[ "$WORK_ROOT/" != "$path/"* ]] || continue 2
        done
        [[ ! -L "$WORK_ROOT" ]] || continue
        mkdir -p -- "$WORK_ROOT" || continue
        [[ $(realpath -e -- "$WORK_ROOT") == "$WORK_ROOT" ]] || continue
        WORK=$(mktemp -d -- "$WORK_ROOT/${SLURM_JOB_ID}_${SLURM_ARRAY_TASK_ID:-single}_XXXXXXXX") || continue
        export "$key=$root"
        if [[ "$key" == VSC_SCRATCH ]]; then export VSC_SCRATCH_NODE=""; fi
        return 0
    done
    echo "No usable node-local or native scratch for a private workspace." >&2
    return 2
}
reserve_workspace
mkdir -p -- "$REPORTS"

# One source of truth for host exports, clean-container overrides and runtime checks.
readonly -a cache_paths=(
    TMPDIR="$WORK/tmp" XDG_CACHE_HOME="$WORK/cache"
    CUDA_CACHE_PATH="$WORK/cache/nvidia" TRITON_CACHE_DIR="$WORK/cache/triton"
    TORCHINDUCTOR_CACHE_DIR="$WORK/cache/inductor" TORCH_EXTENSIONS_DIR="$WORK/cache/extensions"
    HF_HOME="$WORK/cache/huggingface" TORCH_HOME="$WORK/cache/torch"
    PIP_CACHE_DIR="$WORK/cache/pip" MPLCONFIGDIR="$WORK/cache/matplotlib"
)
route_caches() {
    local setting
    export APPTAINER_CACHEDIR="$WORK/apptainer-cache" APPTAINER_TMPDIR="$WORK/apptainer-tmp"
    mkdir -p -- "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR" "${cache_paths[@]#*=}"
    for setting in "${cache_paths[@]}"; do
        export "$setting" "APPTAINERENV_$setting"
    done
}
route_caches
module load TODO_apptainer_module  # validate the host runtime/driver on the target nodes
route_caches  # Module initialization may have replaced host or container settings.
export OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:?}" MKL_NUM_THREADS="$SLURM_CPUS_PER_TASK"
export OPENBLAS_NUM_THREADS="$SLURM_CPUS_PER_TASK" BLIS_NUM_THREADS="$SLURM_CPUS_PER_TASK"
export NUMEXPR_NUM_THREADS="$SLURM_CPUS_PER_TASK" OMP_MAX_ACTIVE_LEVELS=1

# Host user-site packages must not silently supply dependencies missing from the image.
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
# Carry only explicit paths, resource identity and thread settings into the immutable image.
for name in "{{PROJECT_UPPER}}_PROJECT_ROOT" VSC_DATA VSC_PROJECT_ROOT VSC_SCRATCH VSC_SCRATCH_NODE \
            OMP_NUM_THREADS MKL_NUM_THREADS OPENBLAS_NUM_THREADS BLIS_NUM_THREADS NUMEXPR_NUM_THREADS \
            OMP_MAX_ACTIVE_LEVELS PYTHONDONTWRITEBYTECODE PYTHONNOUSERSITE CUDA_VISIBLE_DEVICES ${!SLURM_@}; do
    if [[ -v "$name" ]]; then export "APPTAINERENV_$name=${!name}"; fi
done
runner=(apptainer exec --cleanenv --bind "$REPO:$REPO:ro" --bind "$REPORTS:$REPORTS:rw"
        --bind "$ASSETS:$ASSETS" --bind "$WORK_ROOT:$WORK_ROOT")
if [[ -n "${SLURM_JOB_GPUS:-}" || -n "${CUDA_VISIBLE_DEVICES:-}" ]]; then runner+=(--nv); fi
# Carry expectations as arguments, independently of the environment. Check again in
# the srun task, where the effective mounts or overrides may differ from preflight.
runner+=("$RUNTIME" /bin/sh -eu -c '
    while [ "$1" != -- ]; do
        name=${1%%=*}
        expected=${1#*=}
        shift
        if [ "$(printenv "$name")" != "$expected" ] || ! [ -O "$expected" ] ||
           [ "$(cd -P "$expected" && pwd -P)" != "$expected" ] ||
           ! probe=$(mktemp "$expected/.write-check.XXXXXXXX"); then
            echo "Missing, redirected or unwritable job directory for $name" >&2
            exit 2
        fi
        rm -- "$probe"
    done
    shift
    exec python "$@"
' verify-job-paths "${cache_paths[@]}" --)
"${runner[@]}" -c 'from src.utils.paths import describe; print(describe())'
echo "commit=$EXPECTED_COMMIT runtime=$RUNTIME workspace=$WORK"
# The application publishes periodically and on completion. A shell trap cannot prove safe cleanup.
set +e
srun "${runner[@]}" "$@"
status=$?
echo "exit=$status; verify publication and all active/queued/resumable users before removing $WORK"
exit "$status"
