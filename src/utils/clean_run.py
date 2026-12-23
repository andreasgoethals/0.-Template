"""Preview or remove disposable run output; retained assets are never part of cleanup.

    python -m src.utils.clean_run                        list what is there, delete nothing
    python -m src.utils.clean_run --clean --approve HASH  remove a reviewed set
    python -m src.utils.clean_run --processed             also preview processed inputs

Clears disposable output locally or on Leuven DATA and PROJECT. Retained results, submission
receipts and workspaces are protected. Never use this tool to retire Sofia run directories.

`--processed` opts into rebuilding the preprocessing cache, which can be expensive.
Listing is default because accidental deletion can lose a run. Raw inputs, weights, runtimes,
reusable caches and library submodules are outside cleanup targets.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

from src.utils import paths, workspaces
from src.utils.paths import outputs_dir, processed_dir, reject_links, results_dir

# Preserve tracked directory markers so a fresh clone retains its layout.
KEEP = frozenset({".gitkeep", ".gitignore"})
# Deleting receipts can duplicate submissions; results and resumable work are not disposable.
PROTECTED = frozenset(
    {
        "results",
        "manifests",
        "submissions",
        "workspaces",
        "checkpoints",
        "All_Results.md",
        "CAPTIONS.md",
        ".git",
    }
)


def roots(*, processed: bool = False) -> list[Path]:
    """Output roots to inspect, with protected subtrees excluded, plus the opt-in cache.

    The parent of `results_dir()` covers project storage's whole output tree, including
    any extra reports a project placed alongside results.
    """
    found = [outputs_dir()]
    results = results_dir().parent
    if not results.is_relative_to(found[0]):
        found.append(results)
    if processed:
        found.append(processed_dir())
    return found


def inventory(root: Path) -> list[Path]:
    """Validate the entire tree before deletion; refuse links, junctions and unknown roots."""
    root = root.absolute()
    allowed = [p.absolute() for p in roots(processed=True)]
    if root not in allowed:
        raise ValueError(f"Not a cleanup target: {root}")
    reject_links(root)
    if root == paths.REPO_ROOT or paths.REPO_ROOT.is_relative_to(root):
        raise ValueError("Refusing to clean a repository")
    for parent in root.parents:
        if parent == paths.REPO_ROOT:
            break
        if os.path.lexists(parent / ".git"):
            raise ValueError("Refusing to clean inside another checkout or work directory")
        if os.path.lexists(parent / ".project-root"):
            # The verified checkout registration is the boundary. Its project may
            # have a different main owner above it, including during local site tests.
            if workspaces.registered_owner(parent) != paths.REPO_ROOT or parent != (
                workspaces.for_checkout(paths.REPO_ROOT, paths.WORK_NAME, claim=False)
            ):
                raise ValueError("Refusing to clean inside another checkout or work directory")
            break
    entries = []
    if root.exists() and not root.is_dir():
        raise ValueError(f"Cleanup target is not a directory: {root}")
    for directory, dirs, files in os.walk(root, followlinks=False):
        if ".git" in dirs or ".git" in files or ".project-root" in files:
            raise ValueError("Nested repository or work directory")
        dirs[:] = [
            name for name in dirs if name.casefold() not in {n.casefold() for n in PROTECTED}
        ]
        for name in dirs + files:
            if name.casefold() in {n.casefold() for n in PROTECTED}:
                continue
            path = Path(directory) / name
            reject_links(path)
            if not path.resolve().is_relative_to(root.resolve()):
                raise ValueError(f"Cleanup path escapes target: {path}")
            entries.append(path)
    return entries


def measure(root: Path) -> tuple[int, int]:
    """(files, bytes) under a root, ignoring the structure markers."""
    files = [p for p in inventory(root) if p.is_file() and p.name not in KEEP]
    return len(files), sum(p.stat().st_size for p in files)


def review(root: Path) -> str:
    """Bind the user's explicit classification to this checkout and exact inventory."""
    records = []
    for path in sorted(inventory(root)):
        if path.is_file() and path.name not in KEEP:
            with path.open("rb") as stream:
                records.append((str(path), hashlib.file_digest(stream, "sha256").hexdigest()))
    return hashlib.sha256(
        json.dumps([str(paths.REPO_ROOT), str(root), records]).encode()
    ).hexdigest()


def wipe(root: Path, *, approved: str = "") -> int:
    entries = inventory(root)
    if not approved or review(root) != approved:
        raise ValueError("Explicit approval of the unchanged preview is required")
    removed = 0
    for path in entries:
        reject_links(path)
        if path.is_file() and path.name not in KEEP:
            path.unlink()
            removed += 1
    for path in sorted(
        (p for p in entries if p.is_dir()), key=lambda p: len(p.parts), reverse=True
    ):
        if not any(path.iterdir()):
            path.rmdir()
    return removed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--clean", action="store_true", help="actually delete; default lists only")
    parser.add_argument(
        "--processed",
        action="store_true",
        help="also clear data/processed/, the preprocessing cache",
    )
    parser.add_argument(
        "--approve", action="append", default=[], help="reviewed root digest, repeat as needed"
    )
    args = parser.parse_args(argv)

    targets = roots(processed=args.processed)
    reviews = {}
    total_files = total_bytes = 0
    print("Output from the previous run:\n")
    for root in targets:
        files, size = measure(root)
        total_files += files
        total_bytes += size
        state = f"{files:>6} files  {size / 1e6:>9.1f} MB" if files else "         empty"
        print(f"  {state}  {root}")
        if files:
            token = review(root)
            reviews[token] = root
            print(f"    --approve {token}")
        for path in inventory(root):
            if path.is_file() and path.name not in KEEP:
                print(f"    {path}")

    print(f"\nTOTAL: {total_files} files, {total_bytes / 1e9:.2f} GB")
    print(
        "Protected: results/, submissions/, workspaces/, raw data, checkpoints, runtimes, libraries."
    )

    if not args.clean:
        if total_files:
            print("\nNothing was deleted. Only approve fully disposable roots after review.")
        return 0

    if not args.approve or not set(args.approve) <= reviews.keys():
        parser.error("Supply --approve for each reviewed, unchanged root to remove.")
    for token in dict.fromkeys(args.approve):
        root = reviews[token]
        print(f"  removed {wipe(root, approved=token)} files from {root}")

    print("\nClean.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
