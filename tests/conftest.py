"""Run offline tests with isolated storage, source imports and headless figures."""

from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

# Fresh clones should not require an editable install to test source imports.
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


@pytest.fixture(autouse=True)
def _headless_matplotlib() -> None:
    """Force the Agg backend. A compute node has no display, and the default backend either
    fails there or opens a window that blocks the run."""
    import matplotlib

    matplotlib.use("Agg", force=True)


@pytest.fixture
def workstation(tmp_path, monkeypatch):
    """Keep simulated owners separate from the real workstation and enclosing test run."""
    from src.utils import paths

    repo = tmp_path / "source"
    repo.mkdir()
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(paths, "REPO_ROOT", repo)
    monkeypatch.setattr(paths, "WORK_NAME", "Study")
    monkeypatch.delenv("PROJECT_RUN_DIR", raising=False)
    monkeypatch.delenv("PROJECT_WORK_DIR", raising=False)
    monkeypatch.delenv("UV_CACHE_DIR", raising=False)
    return tmp_path / "Project Work"


@pytest.fixture
def git_scratch(tmp_path):
    """Make only the disposable Git fixtures removable by pytest on Windows."""
    yield tmp_path
    if os.name != "nt":
        return

    # Git sets the Windows read-only attribute on objects. pytest silently skips
    # those files during cleanup. Never change a link, junction or shared inode.
    for folder, dirs, files in os.walk(tmp_path):
        root = Path(folder)
        dirs[:] = [
            d
            for d in dirs
            if not (root / d).lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ]
        if ".git" not in root.parts:
            continue
        for name in files:
            path = root / name
            info = path.lstat()
            if (
                info.st_nlink == 1
                and not info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
                and info.st_file_attributes & stat.FILE_ATTRIBUTE_READONLY
            ):
                path.chmod(stat.S_IWRITE)


@pytest.fixture
def isolated_output(tmp_path, monkeypatch):
    """Exercise DATA/PROJECT/SCRATCH branches without touching real cluster storage."""
    from src.utils import paths

    monkeypatch.setenv("VSC_DATA", str(tmp_path / "vsc_data"))
    monkeypatch.setenv(paths.STAGING_ENV_VARS[0], str(tmp_path / "staging"))
    monkeypatch.setenv("VSC_SCRATCH", str(tmp_path / "scratch"))
    return tmp_path


@pytest.fixture(autouse=True)
def isolated_storage_environment(monkeypatch):
    # Tests on VSC must never inherit real asset roots from the submission environment.
    from src.utils import paths

    for key in (
        *paths.PROJECT_ENV_VARS,
        *paths.EXECUTION_ENV_VARS,
        *paths.STAGING_ENV_VARS,
        "SLURM_CLUSTER_NAME",
        "VSC_DATA",
        "VSC_HOME",
        "VSC_SCRATCH",
        "VSC_SCRATCH_NODE",
        "VSC_SCRATCH_GPFS1",
        "VSC_SCRATCH_LUSTRE1",
    ):
        monkeypatch.delenv(key, raising=False)
