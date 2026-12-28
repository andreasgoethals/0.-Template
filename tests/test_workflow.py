"""Exercise the local boundaries with no real assets or credentials."""

import hashlib
import os
import subprocess
from pathlib import Path

import pytest

from src.data.loaders import raw_input
from src.utils import clean_run, config, dev, paths
from src.utils.credentials import require_secret


@pytest.mark.parametrize("missing", [None, "", " \t "])
def test_secret_is_read_only_when_needed(monkeypatch, capsys, caplog, missing):
    name = "SYNTHETIC_API_KEY"
    value = " fictional value "
    monkeypatch.setenv(name, value)
    assert require_secret(name) == value
    if missing is None:
        monkeypatch.delenv(name)
    else:
        monkeypatch.setenv(name, missing)
    with pytest.raises(RuntimeError, match=name) as error:
        require_secret(name)
    assert "fictional" not in str(error.value)
    with pytest.raises(ValueError) as invalid:
        require_secret(value)
    assert "fictional" not in str(invalid.value)
    assert "fictional" not in caplog.text
    assert capsys.readouterr() == ("", "")


def test_input(isolated_output):
    with pytest.raises(FileNotFoundError, match="data/raw"):
        raw_input("test.csv", "bad")
    path = paths.raw_dir("test.csv")
    path.parent.mkdir(parents=True)
    path.write_bytes(b"synthetic")
    with pytest.raises(ValueError):
        raw_input("test.csv", "bad")
    assert raw_input("test.csv", hashlib.sha256(b"synthetic").hexdigest()) == path


@pytest.mark.parametrize("text", ["", "{}", "[]", "123", "null"])
def test_invalid_config(monkeypatch, tmp_path, text):
    monkeypatch.setattr(paths, "REPO_ROOT", tmp_path)
    path = tmp_path / "config" / "settings.yaml"
    path.parent.mkdir()
    path.write_text(text)
    with pytest.raises(ValueError, match="mapping"):
        config.load_config("settings")


def test_config_uses_explicit_name_and_project_fields(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "REPO_ROOT", tmp_path)
    path = tmp_path / "config" / "group" / "settings.yaml"
    path.parent.mkdir(parents=True)
    path.write_text("labels: [red, blue]\noptions: {enabled: true}\n")
    expected = {"labels": ["red", "blue"], "options": {"enabled": True}}
    assert config.load_config("group/settings") == expected
    assert config.load_config("group/settings.yaml") == expected
    with pytest.raises(FileNotFoundError):
        config.load_config("absent")
    with pytest.raises(TypeError):
        config.load_config()


def test_default_and_foreign_paths(monkeypatch, tmp_path, workstation):
    monkeypatch.delenv("PROJECT_WORK_DIR", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(paths, "WORK_NAME", "Study [1]")
    monkeypatch.chdir(tmp_path)
    assert paths.work_dir() == tmp_path / "Project Work/Study [1]"
    for value in (
        str(paths.REPO_ROOT),
        str(paths.REPO_ROOT / "build"),
        "relative",
        "../other",
        "/c/Users/name" if os.name == "nt" else r"C:\Users\name",
    ):
        monkeypatch.setenv("PROJECT_WORK_DIR", value)
        with pytest.raises(ValueError):
            paths.work_dir()
    with pytest.raises(ValueError):
        paths.results_dir("../outside")


@pytest.mark.parametrize("initializer", [True, False])
def test_local_checks_use_lock_and_stop_on_failure(tmp_path, monkeypatch, initializer):
    monkeypatch.setattr(paths, "REPO_ROOT", tmp_path)
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "study"\n', encoding="utf-8")
    if initializer:
        (tmp_path / "_template").mkdir()
    calls = []
    env = {"PROJECT_WORK_DIR": "external", "TEMP": str(tmp_path)}
    monkeypatch.setattr(dev, "environment", lambda: env)

    status = 0

    def invoke(args, **kwargs):
        assert kwargs["cwd"] == tmp_path
        assert kwargs["env"]["PROJECT_WORK_DIR"] == "external"
        assert Path(kwargs["env"]["PYTEST_DEBUG_TEMPROOT"]).parent == tmp_path
        assert args[:7] == ["uv", "run", "--locked", "--extra", "dev", "python", "-m"]
        calls.append(args[7:])
        return status

    monkeypatch.setattr(dev.subprocess, "call", invoke)
    with pytest.raises(SystemExit, match="Missing uv.lock"):
        dev.main(["check"])
    (tmp_path / "uv.lock").touch()
    with pytest.raises(SystemExit, match="no arguments"):
        dev.main(["check", "--fix"])
    assert calls == []
    assert dev.main(["check"]) == 0
    sources = ["src", "scripts", "tests"] + (["_template"] if initializer else [])
    assert calls == [
        ["pytest", "-q"],
        ["ruff", "check", "."],
        ["ruff", "format", "--check", *sources],
    ]
    calls.clear()
    status = 3
    assert dev.main(["check"]) == 3
    assert calls == [["pytest", "-q"]]


def test_claim_and_routing(tmp_path, monkeypatch, workstation):
    root = tmp_path / "Development & tests [1]"
    monkeypatch.setenv("PROJECT_WORK_DIR", str(root))
    env = dev.environment()
    assert env["UV_LINK_MODE"] == "copy"
    assert Path(env["UV_PROJECT_ENVIRONMENT"]) == root / ".venv"
    assert all(
        Path(env[key]).is_relative_to(root)
        for key in [
            "TMP",
            "RUFF_CACHE_DIR",
            "MYPY_CACHE_DIR",
            "COVERAGE_FILE",
            "PYTHONPYCACHEPREFIX",
            "HF_HUB_CACHE",
            "HF_XET_CACHE",
        ]
    )
    assert paths.models_dir() == root / "models"
    assert paths.cache_dir() == root / "cache"
    assert paths.new_workspace("codex") != paths.new_workspace("codex")
    assert not any(
        p.is_symlink() or getattr(p, "is_junction", lambda: False)() for p in root.rglob("*")
    )
    monkeypatch.setattr(paths, "REPO_ROOT", tmp_path / "second checkout")
    with pytest.raises(ValueError, match="another (checkout|project)"):
        paths.work_dir(claim=True)


def test_git_exceptions_and_tracked_files(git_scratch, monkeypatch):
    tmp_path = git_scratch
    monkeypatch.setenv("GIT_CONFIG_COUNT", "0")
    # Global Git exclusions must not hide gaps in a fresh clone.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")

    def git(*args):
        command = ["git", "-c", f"core.excludesFile={os.devnull}", *args]
        return subprocess.run(command, cwd=tmp_path, capture_output=True, text=True)

    assert git("init").returncode == 0
    (tmp_path / ".gitignore").write_bytes((paths.REPO_ROOT / ".gitignore").read_bytes())
    for name in (
        "data/raw/test.csv",
        "output/private.md",
        "output/group/figures/report/01_line.pdf",
        "output/group/figures/report/01_line.png",
        "notebooks/group/.ipynb_checkpoints/report-checkpoint.ipynb",
        "notebooks/group/report.png",
        "notebooks/report.pdf",
        "notebooks/group/chart.svg",
        "output/group/results/x.npz",
        "output/group/logs/run.md",
        "checkpoints/test.bin",
        "models/download",
        "sub/.env",
        ".env",
        ".env.local",
        "config/dev.env",
        ".envrc.local",
        ".netrc",
        ".git-credentials",
        "config/.aws/credentials",
        ".kaggle/kaggle.json",
        "id_ed25519",
        "client_secret_test.json",
        "service-account-test.json",
        ".secrets/key.txt",
        "secrets/key.txt",
        "credentials.json",
        "config/dev.credentials.json",
        "config/dev.credentials.yml",
        "config/secrets.toml",
        "config/secrets.txt",
        "config/dev.secrets.yaml",
        "settings.local.yml",
        "config/service.token",
        "config/private.pem",
        "output/.env.example",
        "docs/unlisted/notes.md",
        "docs/HISTORY.md",
        "docs/any-file.yaml",
        "AGENTS.md",
        "CLAUDE.md",
        "GEMINI.md",
        "gemini.md",
        ".gemini/settings.json",
        "agents.md",
        "claude.md",
        "TEMPLATE.md",
        "VSC.md",
        "history.md",
        ".claude/settings.json",
        ".github/copilot-instructions.md",
    ):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
        assert git("check-ignore", "-q", name).returncode == 0
    for name in (
        "output/All_Results.md",
        "output/CAPTIONS.md",
        "notebooks/group/report.ipynb",
        "uv.lock",
        "documentation/README.md",
        ".env.example",
        ".env.sample",
        "config/dev.env.template",
        "config/credentials.example.json",
        "config/secrets.example.yaml",
        "src/utils/credentials.py",
    ):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
        assert git("check-ignore", "-q", name).returncode == 1
        assert git("add", name).returncode == 0
        assert git("ls-files", "--error-unmatch", name).returncode == 0
    with (tmp_path / ".gitignore").open("a") as stream:
        stream.write("\nuv.lock\n")
    assert git("check-ignore", "--no-index", "-q", "uv.lock").returncode == 0
    assert git("ls-files", "--error-unmatch", "uv.lock").returncode == 0


def test_cleanup_stale_review_and_evidence(isolated_output):
    root = paths.outputs_dir()
    root.mkdir(parents=True)
    victim = root / "review"
    victim.write_bytes(b"old")
    token = clean_run.review(root)
    victim.write_bytes(b"new")
    with pytest.raises(ValueError):
        clean_run.wipe(root, approved=token)
    assert victim.exists()
    paths.all_results_path().touch()
    paths.captions_path().touch()
    clean_run.wipe(root, approved=clean_run.review(root))
    assert paths.all_results_path().exists() and paths.captions_path().exists()


def test_foreign_work_is_not_cleanup_storage(isolated_output, monkeypatch):
    parent = isolated_output / "other"
    parent.mkdir()
    (parent / ".project-root").write_text(str(isolated_output / "foreign"))
    monkeypatch.setenv(paths.PROJECT_ENV_VARS[0], str(parent))
    with pytest.raises(ValueError, match="another checkout"):
        clean_run.review(paths.results_dir().parent)


def test_duplicate_yaml_keys(tmp_path, monkeypatch):
    path = tmp_path / "test.yaml"
    path.write_text("options:\n  size: 9\n  size: 3\n")
    monkeypatch.setattr(config, "config_path", lambda name: path)
    with pytest.raises(ValueError, match="Duplicate"):
        config.load_config("settings")
