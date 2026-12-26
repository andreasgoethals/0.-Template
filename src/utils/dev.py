"""Run from the checkout root with python -B -m src.utils.dev."""

import json
import os
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from src.utils import paths, workspaces

# Project-owned paths only. Authentication settings (including HF_HOME) stay with the user.
WORK_PATHS = {
    "UV_PROJECT_ENVIRONMENT": ".venv",
    "PYTHONPYCACHEPREFIX": "cache/python",
    "RUFF_CACHE_DIR": "cache/ruff",
    "MYPY_CACHE_DIR": "cache/mypy",
    "MPLCONFIGDIR": "cache/matplotlib",
    "HF_HUB_CACHE": "models/huggingface/hub",
    "HF_XET_CACHE": "models/huggingface/xet",
    "HF_ASSETS_CACHE": "models/huggingface/assets",
    "HF_DATASETS_CACHE": "models/huggingface/datasets",
    "TORCH_HOME": "models/torch",
    "IPYTHONDIR": "cache/ipython",
    "JUPYTER_RUNTIME_DIR": "temp/jupyter",
    "COVERAGE_FILE": "tests/.coverage",
    "TEMP": "temp",
    "TMP": "temp",
    "TMPDIR": "temp",
}
OVERRIDES = {
    "--active",
    "--cache-dir",
    "--config-file",
    "--directory",
    "--env-file",
    "--frozen",
    "--isolated",
    "--link-mode",
    "--no-cache",
    "--no-config",
    "--no-project",
    "--no-sync",
    "--project",
    "--script",
    "--system",
    "--with",
    "--with-editable",
    "--with-requirements",
}


def _agent_scratch(work: Path, configured: str) -> Path:
    """Keep the caller's managed run isolated, including through a nested uv invocation."""
    scratch = Path(configured)
    if scratch.is_relative_to(work):
        relative = scratch.relative_to(work)
        parts = relative.parts
        if (
            len(parts) == 4
            and parts[0] == "agents"
            and parts[1] in paths.AGENTS
            and parts[2].startswith("run-")
            and parts[3] == "scratch"
            and paths.checked_child(work, relative.as_posix()).is_dir()
            and workspaces.registered_owner(work) == paths.REPO_ROOT
        ):
            return scratch
    raise ValueError("PROJECT_RUN_DIR must point to an existing run for this checkout.")


def locations():
    """Inspect routes without creating work, caches or a virtual environment."""
    work = paths.work_dir()
    routes = {key: paths.checked_child(work, name) for key, name in WORK_PATHS.items()}
    build_root = work
    if run := os.environ.get("PROJECT_RUN_DIR"):
        scratch = _agent_scratch(work, run)
        routes.update(dict.fromkeys(("TEMP", "TMP", "TMPDIR"), scratch))
        build_root = scratch
    # Keep TeX output and auxiliary files together. AUX is a Windows device name.
    routes["PAPER_BUILD_DIR"] = paths.checked_child(build_root, "build/paper")
    routes["UV_CACHE_DIR"] = paths.uv_cache_dir(work)
    routes["PROJECT_WORK_DIR"] = work
    return routes


def environment():
    routes = locations()
    work = paths.work_dir(claim=True)
    if work != routes["PROJECT_WORK_DIR"]:
        raise ValueError("Checkout registration changed during setup. Inspect paths again.")
    env = os.environ.copy()
    for key in (
        "VIRTUAL_ENV",
        "CONDA_PREFIX",
        "PYTHONHOME",
        "UV_PROJECT",
        "UV_WORKING_DIR",
        "UV_ACTIVE",
        "UV_SYSTEM_PYTHON",
        "UV_FROZEN",
        "UV_NO_SYNC",
        "UV_NO_PROJECT",
        "UV_PYTHON_INSTALL_DIR",
        "UV_NO_CACHE",
        "UV_ISOLATED",
        "UV_LOCKED",
        "UV_CONFIG_FILE",
        "UV_NO_CONFIG",
        "UV_UPGRADE",
        "UV_UPGRADE_PACKAGE",
        "UV_ENV_FILE",
    ):
        env.pop(key, None)
    routes["TEMP"].mkdir(parents=True, exist_ok=True)
    routes["COVERAGE_FILE"].parent.mkdir(exist_ok=True)
    env.update({key: str(path) for key, path in routes.items()})
    cache = paths.checked_child(work, "cache/pytest").as_posix()
    env["PYTEST_ADDOPTS"] = (
        env.get("PYTEST_ADDOPTS", "")
        + f' -o "cache_dir={cache}" -o tmp_path_retention_policy=failed'
    ).strip()
    env.update(
        UV_LINK_MODE="copy",
        PIP_REQUIRE_VIRTUALENV="true",
        UV_PYTHON_DOWNLOADS="never",
        UV_NO_PYTHON_DOWNLOADS="1",
    )
    return env


def _finish_scratch(root: Path, status: int) -> None:
    # pytest owns the contents. Never sweep temp, recursively delete files or follow links.
    try:
        paths.reject_links(root)
        if status == 0:
            for child in root.iterdir():
                if child.name.startswith("pytest-of-"):
                    paths.reject_links(child)
                    child.rmdir()
        root.rmdir()
    except (OSError, ValueError):
        print(f"Retained test scratch: {root}", file=sys.stderr)


def _invoke(args, env):
    if args[0] != "run":
        return subprocess.call(["uv", *args], env=env, cwd=paths.REPO_ROOT)
    # A caller-supplied pytest base can delete another session's files on startup.
    if "--basetemp" in env.get("PYTEST_ADDOPTS", "") or (
        "pytest" in args and any(arg.split("=", 1)[0] == "--basetemp" for arg in args)
    ):
        raise SystemExit("Remove --basetemp. Each run owns its pytest temporary directory.")
    # A run can invoke pytest indirectly. Never let one session rotate another's fixtures.
    root = Path(tempfile.mkdtemp(prefix="pytest-", dir=env["TEMP"]))
    status = 1
    try:
        # Also enforce locking if a child argument named --locked consumed the CLI flag.
        child = {**env, "UV_LOCKED": "true", "PYTEST_DEBUG_TEMPROOT": str(root)}
        status = subprocess.call(["uv", *args], env=child, cwd=paths.REPO_ROOT)
        return status
    finally:
        _finish_scratch(root, status)


def check():
    """Run the project's local checks without updating the lock or rewriting source."""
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
        status = _invoke(["run", "--locked", "--extra", "dev", "python", "-m", *command], env)
        if status:
            return status
    print("Local tests, lint and formatting passed.")
    return 0


def _uv_args(args):
    # A literal -- separates uv options from application arguments with the same spelling.
    options = args[1 : args.index("--") if "--" in args else None]
    for option in options:
        flag = option.split("=", 1)[0]
        if flag in OVERRIDES or flag.startswith(("-C", "-s", "-w", "-n")):
            raise SystemExit(f"Cannot override project routing or locking with {flag}.")
        if args[0] != "lock" and (
            flag in {"--upgrade", "--upgrade-package"} or flag.startswith(("-U", "-P"))
        ):
            raise SystemExit("Use lock for explicit dependency updates.")
    if args[0] != "lock" and "--locked" not in options:
        return [args[0], "--locked", *args[1:]]
    return args


def main(args):
    if not args or args == ["paths"]:
        print(json.dumps({key: str(path) for key, path in locations().items()}, indent=2))
        return 0
    if args[0] not in {"lock", "sync", "run", "tree", "check"}:
        raise SystemExit("Use paths, lock, sync, run, tree or check.")
    if args[0] == "check" and len(args) != 1:
        raise SystemExit("check takes no arguments. Use run for individual commands.")
    project = tomllib.loads((paths.REPO_ROOT / "pyproject.toml").read_text("utf-8"))
    if "{" in project["project"]["name"]:
        raise SystemExit("Initialize a new copy first. See documentation/README.md.")
    args = _uv_args(args)
    lock = paths.checked_child(paths.REPO_ROOT, "uv.lock")
    if args[0] != "lock" and not lock.is_file():
        raise SystemExit("Missing uv.lock. Restore the project lock or create the initial one.")
    if args[0] == "check":
        return check()
    return _invoke(args, environment())


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
