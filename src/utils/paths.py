"""Resolve local paths and Leuven's DATA checkout, PROJECT assets and disposable SCRATCH.

Configure a shared PROJECT root; the project name is appended. No large-asset fallback to DATA.
Sofia requires a separate site layout. Filesystem suitability and quotas need cluster validation.
"""

from __future__ import annotations

import os
import stat
import tempfile
import time
from pathlib import Path

PROJECT_NAME = "{{REPO_NAME}}"
WORK_NAME = "{{WORK_NAME}}"
PAPER_NAME = "{{PAPER_NAME}}"
REPO_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ENV_VARS = ("{{PROJECT_UPPER}}_PROJECT_ROOT", "VSC_PROJECT_ROOT")
EXECUTION_ENV_VARS = ("{{PROJECT_UPPER}}_EXECUTION_ROOT", "VSC_EXECUTION_ROOT")
# Accept existing configuration without silently moving a project's assets.
STAGING_ENV_VARS = ("{{PROJECT_UPPER}}_STAGING_ROOT", "VSC_STAGING_ROOT")


def on_vsc() -> bool:
    """Detect Leuven's DATA layout. Sofia jobs must never fall back to local paths."""
    if os.environ.get("SLURM_CLUSTER_NAME", "").casefold() == "sofia":
        raise ValueError("Sofia requires a project-specific launcher and explicit scratch paths.")
    return bool(os.environ.get("VSC_DATA"))


def _env_path(name: str) -> Path | None:
    value = os.environ.get(name)
    if not value:
        return None
    path = Path(value).expanduser()
    if on_vsc() and not path.is_absolute():
        raise ValueError(f"{name} must be absolute on VSC.")
    return path if path.is_absolute() else REPO_ROOT / path


def staging_override() -> Path | None:
    for name in (*PROJECT_ENV_VARS, *STAGING_ENV_VARS):
        if path := _env_path(name):
            return path
    return None


def project_root() -> Path:
    """Configured persistent storage, never DATA/HOME/SCRATCH on the cluster."""
    root = staging_override()
    if not on_vsc():
        return root or REPO_ROOT
    if root is None:
        raise ValueError(
            f"Set {PROJECT_ENV_VARS[0]} or VSC_PROJECT_ROOT to allocated PROJECT storage."
        )
    resolved = root.resolve()
    protected = [
        REPO_ROOT,
        *filter(
            None,
            (
                _env_path(key)
                for key in (
                    "VSC_DATA",
                    "VSC_HOME",
                    "VSC_SCRATCH",
                    "VSC_SCRATCH_NODE",
                    "VSC_SCRATCH_GPFS1",
                    "VSC_SCRATCH_LUSTRE1",
                )
            ),
        ),
    ]
    for path in protected:
        other = path.resolve()
        if resolved.is_relative_to(other) or other.is_relative_to(resolved):
            raise ValueError(f"PROJECT must be separate from checkout/DATA/HOME/SCRATCH: {root}")
    return root


def staging_root() -> Path:
    """Compatibility name for project_root(); not a temporary staging area."""
    return project_root()


def execution_root() -> Path:
    """Full project/job working directory; default to durable assets, never choose a filesystem."""
    root = next((path for name in EXECUTION_ENV_VARS if (path := _env_path(name))), None)
    if root is None:
        return _asset()
    if on_vsc():
        for protected in (REPO_ROOT, _env_path("VSC_DATA"), _env_path("VSC_HOME")):
            if protected is not None and (
                root.resolve().is_relative_to(protected.resolve())
                or protected.resolve().is_relative_to(root.resolve())
            ):
                raise ValueError("Execution assets must be separate from checkout/DATA/HOME.")
    return root


def execution_dir(*parts: str) -> Path:
    """Explicit working files only; publication to durable helpers is the project's responsibility."""
    return _contained(execution_root(), *parts)


def data_root() -> Path:
    # Site-provided mount aliases may be absent from a clean container.
    root = _env_path("VSC_DATA") if on_vsc() else None
    return root.resolve() if root else REPO_ROOT


def scratch_root() -> Path:
    """Native disposable scratch; never quietly substitute DATA."""
    root = _env_path("VSC_SCRATCH_NODE") or _env_path("VSC_SCRATCH")
    if on_vsc() and root is None:
        raise ValueError("VSC_SCRATCH_NODE or VSC_SCRATCH is required for disposable work.")
    if on_vsc():
        return root.resolve()
    return checked_child(work_dir(), "scratch")


def _relative_parts(name: str) -> tuple[str, ...]:
    parts = tuple(name.split("/"))
    if (
        any(p in {"", ".", ".."} or p.endswith((" ", ".")) for p in parts)
        or "\\" in name
        or ":" in name
    ):
        raise ValueError("Use a relative identifier with / separators and no traversal.")
    return parts


def _contained(root: Path, *parts: str) -> Path:
    for part in parts:
        _relative_parts(part)
    folder = root.joinpath(*parts)
    if folder.resolve() != root.resolve().joinpath(*parts):
        raise ValueError("Path escapes its location through a link.")
    return folder


def reject_links(path: Path) -> None:
    for item in (path, *path.parents):
        if os.path.lexists(item) and (
            item.is_symlink()
            or getattr(item.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ValueError(f"Refusing linked path: {item}")


def checked_child(root: Path, *parts: str) -> Path:
    child = _contained(root, *parts)
    reject_links(child)
    return child


def work_dir(*, claim: bool = False) -> Path:
    """A local checkout owns one disjoint tree. Share the project-uv marker protocol."""
    if on_vsc():
        raise ValueError("Use VSC scratch and the PROJECT SIF on VSC.")
    name = "Template" if WORK_NAME.startswith("{") else WORK_NAME
    root = Path(
        os.environ.get("PROJECT_WORK_DIR", Path.home() / "Project Work" / name)
    ).expanduser()
    if (
        not root.is_absolute()
        or ".." in root.parts
        or root.is_relative_to(REPO_ROOT)
        or REPO_ROOT.is_relative_to(root)
        or root == Path.home() / "Project Work"
        or any(p.casefold() == "_shared" for p in root.parts)
    ):
        raise ValueError("Choose an absolute, separate project work directory.")
    marker = checked_child(root, ".project-root")
    if any(
        (p / ".git").exists()
        or (
            (p / ".project-root").exists()
            and Path((p / ".project-root").read_text("utf-8").strip()) != REPO_ROOT
        )
        for p in root.parents
    ):
        raise ValueError("Do not nest work inside another project.")
    # Check the marker after listing in case a simultaneous claim created the first entry.
    if root.exists() and any(root.iterdir()) and not marker.exists():
        raise ValueError("Refusing to claim nonempty unmanaged work directory.")
    if claim and not marker.exists():
        root.mkdir(parents=True, exist_ok=True)
        try:
            with marker.open("x", encoding="utf-8") as handle:
                handle.write(str(REPO_ROOT) + "\n")
        except FileExistsError:
            pass  # Another invocation won the exclusive create. Verify its claim below.
    if marker.exists():
        reject_links(marker)
        # A concurrent first use can briefly see the marker before its writer closes it.
        for _ in range(10):
            owner = marker.read_text("utf-8").strip()
            if owner:
                break
            time.sleep(0.01)
        if not owner or Path(owner) != REPO_ROOT:
            raise ValueError("Work directory belongs to another checkout. Set PROJECT_WORK_DIR.")
    return root


def uv_cache_dir(work: Path) -> Path:
    """One external package cache can serve unrelated, independently locked environments."""
    default = Path.home() / "Project Work" / "_Shared" / "Package Cache" / "uv"
    cache = Path(os.environ.get("UV_CACHE_DIR") or default).expanduser()
    if not cache.is_absolute() or ".." in cache.parts:
        raise ValueError("UV_CACHE_DIR must be an absolute path without traversal.")
    reject_links(cache)
    if any(cache.is_relative_to(p) or p.is_relative_to(cache) for p in (work, REPO_ROOT)):
        raise ValueError("UV_CACHE_DIR must be separate from the checkout and project work.")
    if any(
        (p / ".git").exists() or (p / ".project-root").exists() for p in (cache, *cache.parents)
    ):
        raise ValueError("Keep UV_CACHE_DIR outside repositories and project work folders.")
    return cache


def new_workspace(agent: str | None = None) -> Path:
    """Allocate a private directory even for simultaneous runs of the same agent."""
    if agent is not None and agent not in {"codex", "claude", "other"}:
        raise ValueError("Unknown agent")
    if on_vsc():
        root = workspace_dir("runs")
    else:
        root = checked_child(work_dir(claim=True), "agents/" + agent if agent else "scratch")
    root.mkdir(exist_ok=True, parents=True)
    return Path(tempfile.mkdtemp(dir=root))


def models_dir(*parts: str) -> Path:
    return (
        checkpoints_dir(*parts)
        if on_vsc()
        else checked_child(work_dir(claim=True), "models", *parts)
    )


def _under(root: Path, *parts: str) -> Path:
    return root.joinpath(*parts) if root == REPO_ROOT else root.joinpath(PROJECT_NAME, *parts)


def _asset(*parts: str) -> Path:
    root = project_root()
    return _contained(root, *(() if root == REPO_ROOT else (PROJECT_NAME,)), *parts)


def outputs_dir(experiment: str | None = None) -> Path:
    """Compact DATA reports/logs; retained numerical results use results_dir()."""
    root = _under(data_root(), "output") if on_vsc() else REPO_ROOT / "output"
    reject_links(root)
    return _contained(root, *_relative_parts(experiment)) if experiment is not None else root


def results_dir(*parts: str, experiment: str | None = None) -> Path:
    prefix = _relative_parts(experiment) if experiment is not None else ()
    return _asset("output", *prefix, "results", *parts)


def logs_dir(experiment: str | None = None) -> Path:
    return outputs_dir(experiment) / "logs"


def manifests_dir(experiment: str | None = None) -> Path:
    return outputs_dir(experiment) / "manifests"


def figures_dir(notebook: str | None = None) -> Path:
    """Mirror the relative notebook parent, then figures/<stem>; flat notebooks also work."""
    if notebook is None:
        return outputs_dir() / "figures"
    *parents, stem = _relative_parts(notebook)
    return _contained(outputs_dir(), *parents, "figures", stem)


def captions_path() -> Path:
    return outputs_dir() / "CAPTIONS.md"


def all_results_path() -> Path:
    return outputs_dir() / "All_Results.md"


def raw_dir(*parts: str) -> Path:
    return _asset("data", "raw", *parts)


def processed_dir(*parts: str) -> Path:
    return _asset("data", "processed", *parts)


def checkpoints_dir(*parts: str) -> Path:
    return _asset("checkpoints", *parts)


def runtimes_dir(*parts: str) -> Path:
    """Versioned PROJECT SIF images containing dependencies, outside Git."""
    return _asset("runtimes", *parts)


def cache_dir(*parts: str) -> Path:
    """Reusable caches; temporary caches belong in workspace_dir()."""
    return (
        _asset("cache", *parts)
        if on_vsc()
        else checked_child(work_dir(claim=True), "cache", *parts)
    )


def workspace_dir(run_id: str) -> Path:
    root = _under(scratch_root()) if on_vsc() else checked_child(work_dir(claim=True), "scratch")
    return _contained(root, *_relative_parts(run_id))


def data_search_paths(*parts: str) -> list[Path]:
    staged = _asset("data", *parts)
    local = _contained(REPO_ROOT, "data", *parts)
    # A stale DATA copy must not silently substitute for authoritative PROJECT inputs.
    return [staged] if on_vsc() or staged == local else [local, staged]


def find_input(*parts: str) -> Path | None:
    return next((p for p in data_search_paths(*parts) if p.exists()), None)


def config_path(name: str) -> Path:
    return _contained(REPO_ROOT, "config", *_relative_parts(name.removesuffix(".yaml") + ".yaml"))


def notebooks_dir() -> Path:
    return REPO_ROOT / "notebooks"


def library_dir(name: str = "vsc-library") -> Path:
    if name not in {"vsc-library", "tfm-library", "dm-library"}:
        raise ValueError(f"Unknown library mountpoint: {name}")
    return REPO_ROOT / name


def repo_dir_on_cluster() -> Path:
    return _under(data_root())


def ensure(path: Path) -> Path:
    (path.parent if path.suffix else path).mkdir(parents=True, exist_ok=True)
    return path


def resolve_writable(preferred: Path) -> Path:
    """Probe the destination; fail rather than redirect large writes into DATA."""
    preferred.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryFile(dir=preferred) as probe:
        probe.write(b"ok")
        probe.flush()
    return preferred


def describe() -> dict[str, str]:
    return {
        "project": PROJECT_NAME,
        "on_vsc": str(on_vsc()),
        "repo_root": str(REPO_ROOT),
        **{
            f.__name__: str(f())
            for f in (
                project_root,
                execution_root,
                data_root,
                scratch_root,
                outputs_dir,
                results_dir,
                runtimes_dir,
            )
        },
    }
