"""Real local Git fixtures verify pin isolation; no remote network is used."""

import os
import subprocess

import pytest

from src.utils import update_library


def git(root, *args):
    result = subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


@pytest.fixture
def library_pair(git_scratch, monkeypatch):
    # Append to the caller's Git settings. Restoring an empty inherited value
    # can remove it on Windows and break later Git subprocesses in this suite.
    start = int(os.environ.get("GIT_CONFIG_COUNT", "0"))
    settings = [("protocol.file.allow", "always"), ("core.longpaths", "true")]
    for index, (key, value) in enumerate(settings, start):
        monkeypatch.setenv(f"GIT_CONFIG_KEY_{index}", key)
        monkeypatch.setenv(f"GIT_CONFIG_VALUE_{index}", value)
    monkeypatch.setenv("GIT_CONFIG_COUNT", str(start + len(settings)))
    upstream = git_scratch / "upstream"
    parent = git_scratch / "consumer"
    for root in (upstream, parent):
        root.mkdir()
        git(root, "init", "-b", "main")
        git(root, "config", "user.name", "Fixture")
        git(root, "config", "user.email", "fixture@example.invalid")
    (upstream / "reference.md").write_text("first revision")
    git(upstream, "add", "reference.md")
    git(upstream, "commit", "-m", "Initial reference")
    # file:// uses Git's transfer protocol instead of hardlinking the fixture objects.
    git(parent, "submodule", "add", upstream.as_uri(), "vsc-library")
    git(parent, "commit", "-am", "Register reference")
    (upstream / "reference.md").write_text("second revision")
    git(upstream, "commit", "-am", "Update reference")
    monkeypatch.setattr(update_library, "REPO_ROOT", parent)
    monkeypatch.setattr(update_library, "SUBMODULE", "vsc-library")
    return parent, upstream


def test_pin_commit_preserves_unrelated_staged_work(library_pair):
    parent, upstream = library_pair
    (parent / "unrelated.txt").write_text("owner's pending change")
    git(parent, "add", "unrelated.txt")
    assert update_library.main(["--update", "--commit"]) == 0
    assert git(parent, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD") == "vsc-library"
    assert git(parent, "diff", "--cached", "--name-only") == "unrelated.txt"
    assert git(parent / "vsc-library", "rev-parse", "HEAD") == git(upstream, "rev-parse", "HEAD")


def test_dirty_library_is_preserved(library_pair):
    parent, _ = library_pair
    library = parent / "vsc-library"
    before = git(library, "rev-parse", "HEAD")
    (library / "reference.md").write_text("uncommitted local edit")
    with pytest.raises(RuntimeError, match="preserve its local changes"):
        update_library.main(["--update"])
    assert git(library, "rev-parse", "HEAD") == before
    assert (library / "reference.md").read_text() == "uncommitted local edit"


def test_uninitialized_library_gets_initialization_advice(library_pair, capsys):
    parent, _ = library_pair
    git(parent, "submodule", "deinit", "vsc-library")
    assert update_library.main(["--update"]) == 1
    assert "git submodule update --init -- vsc-library" in capsys.readouterr().out
