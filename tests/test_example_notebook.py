"""Run a real fresh Jupyter kernel against isolated synthetic results."""

import json
import sys
from pathlib import Path

import nbformat
import pytest
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpecManager
from nbclient import NotebookClient

from scripts.experiment0 import run
from src.utils import paths
from src.utils.config import load_config


@pytest.mark.slow
def test_example_kernel(isolated_output, monkeypatch):
    folder = isolated_output / "kernels" / "example"
    folder.mkdir(parents=True)
    spec = {
        "argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
        "display_name": "Example",
        "language": "python",
    }
    (folder / "kernel.json").write_text(json.dumps(spec), encoding="utf-8")
    for key in ("IPYTHONDIR", "JUPYTER_RUNTIME_DIR", "MPLCONFIGDIR", "JUPYTER_CONFIG_DIR"):
        monkeypatch.setenv(key, str(isolated_output / key))
    monkeypatch.delenv("MPLBACKEND", raising=False)
    run(load_config())
    path = paths.notebooks_dir() / "experiment0/example_analysis.ipynb"
    nb = nbformat.read(path, as_version=4)
    nbformat.validate(nb)
    km = KernelManager(
        kernel_name="example",
        kernel_spec_manager=KernelSpecManager(kernel_dirs=[str(folder.parent)]),
    )
    try:
        NotebookClient(
            nb, km=km, timeout=90, resources={"metadata": {"path": str(path.parent)}}
        ).execute()
    finally:
        if km.has_kernel:
            km.shutdown_kernel(now=True)
    cells = [c for c in nb.cells if c.cell_type == "code"]
    assert all(c.execution_count == i for i, c in enumerate(cells, 1))
    assert sum("image/png" in out.get("data", {}) for c in cells for out in c.outputs) == 2
    summary = "".join(o.text for o in cells[-1].outputs if o.output_type == "stream")
    assert "best: variant B at 0.7597" in summary and str(Path.home()) not in summary
    assert len(list(paths.figures_dir("experiment0/example_analysis").glob("*.pdf"))) == 2
