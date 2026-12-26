"""Test in-place execution, isolated exports and summaries in notebook order."""

from __future__ import annotations

import asyncio
import base64
import io
import json
import sys

import nbformat
import pytest
from nbclient import NotebookClient
from nbclient.exceptions import DeadKernelError
from PIL import Image

from src.utils import run_notebooks as rn
from src.visualize import style


def make_notebook(path, cells: list[str]) -> None:
    """Write a minimal but valid .ipynb."""
    path.parent.mkdir(parents=True, exist_ok=True)
    notebook = nbformat.v4.new_notebook(cells=[nbformat.v4.new_code_cell(c) for c in cells])
    nbformat.write(notebook, path)


def test_discovery_is_alphabetical(tmp_path, monkeypatch) -> None:
    """Alphabetical order is also the order both summary documents use, so it has to be
    stable — and discovered rather than listed, because a hard-coded list stops covering a
    notebook someone added."""
    monkeypatch.setattr(rn, "notebooks_dir", lambda: tmp_path)
    for name in ("zeta", "experiment1/report", "analysis/group/report", "alpha"):
        make_notebook(tmp_path / f"{name}.ipynb", ["print(1)"])
    make_notebook(tmp_path / "analysis/.ipynb_checkpoints/report.ipynb", ["print(1)"])
    assert rn.discover() == ("alpha", "analysis/group/report", "experiment1/report", "zeta")


def test_discovery_can_be_overridden_for_a_partial_rerun(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(rn, "notebooks_dir", lambda: tmp_path)
    assert rn.discover(("only_this",)) == ("only_this",)


def test_inline_magic_is_preserved_and_shell_commands_refused(tmp_path):
    path = tmp_path / "report.ipynb"
    make_notebook(path, ["%matplotlib inline\nprint('hello')"])
    _, final = rn._load_notebook(path.read_bytes())
    assert final.source == "%matplotlib inline\nprint('hello')"
    make_notebook(path, ["!ls\nprint('two')"])
    with pytest.raises(ValueError, match="matplotlib inline"):
        rn._load_notebook(path.read_bytes())


@pytest.mark.parametrize("timeout, message", [(0, "exceeded"), (90, "Kernel died")])
def test_distinguish_deadline_from_kernel_failure(isolated_output, monkeypatch, timeout, message):
    folder = isolated_output / "notebooks"
    monkeypatch.setattr(rn, "notebooks_dir", lambda: folder)
    path = folder / "test.ipynb"
    make_notebook(path, ["print('report')"])
    original = path.read_bytes()

    async def interrupted(*args, **kwargs):
        try:
            await asyncio.sleep(0)
        except asyncio.CancelledError:
            raise DeadKernelError("Kernel died") from None
        raise DeadKernelError("Kernel died")

    monkeypatch.setattr(NotebookClient, "async_execute", interrupted)
    result = rn.run_one("test", timeout=timeout)
    assert not result.ok and message in result.error
    assert path.read_bytes() == original


def test_changed_or_shared_notebook_is_never_overwritten(tmp_path, monkeypatch):
    path = tmp_path / "report.ipynb"
    make_notebook(path, ["print('report')"])

    async def edit(*args):
        make_notebook(path, ["print('editor changes')"])

    monkeypatch.setattr(rn, "_execute", edit)
    with pytest.raises(ValueError, match="changed during execution"):
        rn._execute_in_place(path, 60, 1)
    assert "editor changes" in path.read_text("utf-8")
    (tmp_path / "other.ipynb").hardlink_to(path)
    with pytest.raises(ValueError, match="shared notebook"):
        rn._execute_in_place(path, 60, 1)


def test_captions_are_grouped_per_notebook_in_order(isolated_output, monkeypatch) -> None:
    """ONE CAPTIONS.md for the project, built from each notebook's manifest — so it can be
    regenerated after an interactive run without executing anything."""
    from src.utils.paths import figures_dir

    for name, entries in {
        "b_second": [{"index": 1, "stem": "01_x", "name": "x", "caption": "Caption X."}],
        "a_first": [
            {"index": 1, "stem": "01_p", "name": "p", "caption": "Caption P."},
            {"index": 2, "stem": "02_q", "name": "q", "caption": "Caption Q."},
        ],
    }.items():
        folder = figures_dir(name)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "_figures.json").write_text(json.dumps(entries), encoding="utf-8")

    text = rn.write_captions(("a_first", "b_second")).read_text(encoding="utf-8")
    assert text.index("## a_first") < text.index("## b_second")
    assert text.index("01_p") < text.index("02_q")
    for caption in ("Caption P.", "Caption Q.", "Caption X."):
        assert caption in text


def test_a_missing_caption_is_flagged_not_skipped(isolated_output) -> None:
    """A gap should be visible in the document that is supposed to contain it."""
    from src.utils.paths import figures_dir

    folder = figures_dir("nb")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "_figures.json").write_text(
        json.dumps([{"index": 1, "stem": "01_x", "name": "x", "caption": ""}]), encoding="utf-8"
    )
    assert "MISSING CAPTION" in rn.write_captions(("nb",)).read_text(encoding="utf-8")


def test_a_notebook_with_no_figures_still_gets_a_section(isolated_output) -> None:
    assert "_No figures produced._" in rn.write_captions(("empty",)).read_text(encoding="utf-8")


def test_all_results_is_sorted_alphabetically_by_notebook(isolated_output) -> None:
    """One block per notebook, verbatim, alphabetical — even when passed out of order."""
    from src.utils.paths import figures_dir

    for name, text in (("a", "SUMMARY A"), ("b", "SUMMARY B")):
        folder = figures_dir(name)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / rn.STDOUT_FILE).write_text(text, encoding="utf-8")

    # Passed b-then-a on purpose: the file must still come out a-then-b.
    written = rn.write_all_results(("b", "a")).read_text(encoding="utf-8")
    assert written.index("SUMMARY A") < written.index("SUMMARY B")
    assert written.index("## a") < written.index("## b")


def test_a_missing_notebook_is_reported_not_raised(isolated_output, monkeypatch) -> None:
    """One bad notebook must not take the other eleven down with it."""
    result = rn.run_one("does_not_exist")
    assert result.ok is False and "not found" in result.error


def test_summarise_says_where_everything_went() -> None:
    results = [
        rn.NotebookResult("ok_one", True, 1.2, 3),
        rn.NotebookResult("broken", False, 0.4, 0, "ValueError: nope"),
    ]
    text = rn.summarise(results)
    assert "OK" in text and "FAILED" in text and "ValueError: nope" in text
    assert "1/2 notebooks OK" in text
    assert rn.summarise([]) == "No notebooks found in notebooks/."


def test_final_cell_only_and_failed_rerun_replaces_old_summary(isolated_output, monkeypatch):
    from src.utils.paths import figures_dir

    nb_dir = isolated_output / "notebooks"
    monkeypatch.setattr(rn, "notebooks_dir", lambda: nb_dir)
    nb = nb_dir / "report.ipynb"
    make_notebook(nb, ["print('setup noise')", "print('FINAL RESULTS')"])
    assert rn.run_one("report").ok
    successful = nb.read_bytes()
    assert rn.main(["--summaries-only"]) == 0
    assert nb.read_bytes() == successful
    assert rn._captured_text("report") == "FINAL RESULTS\n"
    rn.write_all_results(("report",))
    # Rebuilding must not erase stdout from the prior execution.
    assert "FINAL RESULTS" in rn.write_all_results(("report",)).read_text()
    make_notebook(nb, ["raise RuntimeError('failed rerun')"])
    original = nb.read_bytes()
    assert not rn.run_one("report").ok
    assert nb.read_bytes() == original
    assert "FAILED" in rn._captured_text("report")
    assert "FINAL RESULTS" not in rn._captured_text("report")
    assert not (figures_dir("report") / rn.STDOUT_FILE).exists()
    assert "FAILED" in rn.write_captions(("report",)).read_text()


def test_empty_notebook_reports_clear_failure(isolated_output, monkeypatch):
    nb_dir = isolated_output / "notebooks"
    monkeypatch.setattr(rn, "notebooks_dir", lambda: nb_dir)
    make_notebook(nb_dir / "empty.ipynb", [])
    result = rn.run_one("empty")
    assert not result.ok
    assert "no code cells" in result.error


def test_partial_rerun_keeps_other_notebooks_reports(isolated_output, monkeypatch):
    nb_dir = isolated_output / "notebooks"
    monkeypatch.setattr(rn, "notebooks_dir", lambda: nb_dir)
    for name in ("experiment1/report", "experiment2/report"):
        make_notebook(nb_dir / f"{name}.ipynb", [f"print('summary {name}')"])
    assert all(r.ok for r in rn.run_all())
    other = nb_dir / "experiment2/report.ipynb"
    untouched = other.read_bytes()
    make_notebook(nb_dir / "experiment1/report.ipynb", ["print('updated first')"])
    assert all(r.ok for r in rn.run_all(("experiment1/report",)))
    assert other.read_bytes() == untouched
    text = rn.all_results_path().read_text()
    assert "updated first" in text and "summary experiment2/report" in text
    assert text.index("## experiment1/report") < text.index("## experiment2/report")


@pytest.mark.slow
@pytest.mark.parametrize("name", ["smoke", "analysis/group/smoke"])
def test_end_to_end_a_notebook_saves_its_own_figure(isolated_output, monkeypatch, name) -> None:
    """Both flat and nested reports run where authors edit them, with one inline preview."""
    from src.utils.paths import figures_dir, outputs_dir

    nb_dir = isolated_output / "notebooks"
    monkeypatch.setattr(rn, "notebooks_dir", lambda: nb_dir)
    path = nb_dir / f"{name}.ipynb"
    source = [
        "import sys, os\n"
        "from pathlib import Path\n"
        f"assert Path.cwd() == Path({str(path.parent)!r})\n"
        f"assert Path(sys.executable) == Path({sys.executable!r})\n"
        "assert os.environ['OMP_NUM_THREADS'] == '1'\n"
        "import matplotlib.pyplot as plt\n"
        "from src.visualize import figures, style\n"
        "style.apply()\n"
        f"save = figures.FigureSaver({name!r})\n"
        "fig, ax = plt.subplots(figsize=style.figsize(style.WIDTH_HALF))\n"
        "ax.plot([0, 1], [0, 1])\n"
        "_ = save(fig, 'line', caption='A line from (0,0) to (1,1).')",
        "print('SMOKE SUMMARY: 1 figure')",
    ]
    make_notebook(path, source)
    nb = nbformat.read(path, as_version=4)
    nb.cells.insert(0, nbformat.v4.new_markdown_cell("# Findings"))
    nb.cells.append(nbformat.v4.new_code_cell(""))
    nb.metadata["study"] = "Example"
    nbformat.write(nb, path)
    result = rn.run_one(name)
    assert result.ok, result.error
    assert result.n_figures == 1
    executed = nbformat.read(path, as_version=4)
    assert executed.cells[0] == nb.cells[0]
    assert executed.metadata.study == "Example"
    assert [c.source for c in executed.cells[1:3]] == source
    assert [c.execution_count for c in executed.cells[1:]] == [1, 2, None]
    assert "SMOKE SUMMARY" in executed.cells[2].outputs[0].text
    previews = [
        o.data["image/png"] for o in executed.cells[1].outputs if "image/png" in o.get("data", {})
    ]
    assert len(previews) == 1
    with Image.open(io.BytesIO(base64.b64decode(previews[0]))) as png:
        assert png.info["dpi"][0] == pytest.approx(style.INLINE_DPI, abs=0.1)
    folder = figures_dir(name)
    assert (folder / "01_line.pdf").is_file()
    assert not list(outputs_dir().rglob("*.png"))
    assert not list(outputs_dir().rglob("*.ipynb"))
    assert list(nb_dir.rglob("*.ipynb")) == [path]

    from src.utils.paths import all_results_path, captions_path

    rn.write_captions((name,))
    rn.write_all_results((name,))
    assert "A line from (0,0) to (1,1)." in captions_path().read_text(encoding="utf-8")
    assert "SMOKE SUMMARY: 1 figure" in all_results_path().read_text(encoding="utf-8")


def test_workers_use_all_allocated_cpus_without_a_four_worker_cap(monkeypatch):
    monkeypatch.setattr(rn.os, "cpu_count", lambda: 32)
    monkeypatch.delattr(rn.os, "sched_getaffinity", raising=False)
    monkeypatch.setenv("SLURM_CPUS_PER_TASK", "16")
    assert rn.worker_count(20, None, 1) == 16
    assert rn.worker_count(20, None, 2) == 8
    assert rn.worker_count(20, 3, 2) == 3
    with pytest.raises(ValueError, match="CPU budget"):
        rn.worker_count(20, 9, 2)


def test_empty_workspace_creates_no_reports(isolated_output, monkeypatch, capsys):
    folder = isolated_output / "notebooks"
    folder.mkdir()
    (folder / ".gitkeep").touch()
    monkeypatch.setattr(rn, "notebooks_dir", lambda: folder)
    assert rn.main([]) == 0
    assert "No notebooks found" in capsys.readouterr().out
    assert not rn.all_results_path().exists() and not rn.captions_path().exists()
