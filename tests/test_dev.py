"""The local launcher must work with plain Python and uv, including on shared workstations."""

import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from src.utils import dev, paths


@pytest.fixture
def study(tmp_path, monkeypatch):
    # Keep the actual checkout identity for the owner marker enclosing pytest's temporary tree.
    root = tmp_path / "Study with spaces"
    monkeypatch.setenv("PROJECT_WORK_DIR", str(root))
    monkeypatch.delenv("UV_CACHE_DIR", raising=False)
    return root


def test_preview_is_inert_and_does_not_dump_the_environment(study, monkeypatch, capsys):
    monkeypatch.setenv("HF_TOKEN", "test-token")
    monkeypatch.setenv("HF_TOKEN_PATH", "private-file")
    assert dev.main(["paths"]) == 0
    data = capsys.readouterr().out
    assert "test-token" not in data and "private-file" not in data
    report = json.loads(data)
    assert Path(report["PROJECT_WORK_DIR"]) == study
    assert Path(report["UV_PROJECT_ENVIRONMENT"]) == study / ".venv"
    assert Path(report["UV_CACHE_DIR"]) == Path.home() / "Project Work/_Shared/Package Cache/uv"
    assert not study.exists()


def test_shared_packages_do_not_share_environments_or_authentication(study, monkeypatch):
    cache = Path.home() / "Project Work/_Shared/Custom Cache/uv"
    monkeypatch.setenv("UV_CACHE_DIR", str(cache))
    monkeypatch.delenv("HF_HOME", raising=False)
    monkeypatch.delenv("HF_TOKEN_PATH", raising=False)
    a = dev.environment()
    assert "HF_HOME" not in a and "HF_TOKEN_PATH" not in a
    monkeypatch.setenv("HF_HOME", "user-auth")
    monkeypatch.setenv("HF_TOKEN_PATH", "user-auth/token")
    monkeypatch.setenv("PROJECT_WORK_DIR", str(study.parent / "Other"))
    b = dev.environment()
    assert b["HF_HOME"] == "user-auth" and b["HF_TOKEN_PATH"] == "user-auth/token"
    assert a["UV_CACHE_DIR"] == b["UV_CACHE_DIR"] == str(cache)
    assert a["UV_LINK_MODE"] == b["UV_LINK_MODE"] == "copy"
    for key in ("UV_PROJECT_ENVIRONMENT", "HF_HUB_CACHE", "HF_ASSETS_CACHE", "TORCH_HOME"):
        assert a[key] != b[key]
        assert Path(a[key]).is_relative_to(study)
        assert not Path(a[key]).exists()


def test_ambient_overrides_cannot_bypass_the_project(study, monkeypatch):
    settings = (
        "VIRTUAL_ENV",
        "CONDA_PREFIX",
        "PYTHONHOME",
        "UV_FROZEN",
        "UV_NO_SYNC",
        "UV_NO_PROJECT",
        "UV_NO_CACHE",
        "UV_ACTIVE",
        "UV_ISOLATED",
        "UV_CONFIG_FILE",
        "UV_UPGRADE",
        "UV_PYTHON_INSTALL_DIR",
        "UV_PROJECT",
        "UV_SYSTEM_PYTHON",
    )
    for key in settings:
        monkeypatch.setenv(key, "enabled")
    monkeypatch.setenv("UV_PROJECT_ENVIRONMENT", ".venv")
    monkeypatch.setenv("UV_LINK_MODE", "hardlink")
    env = dev.environment()
    assert not set(settings).intersection(env)
    assert Path(env["UV_PROJECT_ENVIRONMENT"]) == study / ".venv"
    assert env["UV_LINK_MODE"] == "copy"
    assert env["PIP_REQUIRE_VIRTUALENV"] == "true"
    assert env["UV_PYTHON_DOWNLOADS"] == "never"
    assert os.environ["UV_LINK_MODE"] == "hardlink"


def test_reject_unsafe_cache_before_claim(study, monkeypatch):
    for cache in ("relative", study, study / "packages", paths.REPO_ROOT / "cache", study.parent):
        monkeypatch.setenv("UV_CACHE_DIR", str(cache))
        with pytest.raises(ValueError, match="UV_CACHE_DIR"):
            dev.environment()
        assert not study.exists()


@pytest.mark.parametrize("operation", ["run", "sync", "tree", "check"])
def test_missing_lock_fails_before_claim_or_subprocess(tmp_path, study, monkeypatch, operation):
    monkeypatch.setattr(paths, "REPO_ROOT", tmp_path)
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "example"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match="Missing uv.lock"):
        dev.main([operation])
    assert not study.exists()


@pytest.mark.parametrize("operation", ["run", "sync", "tree"])
def test_lock_is_required_even_with_a_child_separator(operation):
    options = [operation, "--offline"]
    assert dev._uv_args(options) == [operation, "--locked", "--offline"]
    locked = [operation, "--offline", "--locked"]
    assert dev._uv_args(locked) == locked
    if operation == "run":
        child = ["--", "python", "tool.py", "--locked", "--directory", "out", "-n"]
        assert dev._uv_args(["run", *child]) == ["run", "--locked", *child]


@pytest.mark.parametrize(
    "option",
    [
        "--frozen",
        "--no-sync",
        "--project=elsewhere",
        "--no-project",
        "--active",
        "--isolated",
        "--link-mode=hardlink",
        "--cache-dir=here",
        "--no-cache",
        "--directory=.",
        "-Celsewhere",
        "--system",
        "--with=another",
        "--script",
        "--upgrade",
        "-U",
        "--upgrade-package=numpy",
        "-Pnumpy",
        "--config-file=other",
    ],
)
def test_routine_operation_refuses_overrides(option):
    with pytest.raises(SystemExit):
        dev._uv_args(["run", option, "python"])


def test_dependency_updates_are_explicit():
    args = ["lock", "--upgrade-package", "numpy"]
    assert dev._uv_args(args) == args


@pytest.mark.parametrize("inherited", [True, False])
def test_refuse_shared_pytest_base_before_launch(study, monkeypatch, inherited):
    args = ["run", "--", "python", "-m", "pytest"]
    if inherited:
        monkeypatch.setenv("PYTEST_ADDOPTS", "--basetemp=shared")
    else:
        args.extend(["--basetemp", "shared"])
    with pytest.raises(SystemExit, match="basetemp"):
        dev._invoke(args, dev.environment())
    assert not list((study / "temp").iterdir())


def test_concurrent_first_use_and_retention(study, monkeypatch, capsys):
    ready = Barrier(2)
    roots = {}

    def simulate(argv, *, env, cwd):
        root = Path(env["PYTEST_DEBUG_TEMPROOT"])
        assert env["UV_LOCKED"] == "true"
        assert root.parent == study / "temp"
        assert "tmp_path_retention_policy=failed" in env["PYTEST_ADDOPTS"]
        assert cwd == paths.REPO_ROOT
        roots[argv[-1]] = root
        wrapper = root / "pytest-of-user"
        wrapper.mkdir()
        if argv[-1] == "failure":
            (wrapper / "evidence").write_text("retained")
        ready.wait(timeout=10)
        return int(argv[-1] == "failure")

    def launch(name):
        ready.wait(timeout=10)
        return dev._invoke(["run", "--locked", name], dev.environment())

    monkeypatch.setattr(subprocess, "call", simulate)
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(launch, ("success", "failure"))) == [0, 1]
    assert len(set(roots.values())) == 2
    assert not roots["success"].exists()
    assert (roots["failure"] / "pytest-of-user/evidence").read_text() == "retained"
    assert str(roots["failure"]) in capsys.readouterr().err
    assert Path((study / ".project-root").read_text("utf-8").strip()) == paths.REPO_ROOT


def test_cleanup_preserves_unknown_content_and_siblings(tmp_path, capsys):
    root = tmp_path / "pytest-job"
    root.mkdir()
    sibling = tmp_path / "another"
    sibling.write_text("active")
    evidence = root / "unexpected"
    evidence.write_text("inspect")
    dev._finish_scratch(root, 0)
    assert str(root) in capsys.readouterr().err
    assert evidence.read_text() == "inspect" and sibling.read_text() == "active"


def test_cleanup_never_enters_a_redirected_run(tmp_path):
    target = tmp_path / "protected"
    target.mkdir()
    child = target / "pytest-of-user"
    child.mkdir()
    redirect = tmp_path / "pytest-job"
    if os.name == "nt":
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(redirect), str(target)],
            check=True,
            capture_output=True,
        )
    else:
        redirect.symlink_to(target, target_is_directory=True)
    try:
        dev._finish_scratch(redirect, 0)
        assert child.is_dir()
    finally:
        if os.name == "nt":
            redirect.rmdir()
        else:
            redirect.unlink()
