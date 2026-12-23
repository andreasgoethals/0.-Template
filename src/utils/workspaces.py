"""Physical work directories for a main checkout and its independent local checkouts."""

from __future__ import annotations

import hashlib
import os
import stat
import subprocess
import time
from pathlib import Path


def reject_links(path: Path) -> None:
    """Inspect components without following redirects, even while a parent is being created."""
    if ".." in path.parts:
        raise ValueError("Refusing path traversal.")
    for item in (*reversed(path.parents), path):
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or (
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ValueError(f"Refusing linked path: {item}")


def registered_owner(directory: Path) -> Path | None:
    """Read the workstation's exclusive, one-line checkout registration."""
    marker = directory / ".project-root"
    reject_links(marker)
    try:
        info = marker.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError(f"Unsafe owner marker: {marker}")
    # An exclusive creator can be between open('x') and close on first use.
    for _ in range(25):
        value = marker.read_text("utf-8").strip()
        if value:
            owner = Path(value)
            if owner.is_absolute() and ".." not in owner.parts and len(value.splitlines()) == 1:
                return owner
            break
        time.sleep(0.01)
    raise ValueError(f"Invalid owner marker: {marker}")


def _git(repo: Path, *args: str) -> str:
    """Inspect only this checkout's Git metadata. Never fetch or expose remote URLs."""
    result = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, encoding="utf-8", timeout=10
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def _main_checkout(repo: Path) -> Path | None:
    if not (repo / ".git").is_file():
        return None
    common = Path(_git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    if not common.is_absolute() or common.name != ".git" or not common.is_dir():
        raise ValueError("Cannot verify the main checkout of this worktree.")
    reject_links(common)
    return common.parent


def _same_origin(main: Path, repo: Path) -> bool:
    if not (main / ".git").is_dir() or not (repo / ".git").is_dir():
        return False
    args = ("config", "--local", "--no-includes", "--get", "remote.origin.url")
    origin = _git(main, *args)
    return bool(origin) and origin == _git(repo, *args)


def _validate_root(root: Path, repo: Path) -> None:
    if (
        not root.is_absolute()
        or ".." in root.parts
        or root.is_relative_to(repo)
        or repo.is_relative_to(root)
        or root == Path.home() / "Project Work"
        or any(p.casefold() == "_shared" for p in root.parts)
    ):
        raise ValueError("Choose an absolute, separate project work directory.")
    reject_links(root)
    if any(os.path.lexists(p / ".git") for p in (root, *root.parents)):
        raise ValueError("Do not nest work inside a repository.")


def ancestors(path: Path):
    """Include the user's home, or the filesystem root for external volumes."""
    for parent in path.parents:
        yield parent
        if parent == Path.home():
            break


def _checkout_dir(project: Path, repo: Path) -> Path:
    # Match the Windows launcher, including Windows case folding.
    key = hashlib.sha256(os.path.normcase(str(repo)).encode()).hexdigest()[:12]
    return project / "checkouts" / key


def _check_registrations(base: Path, project: Path, repo: Path, owner: Path | None) -> None:
    """A second registration can have any name, including a previous checkout name."""
    reject_links(base)
    if not base.is_dir():
        return
    for candidate in base.iterdir():
        if candidate == project or candidate.name.startswith("_") or not candidate.is_dir():
            continue
        try:
            existing = registered_owner(candidate)
        except (OSError, ValueError):
            # Unrelated malformed registrations cannot confer ownership.
            continue
        if existing is not None and existing in (repo, owner):
            raise ValueError("This checkout already has a separate top-level registration.")


def _location(repo: Path, name: str) -> Path:
    base = Path.home() / "Project Work"
    default = base / ("Template" if name.startswith("{") else name)
    configured = os.environ.get("PROJECT_WORK_DIR")
    override = Path(configured).expanduser() if configured else None
    if override is not None:
        _validate_root(override, repo)

    # A disposable source tree inside a registered project belongs to that project.
    inside = repo.is_relative_to(base)
    main = _main_checkout(repo)
    project = default
    if inside or (main is not None and main.is_relative_to(base)):
        parts = (repo if inside else main).relative_to(base).parts
        if len(parts) < 2 or parts[0].startswith("_"):
            raise ValueError("Use a registered project for a disposable checkout.")
        project = base / parts[0]
    elif override is not None and not override.is_relative_to(base):
        # A custom external project root is chosen once. A child may pass its exact route.
        custom = override.parent.parent if override.parent.name == "checkouts" else override
        if custom != default and registered_owner(default) is not None:
            raise ValueError("This project already has a registered work directory.")
        project = custom

    owner = registered_owner(project)
    _check_registrations(base, project, repo, owner)
    if inside or main is not None or (owner is not None and owner != repo):
        if owner is None or owner == repo or not owner.is_dir():
            raise ValueError("Register the main checkout before using another checkout.")
        reject_links(owner)
        _validate_root(project, owner)
        if (
            main is not None
            and owner != main
            and not (
                main.is_relative_to(project)
                and registered_owner(_checkout_dir(project, main)) == main
            )
        ):
            raise ValueError("Worktree belongs to another project.")
        if not inside and main is None and not _same_origin(owner, repo):
            raise ValueError("Work directory belongs to another checkout.")
        root = _checkout_dir(project, repo)
        if os.path.lexists(root.parent / ".project-root"):
            raise ValueError("The checkouts directory cannot have its own owner.")
    else:
        root = project
    if override is not None and override != root:
        raise ValueError(f"PROJECT_WORK_DIR must match this checkout's work directory: {root}")
    _validate_root(root, repo)
    if any(os.path.lexists(p / ".project-root") for p in ancestors(project)):
        raise ValueError("Do not nest work inside another project.")
    return root


def for_checkout(repo: Path, name: str, *, claim: bool) -> Path:
    """Return a verified location. Create a registration only when explicitly requested."""
    root = _location(repo, name)
    # List before checking the marker. A racing creator always writes its marker first.
    occupied = root.exists() and any(root.iterdir())
    owner = registered_owner(root)
    if owner is None and occupied:
        raise ValueError("Refusing to claim nonempty unmanaged work directory.")
    if owner is None and claim:
        root.mkdir(parents=True, exist_ok=True)
        reject_links(root)
        marker = root / ".project-root"
        try:
            with marker.open("x", encoding="utf-8") as handle:
                handle.write(str(repo) + "\n")
        except FileExistsError:
            pass  # A concurrent caller won. Check the completed registration below.
        owner = registered_owner(root)
    if (claim or owner is not None) and owner != repo:
        raise ValueError("Work directory belongs to another checkout.")
    return root
