"""Initialize a fresh repository created with GitHub's "Use this template".

    python -B _template/init_project.py RiskStudy --dry-run
    python -B _template/init_project.py RiskStudy

Validate substitutions before writing and print the remaining setup steps.
Installation, Git operations and removal of the initializer are separate.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import subprocess
import sys
import tomllib
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

#: `parents[1]`, because this file is `<repo>/_template/init_project.py`.
REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_DOC = REPO_ROOT / "docs" / "TEMPLATE.md"

DEFAULT_AUTHOR = "Andreas Goethals"
DEFAULT_EMAIL = "andreas.goethals@kuleuven.be"
DEFAULT_LIBRARY_URL = "https://github.com/andreasgoethals/VSC_Library.git"
GITHUB_OWNER = "andreasgoethals"

#: File types whose text is substituted. The guard is for the day someone adds an image — a
#: binary quietly mangled by a regex surfaces much later. `""` covers dotfiles.
TEXT_SUFFIXES = frozenset(
    {
        ".py",
        ".md",
        ".toml",
        ".yaml",
        ".yml",
        ".cff",
        ".txt",
        ".ipynb",
        ".slurm",
        ".sh",
        ".cfg",
        ".ini",
        "",
    }
)

#: Never touched. `_template/` is about to be deleted, and its own documentation quotes
#: placeholders as examples, which substitution would destroy.
SKIP_DIRS = frozenset(
    {
        ".git",
        "_template",
        "tfm-library",
        "vsc-library",
        "dm-library",
        ".venv",
        "venv",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        "output",
        "data",
        "runtimes",
        "cache",
        "models",
        "checkpoints",
        "build",
        "dist",
    }
)

#: Upper-case names only, never after a `$`: GitHub Actions expressions look like
#: `${{ matrix.python-version }}`, which a naive substitution would destroy.
PLACEHOLDER_RE = re.compile(r"(?<!\$)\{\{([A-Z][A-Z0-9_]*)\}\}")

NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")


def git(*args: str) -> str:
    """Run git and return stdout, or "" on failure. Never raises: this may not be a git checkout
    at all (someone downloaded a zip), and that must not stop the initialiser."""
    try:
        result = subprocess.run(
            ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=False
        )
    except FileNotFoundError:
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def detected_repo_url() -> str:
    """This checkout's `origin`, as an https URL, or "".

    The default rather than a name-based guess because the new repository is cloned, so `origin`
    is *already* the right answer — including when its name differs from the project name.
    """
    url = git("remote", "get-url", "origin")
    if not url:
        return ""
    # Normalise the SSH form so the value that lands in pyproject.toml is clickable.
    if url.startswith("git@") and ":" in url:
        host, _, path = url.partition(":")
        url = f"https://{host.split('@', 1)[1]}/{path}"
    return url.removesuffix(".git")


def submodule_state() -> tuple[str, str]:
    """(state, advice) for `vsc-library`. Reported, never acted on. Distinguishes the three cases
    that look alike from outside and need different fixes."""
    if not (REPO_ROOT / ".git").exists():
        return "unknown", "not a git checkout yet — `git init`, or clone the new repository"

    gitlink = git("ls-files", "-s", "vsc-library")
    if not gitlink.startswith("160000"):
        return (
            "MISSING",
            f"no submodule pin recorded. Add it once:\n"
            f"       git submodule add {DEFAULT_LIBRARY_URL} vsc-library",
        )
    library = REPO_ROOT / "vsc-library"
    if library.is_dir() and any(library.iterdir()):
        return "populated", "nothing to do"
    return (
        "pinned, empty",
        "the pin came with the repository; initialize the shared VSC guidance:\n"
        "       git submodule update --init -- vsc-library",
    )


def derive(project: str, args: argparse.Namespace) -> dict[str, str]:
    """Every placeholder value, derived from the project name plus the overrides."""
    today = date.today()
    repo = args.repo_name or project
    work = args.work_name or REPO_ROOT.name
    paper = args.paper_name or project + " Paper"
    package = args.package_name or re.sub(r"[^a-z0-9]", "", project.lower())
    for name in (repo, work, paper, project):
        if (
            not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_ .-]{0,99}", name)
            or name.endswith((" ", "."))
            or name.casefold() == "_shared"
            or re.fullmatch(r"(?i)(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?", name)
        ):
            raise SystemExit(
                "Use portable folder names with letters, digits, spaces, dots, _ or -."
            )
    if not NAME_RE.fullmatch(package) or not project[0].isalpha():
        raise SystemExit("Use a letter first and a simple package name.")
    if paper.casefold() in {REPO_ROOT.name.casefold(), repo.casefold()}:
        raise SystemExit("Paper and repository must be separate.")
    url = (
        args.repo_url
        or detected_repo_url()
        or f"https://github.com/{GITHUB_OWNER}/{repo.replace(' ', '-')}"
    )
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.query
        or parsed.fragment
        or any(c.isspace() for c in url)
    ):
        raise SystemExit("Supply --repo-url with a clean public HTTPS repository URL.")
    return {
        "PROJECT_NAME": project,
        "WORK_NAME": work,
        "PAPER_NAME": paper,
        "REPO_NAME": repo,
        # Use a lower-case alphanumeric distribution name consistently.
        "PACKAGE_NAME": package,
        # Environment-variable prefix, e.g. CREDITICL_STAGING_ROOT.
        "PROJECT_UPPER": re.sub(r"[^A-Z0-9]", "_", project.upper()),
        "AUTHOR": args.author,
        "EMAIL": args.email,
        # One sentence, reused in the README's opening line and pyproject's `description` —
        # so an agent initialises in one command instead of editing two files and getting them
        # slightly different.
        "DESCRIPTION": args.description
        or f"{project} — PhD research, KU Leuven: machine learning on tabular data.",
        "YEAR": str(today.year),
        # DD-MM-YYYY: the changelog convention. Not ISO, deliberately — one format everywhere.
        "DATE": today.strftime("%d-%m-%Y"),
        "REPO_URL": url,
    }


def text_files() -> list[Path]:
    """Discover project text without descending into submodules, environments or links."""
    found = []
    submodules = set()
    for line in git(
        "config", "--file", ".gitmodules", "--get-regexp", r"^submodule\..*\.path$"
    ).splitlines():
        _, _, value = line.partition(" ")
        if value:
            submodules.add((REPO_ROOT / value).resolve())
    for directory, dirs, files in os.walk(REPO_ROOT, followlinks=False):
        base = Path(directory)
        dirs[:] = [
            name
            for name in dirs
            if name not in SKIP_DIRS
            and not (base / name).is_symlink()
            and not (
                getattr((base / name).lstat(), "st_file_attributes", 0)
                & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
            )
            and not (base / name / ".git").exists()
            and not (base / name / "pyvenv.cfg").exists()
            and (base / name).resolve() not in submodules
        ]
        for name in files:
            path = base / name
            if not path.is_symlink() and (
                path.suffix.lower() in TEXT_SUFFIXES or path.name.startswith(".")
            ):
                found.append(path)
    return sorted(found)


def substitute(values: dict[str, str], *, dry_run: bool) -> tuple[list[str], list[str]]:
    """Preflight every replacement before writing. Return (planned files, unknown tokens)."""
    changed: list[str] = []
    leftovers: list[str] = []
    pending: list[tuple[Path, str]] = []
    for path in text_files():
        try:
            original = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue  # binary despite the name; leave it exactly as it is
        # The template's TOML placeholders occur in basic strings; notebook values
        # occur in JSON strings. Escape their contents rather than inserting raw quotes.
        escaped = (
            {key: json.dumps(value, ensure_ascii=False)[1:-1] for key, value in values.items()}
            if path.suffix.lower() in {".toml", ".ipynb"}
            else values
        )
        replaced = PLACEHOLDER_RE.sub(
            lambda m, mapping=escaped: mapping.get(m.group(1), m.group(0)), original
        )
        relative = str(path.relative_to(REPO_ROOT)).replace("\\", "/")
        if replaced != original:
            changed.append(relative)
            if path.suffix.lower() == ".toml":
                tomllib.loads(replaced)
            elif path.suffix.lower() == ".ipynb":
                json.loads(replaced)
            pending.append((path, replaced))
        leftovers += [
            f"{relative}: {{{{{m.group(1)}}}}}" for m in PLACEHOLDER_RE.finditer(replaced)
        ]
    if not dry_run and not leftovers:
        for path, replaced in pending:
            # Preserve LF: CRLF Slurm scripts fail under bash on the cluster.
            path.write_text(replaced, encoding="utf-8", newline="")
    return changed, leftovers


def next_steps(project: str, values: dict[str, str]) -> str:
    """The steps this script deliberately does not take, because each reaches outside."""
    state, advice = submodule_state()
    return f"""
{"=" * 74}
{project} initialised in {REPO_ROOT}
{"=" * 74}

Nothing was installed, committed, pushed, or deleted. Run these yourself, in order.
Use one command per line in Windows PowerShell 5.1.

  1. Confirm repository folder, work and sibling paper names in README.md.
     Keep _template until verification. No paper folder or files were created.

  2. External environment (local only, Python 3.12 and uv on PATH)
     python -B -m src.utils.dev paths
     python -B -m src.utils.dev lock --python 3.12
     python -B -m src.utils.dev sync --locked --extra dev
     Use project-uv instead of python -B -m src.utils.dev for matching default work names.

  3. VSC Library (read-only, mandatory)
     state: {state} — {advice}
     Optional TFM/DM libraries and VSC SIF policy: docs/TEMPLATE.md and docs/VSC.md.

  4. Check it runs.
     python -B -m src.utils.dev run --locked --extra dev python -m pytest -q
     python -B -m src.utils.dev run --locked --extra dev python -m ruff check .
     python -B -m src.utils.dev run --locked --extra dev python -m ruff format --check src scripts tests _template
     python -B -m src.utils.dev run --locked --extra dev python -m scripts.experiment0
     python -B -m src.utils.dev run --locked --extra dev python -m scripts.experiment0 --verify
     python -B -m src.utils.dev run --locked --extra dev python -m src.utils.run_notebooks

  5. Make it yours

     README.md          replace everything ABOVE the last chapter. Keep that chapter.
     docs/VSC.md        record site settings, resource measurements and validation criteria.
     scripts/slurm/job.slurm    set resource and module directives for Leuven.
     config/experiment0/        VSC validation configs; replace example.yaml.
     src/visualize/style.py     define this project's shared plotting style.
     notebooks/experiment0/example_analysis.ipynb   replace the synthetic reporting example.
     docs/CHANGELOG.md          add the first project entry dated {values["DATE"]}.

  6. First commit

     Review git status. Stage only reviewed source, lock and safe summaries.
     git commit -m "Initialise {project} from the repository template"

Use docs/TEMPLATE.md as a starting point. Explain project-specific decisions in project docs.
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("project", help="the project name, e.g. CreditICL")
    parser.add_argument(
        "--description",
        default=None,
        help="one sentence: what the project is and what question it answers. Lands in "
        "README.md and pyproject.toml.",
    )
    parser.add_argument(
        "--repo-name", help="storage identifier and VSC checkout (default: project)"
    )
    parser.add_argument("--paper-name", help="sibling paper folder")
    parser.add_argument("--package-name", help="distribution name (imports stay under src)")
    parser.add_argument("--work-name", help="local workspace (default: current folder name)")
    parser.add_argument("--author", default=DEFAULT_AUTHOR)
    parser.add_argument("--email", default=DEFAULT_EMAIL)
    parser.add_argument(
        "--repo-url",
        default=None,
        help=f"default: this checkout's `origin`, else https://github.com/{GITHUB_OWNER}/<project>",
    )
    parser.add_argument("--dry-run", action="store_true", help="report, write nothing")
    args = parser.parse_args(argv)

    if not TEMPLATE_DOC.is_file():
        raise SystemExit(f"Missing project setup guide at {TEMPLATE_DOC}.")
    metadata = REPO_ROOT / "pyproject.toml"
    if metadata.exists() and not PLACEHOLDER_RE.search(metadata.read_text("utf-8")):
        raise SystemExit("Already initialized. Use a fresh template copy.")
    values = derive(args.project, args)
    print(
        f"{'DRY RUN — nothing will be written' if args.dry_run else 'initialising'} "
        f"in {REPO_ROOT}\n"
    )
    for key, value in values.items():
        print(f"  {key:<18} {value}")

    changed, leftovers = substitute(values, dry_run=args.dry_run)
    print(f"\n{len(changed)} files {'planned' if args.dry_run or leftovers else 'updated'}:")
    for relative in changed:
        print(f"  {relative}")

    if leftovers:
        # A template bug, not a user error: a key exists that `derive()` does not produce.
        print("\nERROR: unknown placeholders — no files were changed:")
        for item in leftovers:
            print(f"  {item}")

        return 1

    if args.dry_run:
        print("\nDry run. Re-run without --dry-run to apply.")
        return 0

    print(next_steps(args.project, values))
    return 0


if __name__ == "__main__":
    sys.exit(main())
