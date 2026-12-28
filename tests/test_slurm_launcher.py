"""Exercise container-only launch and exit propagation with fake site commands, never real Slurm."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

GPU_CACHES = {
    "CUDA_CACHE_PATH": "nvidia",
    "TRITON_CACHE_DIR": "triton",
    "TORCHINDUCTOR_CACHE_DIR": "inductor",
    "TORCH_EXTENSIONS_DIR": "extensions",
}

# Verify the host setup before simulating a module that overwrites cache settings.
MODULE = r"""
export PATH="$FAKE_BIN:$PATH"
module() {
    [[ -d "$APPTAINER_CACHEDIR" && -d "$APPTAINER_TMPDIR" ]] || return 96
    for key in CUDA_CACHE_PATH TRITON_CACHE_DIR TORCHINDUCTOR_CACHE_DIR TORCH_EXTENSIONS_DIR; do
        override=APPTAINERENV_$key
        [[ -d "${!key}" && "${!key}" == "${!override}" && "${!key}" != "$HOME" ]] || return 97
        export "$key=$HOME" "$override=$HOME"
    done
}
"""

# Execute the real container command with only the explicitly forwarded environment.
APPTAINER = r"""
set -eu
[[ "$1" == exec && "$2" == --cleanenv ]] || exit 98
printf "%s\n" "$@" >> "$CALL_LOG"
scratch_bind="${XDG_CACHE_HOME%/*/*}"
visible=false
while [[ "$1" != *.sif ]]; do
    if [[ "$1" == --bind && "$2" == "$scratch_bind:$scratch_bind" ]]; then visible=true; fi
    shift
done
[[ "$visible" == true ]] || exit 94
shift
for key in CUDA_CACHE_PATH TRITON_CACHE_DIR TORCHINDUCTOR_CACHE_DIR TORCH_EXTENSIONS_DIR; do
    override=APPTAINERENV_$key
    [[ "${!key}" == "${!override}" ]] || exit 99
done
case "$FAULT:${STEP:-preflight}" in
    redirect:preflight) export APPTAINERENV_CUDA_CACHE_PATH="$HOME" ;;
    unset:task) unset APPTAINERENV_TRITON_CACHE_DIR ;;
    missing:task) rmdir "$APPTAINERENV_TORCHINDUCTOR_CACHE_DIR" ;;
    readonly:task) export PATH="$DENY_WRITE:$PATH" ;;
esac
clean=()
for key in "${!APPTAINERENV_@}"; do clean+=("${key#APPTAINERENV_}=${!key}"); done
exec env -i PATH="$PATH" CALL_LOG="$CALL_LOG" "${clean[@]}" "$@"
"""

PYTHON = r"""
set -eu
[[ "$PYTHONNOUSERSITE" == 1 ]] || exit 99
printf "python %s\n" "$1" >> "$CALL_LOG"
for key in CUDA_CACHE_PATH TRITON_CACHE_DIR TORCHINDUCTOR_CACHE_DIR TORCH_EXTENSIONS_DIR; do
    printf "effective %s=%s\n" "$key" "${!key}" >> "$CALL_LOG"
done
if [[ "$1" == -c ]]; then exit 0; fi
[[ $# == 3 && "$2" == example && "$3" == "one argument" ]] || exit 95
exit 7
"""


@pytest.fixture
def launcher(tmp_path):
    bash = shutil.which("bash")
    if not bash and os.name == "nt" and (git := shutil.which("git")):
        candidate = Path(git).resolve().parent.parent / "bin/bash.exe"
        bash = str(candidate) if candidate.is_file() else None
    if not bash:
        pytest.skip("Bash is needed to exercise the Slurm shell example")

    root = str(tmp_path)
    if os.name == "nt":
        root = subprocess.check_output(
            [bash, "-c", 'cygpath -u "$1"', "path", root], text=True
        ).strip()

    def shell_path(path):
        return root + "/" + path.relative_to(tmp_path).as_posix()

    source = Path(__file__).resolve().parents[1] / "scripts/slurm/job.slurm"
    script = tmp_path / "job.slurm"
    content = source.read_text().replace("{{REPO_NAME}}", "Example")
    content = content.replace("{{PROJECT_UPPER}}", "EXAMPLE").replace("{{PACKAGE_NAME}}", "example")
    script.write_text(MODULE + content, encoding="utf-8", newline="\n")
    data, project, scratch, fakebin = (tmp_path / n for n in ("data", "project", "scratch", "bin"))
    repo = data / "Example"
    runtime = project / "Example/runtimes/image.sif"
    home, denied = tmp_path / "home", tmp_path / "readonly"
    for folder in (repo, runtime.parent, scratch, fakebin, home, denied):
        folder.mkdir(parents=True, exist_ok=True)
    runtime.touch()
    commands = {
        "git": 'if [ "$1" = rev-parse ]; then printf "revision\\n"; fi',
        "srun": 'export STEP=task; exec "$@"',
        "apptainer": APPTAINER,
        "python": PYTHON,
        denied / "mktemp": 'if [[ "$1" == "$TORCH_EXTENSIONS_DIR/"* ]]; then exit 1; fi\n'
        'exec /usr/bin/mktemp "$@"',
    }
    for name, body in commands.items():
        path = fakebin / name
        path.write_text("#!/bin/bash\n" + body + "\n", encoding="utf-8", newline="\n")
        path.chmod(0o755)
    env = {
        k: v for k, v in os.environ.items() if not k.startswith(("VSC_", "SLURM_", "APPTAINERENV_"))
    }
    env.update(
        HOME=shell_path(home),
        DENY_WRITE=shell_path(denied),
        VSC_DATA=shell_path(data),
        VSC_SCRATCH=shell_path(scratch),
        SLURM_JOB_ID="123",
        SLURM_CPUS_PER_TASK="2",
        CALL_LOG=shell_path(tmp_path / "calls"),
        FAKE_BIN=shell_path(fakebin),
    )

    for key in GPU_CACHES:
        env[key] = env["APPTAINERENV_" + key] = env["HOME"]

    def run(image, *, cluster="wice", fault="", **overrides):
        return subprocess.run(
            [
                bash,
                shell_path(script),
                shell_path(repo),
                shell_path(project),
                shell_path(image),
                "revision",
                "-m",
                "example",
                "one argument",
            ],
            env={
                **env,
                "SLURM_CLUSTER_NAME": cluster,
                "FAULT": fault,
                **{k: shell_path(v) if isinstance(v, Path) else v for k, v in overrides.items()},
            },
            capture_output=True,
            text=True,
            timeout=45,
        )

    return run, runtime, scratch, tmp_path / "calls"


def test_sofia_rejected_before_creating_workspace_even_with_leuven_paths(launcher):
    run, runtime, scratch, calls = launcher
    result = run(runtime, cluster="sofia")
    assert result.returncode == 2 and "Sofia" in result.stderr
    assert not calls.exists() and not list(scratch.iterdir())


def test_sif_runs_through_apptainer_and_preserves_failure_workspace(launcher):
    run, runtime, scratch, calls = launcher
    result = run(runtime)
    assert result.returncode == 7, result.stderr
    assert "--cleanenv" in calls.read_text() and "image.sif" in calls.read_text()
    assert len(list((scratch / "Example").glob("123_single_*"))) == 1
    assert "verify publication" in result.stdout


def test_clean_gpu_launch_prefers_node_scratch_and_isolates_retries(launcher):
    run, runtime, scratch, calls = launcher
    node = scratch.parent / "node scratch"
    node.mkdir()
    for _ in range(2):
        result = run(runtime, VSC_SCRATCH_NODE=node, SLURM_JOB_GPUS="0", SLURM_ARRAY_TASK_ID="4")
        assert result.returncode == 7, result.stderr
    workspaces = list((node / "Example").glob("123_4_*"))
    assert len(workspaces) == 2 and not list(scratch.iterdir())
    lines = calls.read_text().splitlines()
    assert lines.count("--nv") == 4
    assert lines.count("python -c") == lines.count("python -m") == 2
    for work in workspaces:
        if os.name != "nt":
            assert work.stat().st_mode & 0o077 == 0
        assert not list(work.rglob(".write-check.*"))
        for key, leaf in GPU_CACHES.items():
            assert (work / "cache" / leaf).is_dir()
            suffix = f"/{work.name}/cache/{leaf}"
            assert sum(s.startswith(f"effective {key}=") and s.endswith(suffix) for s in lines) == 2


@pytest.mark.parametrize(
    ("fault", "key"),
    [
        ("redirect", "CUDA_CACHE_PATH"),
        ("unset", "TRITON_CACHE_DIR"),
        ("missing", "TORCHINDUCTOR_CACHE_DIR"),
        ("readonly", "TORCH_EXTENSIONS_DIR"),
    ],
)
def test_bad_cache_stops_before_python_in_affected_container(launcher, fault, key):
    run, runtime, _, calls = launcher
    result = run(runtime, fault=fault)
    assert result.returncode == 2 and key in result.stderr, result.stderr
    lines = calls.read_text().splitlines()
    assert lines.count("python -c") == (0 if fault == "redirect" else 1)
    assert "python -m" not in lines


def test_unusable_node_scratch_falls_back_to_native_only(launcher):
    run, runtime, scratch, _ = launcher
    for folder in ("home", "data", "absent"):
        result = run(runtime, VSC_SCRATCH_NODE=scratch.parent / folder)
        assert result.returncode == 7, result.stderr
    assert len(list((scratch / "Example").iterdir())) == 3
    assert not list((scratch.parent / "home").iterdir())


def test_no_safe_scratch_or_invalid_job_id_blocks_launch(launcher):
    run, runtime, scratch, calls = launcher
    root = scratch.parent
    result = run(runtime, VSC_SCRATCH_NODE=root / "home", VSC_SCRATCH=scratch / "../data")
    assert result.returncode == 2 and "No usable" in result.stderr
    result = run(runtime, SLURM_ARRAY_TASK_ID="../escape")
    assert result.returncode == 2 and "Invalid Slurm" in result.stderr
    assert not calls.exists() and not list(scratch.iterdir())


@pytest.mark.parametrize("name", ["python", "missing.sif"])
def test_noncontainer_or_missing_runtime_fails_before_site_commands(launcher, name):
    run, runtime, scratch, calls = launcher
    invalid = runtime.with_name(name)
    if name == "python":
        invalid.touch()
    result = run(invalid)
    assert result.returncode == 2 and "PROJECT .sif container" in result.stderr
    assert not calls.exists() and not list(scratch.iterdir())
