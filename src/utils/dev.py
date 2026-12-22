"""Portable equivalent of project-uv for local development. Run with python -B."""

import os
import subprocess
import sys
import tomllib

from src.utils import paths


def environment():
    work = paths.work_dir(claim=True)
    env = os.environ.copy()
    for key in (
        "VIRTUAL_ENV",
        "CONDA_PREFIX",
        "PYTHONHOME",
        "UV_PROJECT",
        "UV_WORKING_DIR",
        "UV_ACTIVE",
        "UV_SYSTEM_PYTHON",
    ):
        env.pop(key, None)
    for var, name in {
        "UV_PROJECT_ENVIRONMENT": ".venv",
        "UV_CACHE_DIR": "cache/uv",
        "PYTHONPYCACHEPREFIX": "cache/python",
        "RUFF_CACHE_DIR": "cache/ruff",
        "MYPY_CACHE_DIR": "cache/mypy",
        "MPLCONFIGDIR": "cache/matplotlib",
        "HF_HOME": "models/huggingface",
        "TORCH_HOME": "models/torch",
        "IPYTHONDIR": "cache/ipython",
        "JUPYTER_RUNTIME_DIR": "temp/jupyter",
        "COVERAGE_FILE": "tests/.coverage",
        "TEMP": "temp",
        "TMP": "temp",
        "TMPDIR": "temp",
    }.items():
        target = paths.checked_child(work, name)
        if var == "TEMP":
            target.mkdir(parents=True, exist_ok=True)
        env[var] = str(target)
    paths.checked_child(work, "tests").mkdir(exist_ok=True)
    cache = paths.checked_child(work, "cache/pytest").as_posix()
    env["PYTEST_ADDOPTS"] = env.get("PYTEST_ADDOPTS", "") + f' -o "cache_dir={cache}"'
    env.update(PROJECT_WORK_DIR=str(work), UV_LINK_MODE="copy", UV_NO_PYTHON_DOWNLOADS="1")
    return env


def check():
    """Run the project's local checks without updating the lock or rewriting source."""
    if not (paths.REPO_ROOT / "uv.lock").is_file():
        raise SystemExit("Missing uv.lock. Restore the project lock or create the initial one.")
    sources = ["src", "scripts", "tests"]
    if (paths.REPO_ROOT / "_template").is_dir():
        sources.append("_template")
    env = environment()
    for command in (
        ["pytest", "-q"],
        ["ruff", "check", "."],
        ["ruff", "format", "--check", *sources],
    ):
        print("Running", *command, flush=True)
        status = subprocess.call(
            ["uv", "run", "--locked", "--extra", "dev", "python", "-m", *command],
            env=env,
            cwd=paths.REPO_ROOT,
        )
        if status:
            return status
    print("Local tests, lint and formatting passed.")
    return 0


def main(args):
    if not args or args[0] == "paths":
        print(paths.work_dir())
        return 0
    if args[0] not in {"lock", "sync", "run", "tree", "check"}:
        raise SystemExit("Use paths, lock, sync, run, tree or check.")
    if any(
        a.split("=")[0]
        in {
            "--directory",
            "--project",
            "--active",
            "--system",
            "--isolated",
            "--link-mode",
            "--cache-dir",
            "--script",
        }
        for a in args
    ):
        raise SystemExit("Do not bypass project routing.")
    project = tomllib.loads((paths.REPO_ROOT / "pyproject.toml").read_text("utf-8"))
    if "{" in project["project"]["name"]:
        raise SystemExit("Initialize a new copy first. See documentation/README.md.")
    if args[0] == "check":
        if len(args) != 1:
            raise SystemExit("check takes no arguments. Use run for individual commands.")
        return check()
    return subprocess.call(["uv", *args], env=environment(), cwd=paths.REPO_ROOT)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
