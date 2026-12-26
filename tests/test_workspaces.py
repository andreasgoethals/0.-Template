"""The local project marker is shared with the optional Windows launchers."""

import hashlib
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from src.utils import clean_run, dev, paths, workspaces


def nested(home, repo):
    key = hashlib.sha256(os.path.normcase(str(repo)).encode()).hexdigest()[:12]
    return home / "checkouts" / key


def register(project, repo):
    project.mkdir(parents=True, exist_ok=True)
    (project / ".project-root").write_text(str(repo) + "\n", encoding="utf-8")


def test_nested_sources_get_only_their_own_environment(workstation, monkeypatch):
    main = paths.REPO_ROOT
    parent = paths.work_dir(claim=True)
    assert parent == workstation / "Study"
    primary = dev.environment()
    routes = []
    for name in ("run-one", "run-two"):
        repo = parent / "agents" / "codex" / name / "scratch" / "same name"
        repo.mkdir(parents=True)
        monkeypatch.setattr(paths, "REPO_ROOT", repo)
        child = nested(parent, repo)
        assert paths.work_dir() == child
        assert not child.exists()
        env = dev.environment()
        routes.append(env)
        assert Path((child / ".project-root").read_text("utf-8").strip()) == repo
        assert env["UV_LINK_MODE"] == "copy"
        assert env["UV_CACHE_DIR"] == primary["UV_CACHE_DIR"]
        assert not (child / ".venv").exists()
        for key in dev.WORK_PATHS:
            assert Path(env[key]).is_relative_to(child)
            assert env[key] != primary[key]
        monkeypatch.setenv("PROJECT_WORK_DIR", str(child))
        assert paths.work_dir() == child
        monkeypatch.delenv("PROJECT_WORK_DIR")
    assert routes[0]["UV_PROJECT_ENVIRONMENT"] != routes[1]["UV_PROJECT_ENVIRONMENT"]
    assert Path((parent / ".project-root").read_text("utf-8").strip()) == main
    assert list(workstation.iterdir()) == [parent]


@pytest.mark.parametrize("linked", [True, False])
def test_additional_git_checkouts(workstation, git_scratch, monkeypatch, linked):
    main = paths.REPO_ROOT
    other = git_scratch / "more"

    def git(repo, *args):
        subprocess.run(
            ["git", "-C", str(repo), "-c", "core.longpaths=true", *args],
            check=True,
            stdout=subprocess.PIPE,
        )

    git(main, "init", "-b", "main")
    git(main, "remote", "add", "origin", "https://example.invalid/study")
    git(
        main,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=t@example.invalid",
        "commit",
        "--allow-empty",
        "-m",
        "initial",
    )
    if linked:
        git(main, "worktree", "add", "--detach", str(other))
    else:
        other.mkdir()
        git(other, "init", "-b", "main")
        git(other, "remote", "add", "origin", "https://example.invalid/study")
    monkeypatch.setattr(paths, "REPO_ROOT", other)
    if linked:
        with pytest.raises(ValueError, match="main checkout"):
            paths.work_dir(claim=True)
    register(workstation / "Study", main)
    expected = nested(workstation / "Study", other)
    assert paths.work_dir(claim=True) == expected
    assert not (workstation / other.name).exists()
    if not linked:
        git(other, "remote", "set-url", "origin", "https://example.invalid/unrelated")
        with pytest.raises(ValueError, match="another checkout"):
            paths.work_dir()


def test_refuse_competing_and_unmanaged_owners(workstation, monkeypatch):
    parent = paths.work_dir(claim=True)
    source = parent / "agents" / "other" / "test" / "copy"
    source.mkdir(parents=True)
    monkeypatch.setattr(paths, "REPO_ROOT", source)
    child = nested(parent, source)
    for wrong in (parent, workstation / "copy", parent / "other", child.parent / "wrong"):
        monkeypatch.setenv("PROJECT_WORK_DIR", str(wrong))
        with pytest.raises(ValueError):
            paths.work_dir(claim=True)
        assert not child.exists()
    monkeypatch.delenv("PROJECT_WORK_DIR")
    register(workstation / "copy", source)
    with pytest.raises(ValueError, match="top-level"):
        paths.work_dir(claim=True)
    assert not child.exists()


def test_refuse_duplicate_registration_under_an_unrelated_name(workstation):
    register(workstation / "different name", paths.REPO_ROOT)
    with pytest.raises(ValueError, match="top-level"):
        dev.environment()
    assert not (workstation / "Study").exists()


@pytest.mark.parametrize("problem", ["absent", "stale", "foreign", "unmanaged", "shared"])
def test_verify_both_registrations(workstation, monkeypatch, problem):
    primary = paths.REPO_ROOT
    parent = workstation / "Study"
    repo = parent / "agents" / "claude" / "checkout"
    repo.mkdir(parents=True)
    monkeypatch.setattr(paths, "REPO_ROOT", repo)
    child = nested(parent, repo)
    if problem != "absent":
        register(parent, primary / "missing" if problem == "stale" else primary)
    if problem == "foreign":
        register(child, primary)
    if problem == "unmanaged":
        child.mkdir(parents=True)
        (child / "unknown").touch()
    if problem == "shared":
        (parent / "alias").hardlink_to(parent / ".project-root")
    with pytest.raises(ValueError):
        dev.environment()
    assert not (child / "temp").exists()


def test_simultaneous_nested_first_use(workstation, monkeypatch):
    parent = paths.work_dir(claim=True)
    repo = parent / "sources" / "copy"
    repo.mkdir(parents=True)
    monkeypatch.setattr(paths, "REPO_ROOT", repo)
    ready = Barrier(4)

    def start(_):
        ready.wait(timeout=15)
        with paths.temporary_workspace("codex") as scratch:
            (scratch / "owned").touch()
            env = dev.environment()
            ready.wait(timeout=15)
            return scratch, Path(env["PROJECT_WORK_DIR"])

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(start, range(4)))
    assert len({scratch for scratch, _ in results}) == 4
    for scratch, owner in results:
        assert owner == nested(parent, repo)
        assert scratch.parent.parent == owner / "agents/codex"
        assert not scratch.parent.exists()


def test_different_owners_cannot_both_claim_one_project(workstation):
    rivals = [paths.REPO_ROOT, workstation.parent / "other"]
    rivals[1].mkdir()
    ready = Barrier(2)

    def claim(repo):
        ready.wait(timeout=15)
        try:
            workspaces.for_checkout(repo, "Study", claim=True)
        except ValueError as exc:
            assert "another checkout" in str(exc)
            return None
        return repo

    with ThreadPoolExecutor(max_workers=2) as pool:
        winners = list(filter(None, pool.map(claim, rivals)))
    assert winners == [workspaces.registered_owner(workstation / "Study")]


def test_cleanup_stops_only_at_a_verified_registration(workstation, monkeypatch):
    project = paths.work_dir(claim=True)
    repo = project / "sources" / "copy"
    repo.mkdir(parents=True)
    monkeypatch.setattr(paths, "REPO_ROOT", repo)
    work = paths.work_dir(claim=True)
    target = work / "temp" / "outputs"
    target.mkdir(parents=True)
    evidence = target / "keep"
    evidence.touch()
    monkeypatch.setattr(clean_run, "roots", lambda **kwargs: [target])
    assert clean_run.inventory(target) == [evidence]
    register(target.parent, repo)
    with pytest.raises(ValueError, match="another checkout"):
        clean_run.inventory(target)
    assert evidence.is_file()


def test_first_use_while_a_missing_parent_appears(tmp_path, monkeypatch):
    """A missing parent can appear while Windows is normalizing a missing leaf."""
    parent = tmp_path / "new"
    marker = parent / ".project-root"
    original = Path.lstat

    def inspect(path, *args, **kwargs):
        if path == marker:
            parent.mkdir(exist_ok=True)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "lstat", inspect)
    assert paths.checked_child(parent, ".project-root") == marker
    assert parent.is_dir() and not marker.exists()


def test_selected_recovery_and_empty_failure(workstation, capsys):
    with pytest.raises(RuntimeError), paths.temporary_workspace("gemini") as scratch:
        (scratch / "discard").touch()
        recovery = scratch.parent / "recovery"
        recovery.mkdir()
        (recovery / "log").write_text("failure")
        raise RuntimeError("deliberate")
    assert not scratch.exists()
    assert (recovery / "log").read_text() == "failure"
    assert str(recovery) in capsys.readouterr().err
    with pytest.raises(RuntimeError), paths.temporary_workspace("gemini") as empty:
        raise RuntimeError("no evidence")
    assert not empty.parent.exists()
    assert (recovery / "log").is_file()


def test_owner_change_preserves_scratch(workstation, capsys):
    with paths.temporary_workspace("claude") as run:
        (run / "keep").touch()
        register(workstation / "Study", workstation / "other")
    assert "Cleanup deferred" in capsys.readouterr().err
    assert (run / "keep").is_file()


def test_managed_run_keeps_child_temp_out_of_shared_folders(workstation, monkeypatch):
    with paths.temporary_workspace("codex") as scratch:
        monkeypatch.setenv("PROJECT_RUN_DIR", str(scratch))
        env = dev.environment()
        assert all(Path(env[key]) == scratch for key in ("TEMP", "TMP", "TMPDIR"))
        build = Path(env["PAPER_BUILD_DIR"])
        assert build == scratch / "build/paper"
        build.mkdir(parents=True)
        (build / "main.aux").touch()
        assert env["UV_LINK_MODE"] == "copy"
        (Path(env["TEMP"]) / "child.tmp").touch()
        for invalid in (scratch.parent, workstation / "other", scratch / "missing"):
            monkeypatch.setenv("PROJECT_RUN_DIR", str(invalid))
            with pytest.raises(ValueError, match="PROJECT_RUN_DIR"):
                dev.environment()
    assert not scratch.parent.exists()
    assert not build.exists()
    monkeypatch.setenv("PROJECT_RUN_DIR", str(scratch))
    with pytest.raises(ValueError, match="PROJECT_RUN_DIR"):
        dev.environment()
