"""Run every notebook in parallel, then rebuild the two summary documents.

    python -m src.utils.run_notebooks                     every notebook in notebooks/
    python -m src.utils.run_notebooks --only experiment1/exploration  relative notebook ID
    python -m src.utils.run_notebooks --summaries-only    rebuild the two .md files only

    output/<experiment>/figures/<notebook>/*.pdf  written by the notebooks themselves
    output/CAPTIONS.md                captions in notebook and figure order
    output/All_Results.md             final summaries in notebook order

Execute each notebook in a fresh Python kernel in its own directory. Save successful
outputs, including inline PNGs, in the original .ipynb. FigureSaver writes print PDFs
separately. A failed run leaves the notebook intact and marks its reports incomplete.
Discover notebooks by relative path so new reports appear in both summaries.
"""

from __future__ import annotations

import asyncio
import os
import re
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from src.utils.atomic import write_text
from src.utils.paths import (
    REPO_ROOT,
    all_results_path,
    captions_path,
    checked_child,
    figures_dir,
    notebooks_dir,
    outputs_dir,
    reject_links,
)

# Long computations belong in experiment scripts. Bound reporting time per notebook.
DEFAULT_TIMEOUT = 1800

#: Retained to rebuild reports and preserve unaffected notebooks during partial reruns.
STDOUT_FILE = "_stdout.txt"
FAILURE_FILE = "_failure.txt"


@dataclass
class NotebookResult:
    name: str
    ok: bool
    seconds: float
    n_figures: int
    error: str = ""


def discover(names: tuple[str, ...] | None = None) -> tuple[str, ...]:
    """Relative paths without .ipynb, alphabetical; exclude Jupyter's checkpoint copies."""
    if names:
        for name in names:
            figures_dir(name)  # Validate before constructing input or output paths.
        return tuple(dict.fromkeys(names))
    root = notebooks_dir()
    names = tuple(
        sorted(
            p.relative_to(root).with_suffix("").as_posix()
            for p in root.rglob("*.ipynb")
            if not any(part.startswith(".") for part in p.relative_to(root).parts)
        )
    )
    for name in names:
        figures_dir(name)
    return names


# ---------------------------------------------------------------------------
# Execution
# ---------------------------------------------------------------------------


def _load_notebook(source: bytes):
    """Read the report in memory and find its last nonempty code cell."""
    import nbformat

    notebook = nbformat.reads(source.decode("utf-8"), as_version=4)
    final = None
    for cell in notebook.cells:
        if cell.cell_type != "code":
            continue
        # Empty cells are skipped by the kernel. Never republish their old outputs.
        cell.outputs = []
        cell.execution_count = None
        cell.metadata.pop("execution", None)
        if not cell.source.strip():
            continue
        if re.search(r"^\s*(?!%matplotlib inline\s*$)[%!]", cell.source, flags=re.M):
            raise ValueError("Only %matplotlib inline is supported in automated reports.")
        final = cell
    if final is None:
        raise ValueError("Notebook has no code cells; there is no summary to capture.")
    return notebook, final


async def _execute(notebook, directory: Path, scratch: Path, timeout: int, threads: int) -> None:
    """Use the launcher's exact Python, independent of user and notebook kernelspecs."""
    import zmq
    from jupyter_client import AsyncKernelManager
    from jupyter_client.kernelspec import KernelSpecManager
    from nbclient import NotebookClient
    from nbclient.exceptions import DeadKernelError

    # An empty search path selects ipykernel's native spec, including its capabilities.
    manager = AsyncKernelManager(
        kernel_name="python3",
        kernel_spec_manager=KernelSpecManager(kernel_dirs=[], ensure_native_kernel=True),
        connection_file=str(scratch / "connection.json"),
    )
    if manager.has_trait("transport_encryption") and zmq.has("curve"):
        manager.transport_encryption = "auto"
    client = NotebookClient(
        notebook,
        km=manager,
        extra_arguments=["--matplotlib=inline"],
        record_timing=False,
        force_raise_errors=True,
        store_widget_state=False,
        skip_cells_with_tag="",
    )
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(REPO_ROOT), env.get("PYTHONPATH"))))
    env["IPYTHONDIR"] = str(scratch / "ipython")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["OMP_MAX_ACTIVE_LEVELS"] = "1"
    for key in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "BLIS_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        env[key] = str(threads)
    deadline = asyncio.timeout(timeout)
    try:
        async with deadline:
            await client.async_execute(cwd=str(directory), env=env, cleanup_kc=True)
    except DeadKernelError as exc:
        # nbclient can report cancellation of a running cell as a dead kernel.
        if deadline.expired():
            raise TimeoutError from exc
        raise
    finally:
        # Startup can time out before nbclient enters its managed execution block.
        if manager.has_kernel:
            await manager.shutdown_kernel(now=True)


def _execute_in_place(path: Path, timeout: int, threads: int) -> str:
    """Replace only an unchanged source notebook, after complete, valid execution."""
    import nbformat

    reject_links(path)
    if path.stat().st_nlink != 1:
        raise ValueError("Refusing to overwrite a shared notebook.")
    original = path.read_bytes()
    notebook, final = _load_notebook(original)
    # ZeroMQ needs add_reader on Windows. Set the loop only for this supervisor.
    loop = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with (
        tempfile.TemporaryDirectory(prefix="notebook-") as directory,
        asyncio.Runner(loop_factory=loop) as runner,
    ):
        runner.run(_execute(notebook, path.parent, Path(directory), timeout, threads))
    summary = "".join(
        output.text
        for output in final.outputs
        if output.output_type == "stream" and output.name == "stdout"
    )
    nbformat.validate(notebook)
    rendered = nbformat.writes(notebook) + "\n"
    reject_links(path)
    if path.stat().st_nlink != 1 or path.read_bytes() != original:
        raise ValueError("Notebook changed during execution. Review edits before rerunning.")
    write_text(path, rendered)
    return summary


def run_one(name: str, timeout: int = DEFAULT_TIMEOUT, threads: int = 1) -> NotebookResult:
    """Execute one report without overwriting its last successful notebook on failure."""
    started = time.monotonic()
    out_dir = figures_dir(name)
    out_dir.mkdir(parents=True, exist_ok=True)
    text_path = checked_child(out_dir, STDOUT_FILE)
    failure_path = checked_child(out_dir, FAILURE_FILE)
    text_path.unlink(missing_ok=True)
    write_text(failure_path, "Run incomplete; no current successful summary.")
    try:
        path = checked_child(notebooks_dir(), f"{name}.ipynb")
        if not path.is_file():
            raise FileNotFoundError(f"{path} not found")
        summary = _execute_in_place(path, timeout, threads)
        write_text(text_path, summary)
        failure_path.unlink()
    except Exception as exc:
        # Keep cell sources, private inputs and tracebacks out of the public reports.
        message = "\n".join(str(exc).strip().splitlines()[-12:]) or type(exc).__name__
        if isinstance(exc, TimeoutError):
            message = f"Notebook exceeded its {timeout}s timeout."
        write_text(failure_path, f"Notebook failed ({type(exc).__name__}). Check runner output.")
        return NotebookResult(name, False, time.monotonic() - started, 0, message)
    n_figs = len(list(out_dir.glob("*.pdf")))
    return NotebookResult(name, True, time.monotonic() - started, n_figs)


# ---------------------------------------------------------------------------
# The two summary documents
# ---------------------------------------------------------------------------


def _captured_text(name: str) -> str:
    failure = figures_dir(name) / FAILURE_FILE
    if failure.exists():
        return "FAILED / INCOMPLETE. Review the private failure record."
    path = figures_dir(name) / STDOUT_FILE
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def write_captions(notebooks: tuple[str, ...]) -> Path:
    """Collect captions from the saved figure manifests and flag missing entries."""
    from src.visualize.figures import read_manifest

    lines = [
        "# Figure captions",
        "",
        "Captions follow the drawing order within each notebook. Edit the `caption` argument",
        "in the notebook and rerun `python -m src.utils.run_notebooks` to refresh this file.",
        "",
        "Use each PDF at its intended print width to preserve label size.",
        "",
    ]
    for name in sorted(notebooks):
        if (figures_dir(name) / FAILURE_FILE).exists():
            lines += [f"## {name}", "", "_FAILED / INCOMPLETE: figures are not current._", ""]
            continue
        entries = read_manifest(name)
        lines += [f"## {name}", ""]
        if not entries:
            lines += ["_No figures produced._", ""]
            continue
        for e in entries:
            lines.append(f"**{e['stem']}** — `{e['name']}`")
            lines.append("")
            lines.append(e["caption"] or "> MISSING CAPTION. Add one at the `save()` call.")
            lines.append("")
    path = captions_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text(path, "\n".join(lines))
    return path


def write_all_results(notebooks: tuple[str, ...]) -> Path:
    """Keep the original section order in each report and sort reports by notebook path."""
    names = tuple(sorted(notebooks))
    lines = [
        "# All results",
        "",
        "Each section contains the final printed report from one notebook, sorted by path.",
        "Generated by `python -m src.utils.run_notebooks`.",
        "",
    ]
    for name in names:
        text = _captured_text(name).strip()
        lines += ["---", "", f"## {name}", "", "```", text or "(no output captured)", "```", ""]
    path = all_results_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text(path, "\n".join(lines))
    return path


# ---------------------------------------------------------------------------
# The one entry point
# ---------------------------------------------------------------------------


def worker_count(count: int, requested: int | None, threads: int) -> int:
    """Use the available CPU budget, not a blanket notebook cap or another job's cores."""
    cpus = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1
    if allocated := os.environ.get("SLURM_CPUS_PER_TASK"):
        cpus = min(cpus, int(allocated))
    if threads < 1 or threads > cpus:
        raise ValueError(f"Notebook threads must be between 1 and the CPU budget ({cpus}).")
    budget = cpus // threads
    if requested is not None and (requested < 1 or requested > budget):
        raise ValueError(f"--workers must be between 1 and the CPU budget ({budget}).")
    return min(count, requested or budget)


def run_all(
    notebooks: tuple[str, ...] | None = None,
    max_workers: int | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    threads: int = 1,
) -> list[NotebookResult]:
    """Run every notebook in parallel, then rebuild both summary documents.

    Rebuilt even when a notebook failed, from whatever the successful ones wrote: a
    half-updated summary beats a stale one, and the failure is reported separately.
    """
    names = discover(notebooks)
    if not names:
        return []
    workers = worker_count(len(names), max_workers, threads)

    results: list[NotebookResult] = []
    # Each supervisor owns one kernel, its working directory and its thread budget.
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(run_one, name, timeout, threads): name for name in names}
        for fut in as_completed(futures):
            results.append(fut.result())

    report_names = tuple(sorted(set(discover()) | set(names)))
    write_captions(report_names)
    write_all_results(report_names)
    return sorted(results, key=lambda r: names.index(r.name))


def summarise(results: list[NotebookResult]) -> str:
    if not results:
        return "No notebooks found in notebooks/."
    lines = ["", "=" * 74, "NOTEBOOK RUN SUMMARY", "=" * 74]
    for r in results:
        lines.append(
            f"  {'OK    ' if r.ok else 'FAILED'} {r.name:<32} "
            f"{r.seconds:6.1f}s  {r.n_figures:2d} figures"
        )
        if not r.ok:
            lines += [f"           {line}" for line in r.error.splitlines()]
    ok = sum(1 for r in results if r.ok)
    lines += [
        "",
        f"{ok}/{len(results)} notebooks OK, {sum(r.n_figures for r in results)} figures",
        f"  figures   -> {outputs_dir()} (matching notebook folders, then figures/<stem>)",
        f"  captions  -> {captions_path()}",
        f"  summaries -> {all_results_path()}",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Entry point. `--summaries-only` exists because both documents are built from what the notebooks
# left on disk (`_figures.json` and retained final-cell stdout). Interactive saves refresh captions;
# text summaries need a runner execution. No code runs with --summaries-only.
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--only",
        nargs="+",
        metavar="ID",
        help="paths relative to notebooks/, without .ipynb (use /)",
    )
    parser.add_argument("--workers", type=int, default=None, help="optional lower concurrency")
    parser.add_argument("--threads", type=int, default=1, help="numerical threads per notebook")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help="seconds per notebook")
    parser.add_argument(
        "--summaries-only",
        action="store_true",
        help="rebuild both documents from disk, run nothing",
    )
    args = parser.parse_args(argv)

    names = discover(tuple(args.only) if args.only else None)
    if not names:
        print("No notebooks found in notebooks/.")
        return 0

    if args.summaries_only:
        names = tuple(sorted(set(discover()) | set(names)))
        print(f"Rebuilding summaries from disk for: {', '.join(names)}")
        print(f"  captions  -> {write_captions(names)}")
        print(f"  summaries -> {write_all_results(names)}")
        return 0

    print(f"Running {len(names)} notebook(s): {', '.join(names)}")
    results = run_all(names, max_workers=args.workers, timeout=args.timeout, threads=args.threads)
    print(summarise(results))
    return 0 if all(r.ok for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
