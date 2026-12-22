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


def main(args):
    if not args or args[0] == "paths":
        print(paths.work_dir())
        return 0
    if args[0] not in {"lock", "sync", "run", "tree"}:
        raise SystemExit("Use paths, lock, sync, run or tree.")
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
    return subprocess.call(["uv", *args], env=environment(), cwd=paths.REPO_ROOT)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
