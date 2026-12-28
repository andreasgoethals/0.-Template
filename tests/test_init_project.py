"""Exercise new-project initialization without editing the template checkout."""

import importlib.util
import json
import tomllib
from pathlib import Path

import pytest


def token(name):
    return "{" * 2 + name + "}" * 2


@pytest.fixture
def initializer(tmp_path, monkeypatch):
    source = Path(__file__).resolve().parents[1] / "_template" / "init_project.py"
    if not source.is_file():
        pytest.skip("Initializer removed from this initialized project")
    spec = importlib.util.spec_from_file_location("template_initializer", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "REPO_ROOT", tmp_path)
    return module


def test_description_round_trips_toml_json_and_prose(initializer, tmp_path):
    description = 'Quoted "research" at C:\\work\nwith a second line'
    placeholder = token("DESCRIPTION")
    (tmp_path / "pyproject.toml").write_text(f'description = "{placeholder}"\n', encoding="utf-8")
    (tmp_path / "example.ipynb").write_text(
        json.dumps({"cells": [{"source": [placeholder]}]}), encoding="utf-8"
    )
    (tmp_path / "README.md").write_text(placeholder, encoding="utf-8")
    changed, unknown = initializer.substitute({"DESCRIPTION": description}, dry_run=False)
    assert len(changed) == 3 and not unknown
    assert tomllib.loads((tmp_path / "pyproject.toml").read_text())["description"] == description
    assert json.loads((tmp_path / "example.ipynb").read_text())["cells"][0]["source"] == [
        description
    ]
    assert (tmp_path / "README.md").read_text() == description


@pytest.mark.parametrize("dry_run", [False, True])
def test_unknown_token_prevents_partial_initialization(initializer, tmp_path, dry_run):
    known = tmp_path / "a.md"
    unknown = tmp_path / "z.md"
    known.write_text(token("PROJECT_NAME"))
    unknown.write_text(token("UNKNOWN_KEY"))
    before = {path: path.read_bytes() for path in (known, unknown)}
    _, leftovers = initializer.substitute({"PROJECT_NAME": "Example"}, dry_run=dry_run)
    assert leftovers
    assert {path: path.read_bytes() for path in before} == before


def test_valid_dry_run_writes_nothing(initializer, tmp_path):
    path = tmp_path / "README.md"
    path.write_text(token("PROJECT_NAME"))
    before = path.read_bytes()
    changed, leftovers = initializer.substitute({"PROJECT_NAME": "Example"}, dry_run=True)
    assert changed == ["README.md"] and not leftovers
    assert path.read_bytes() == before


def test_custom_submodule_nested_repo_and_environment_are_untouched(initializer, tmp_path):
    (tmp_path / ".gitmodules").write_text(
        '[submodule "reference"]\n\tpath = references/custom-library\n'
        "\turl = https://example.invalid/reference.git\n"
    )
    protected = []
    for name, marker in [
        ("references/custom-library", None),
        ("nested-repository", ".git"),
        ("custom-environment", "pyvenv.cfg"),
    ]:
        folder = tmp_path / name
        folder.mkdir(parents=True)
        if marker:
            (folder / marker).touch()
        path = folder / "README.md"
        path.write_text(token("PROJECT_NAME"))
        protected.append(path)
    (tmp_path / "README.md").write_text(token("PROJECT_NAME"))
    changed, leftovers = initializer.substitute({"PROJECT_NAME": "Example"}, dry_run=False)
    assert changed == ["README.md"] and not leftovers
    assert all(path.read_text() == token("PROJECT_NAME") for path in protected)


def test_invalid_structured_output_prevents_all_writes(initializer, tmp_path):
    readme = tmp_path / "a.md"
    readme.write_text(token("PROJECT_NAME"))
    (tmp_path / "broken.toml").write_text(f'name = "{token("PROJECT_NAME")}"\n[broken')
    with pytest.raises(tomllib.TOMLDecodeError):
        initializer.substitute({"PROJECT_NAME": "Example"}, dry_run=False)
    assert readme.read_text() == token("PROJECT_NAME")


def test_unknown_public_token_is_a_cli_error_even_in_dry_run(initializer, tmp_path):
    doc = tmp_path / "documentation" / "README.md"
    doc.parent.mkdir()
    doc.write_text(token("UNKNOWN_KEY"))
    assert initializer.main(["Example", "--dry-run"]) == 1


def test_private_notes_are_excluded_from_initialization(initializer, tmp_path, capsys):
    public = tmp_path / "documentation" / "README.md"
    public.parent.mkdir()
    public.write_text(token("PROJECT_NAME"))
    notes = []
    for name in [
        "docs/AGENTS.md",
        "docs/arbitrary/notes.md",
        "docs/scratch.py",
        "docs/VSC.md",
        "AGENTS.md",
        "CLAUDE.md",
        "GEMINI.md",
        "history.md",
        ".claude/rules/example.md",
        ".gemini/rules/example.md",
        ".github/copilot-instructions.md",
        ".env.local",
        "config/dev.env",
        ".netrc",
        "id_ed25519",
        ".aws/credentials",
        ".secrets/key.txt",
        "secrets/example.txt",
        "config/credentials.yml",
        "config/secrets.txt",
        "config/dev.secrets.toml",
        "settings.local.json",
        "settings.local.yaml",
    ]:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(token("PROJECT_NAME") + token("PRIVATE_TOKEN"))
        notes.append(path)
    original = {p: p.read_bytes() for p in notes}
    for options in (["--dry-run"], []):
        assert initializer.main(["Example", *options]) == 0
        assert {p: p.read_bytes() for p in notes} == original
        out = capsys.readouterr().out
        assert "PRIVATE_TOKEN" not in out and "docs/" not in out
    assert public.read_text() == "Example"


def test_author_defaults_are_generic_and_can_be_overridden(initializer, tmp_path, monkeypatch):
    monkeypatch.setattr(initializer, "detected_repo_url", lambda: "")
    doc = tmp_path / "README.md"
    fields = "|".join(token(key) for key in ["AUTHOR", "EMAIL", "REPO_URL"])
    doc.write_text(fields)
    assert initializer.main(["Study"]) == 0
    expected = "Project contributors|contact@example.invalid|https://example.invalid/Study"
    assert doc.read_text() == expected
    doc.write_text(fields)
    assert initializer.main(["Study", "--author", "Team", "--email", "team@example.org"]) == 0
    assert doc.read_text().startswith("Team|team@example.org|")


@pytest.mark.parametrize("name", ["aux", "AuX.tex", "AUX .out", "con", "NUL", "LPT1.pdf"])
def test_reserved_paper_folder_is_rejected_before_writing(initializer, tmp_path, name):
    readme = tmp_path / "README.md"
    readme.write_text(token("PROJECT_NAME"))
    with pytest.raises(SystemExit, match="Windows device"):
        initializer.main(["My Study", "--paper-name", name])
    assert readme.read_text() == token("PROJECT_NAME")


def test_names_and_credential_url(initializer, tmp_path):
    metadata = tmp_path / "pyproject.toml"
    metadata.write_text('name = "' + token("PACKAGE_NAME") + '"')
    doc = tmp_path / "README.md"
    doc.write_text(
        "|".join(token(key) for key in ["PROJECT_NAME", "REPO_NAME", "PAPER_NAME", "WORK_NAME"])
    )
    with pytest.raises(SystemExit, match="HTTPS"):
        initializer.main(["My Study", "--repo-url", "https://fixture@example.invalid/repo"])
    args = [
        "My Study",
        "--repo-name",
        "Repository",
        "--package-name",
        "my_study",
        "--work-name",
        "Study Test",
        "--paper-name",
        "Study Manuscript",
        "--repo-url",
        "https://example.invalid/repo",
    ]
    assert initializer.main(args) == 0
    assert doc.read_text() == "My Study|Repository|Study Manuscript|Study Test"
    assert tomllib.loads(metadata.read_text())["name"] == "my_study"
    with pytest.raises(SystemExit, match="Already"):
        initializer.main(args)


@pytest.mark.parametrize(
    "origin",
    [
        "git@github.com:andreasgoethals/0.-Template.git",
        "https://github.com/AndreasGoethals/0.-Template/",
        "ssh://git@github.com/andreasgoethals/0.-Template.git",
    ],
)
def test_source_origin_blocks_initialization_even_with_metadata_override(
    initializer, tmp_path, monkeypatch, origin
):
    monkeypatch.setattr(initializer, "git", lambda *args: origin)
    readme = tmp_path / "README.md"
    readme.write_text(token("PROJECT_NAME"))
    with pytest.raises(SystemExit, match="source template"):
        initializer.main(["Study", "--repo-url", "https://example.org/study"])
    assert readme.read_text() == token("PROJECT_NAME")


def test_fork_uses_its_own_origin(initializer, monkeypatch):
    monkeypatch.setattr(initializer, "git", lambda *args: "git@github.com:team/study.git")
    assert initializer.detected_repo_url() == "https://github.com/team/study"


def test_library_advice_distinguishes_pin_from_checkout(initializer, tmp_path, monkeypatch):
    (tmp_path / ".git").mkdir()
    pin = "a" * 40
    answers = {}
    monkeypatch.setattr(initializer, "git", lambda *args: answers.get(args, ""))
    assert initializer.submodule_state()[0] == "MISSING"
    answers["ls-files", "-s", "vsc-library"] = f"160000 {pin} 0\tvsc-library"
    library = tmp_path / "vsc-library"
    library.mkdir()
    assert initializer.submodule_state()[0] == "pinned, empty"
    (library / ".git").touch()
    key = ("-C", "vsc-library", "rev-parse", "HEAD")
    answers[key] = "b" * 40
    assert initializer.submodule_state()[0] == "mismatch"
    answers[key] = pin
    assert initializer.submodule_state()[0] == "populated"
