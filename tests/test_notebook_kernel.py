"""Check inline and PDF rendering with a temporary in-memory notebook."""

import json
import sys
from pathlib import Path

import nbformat
import pytest
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpecManager
from nbclient import NotebookClient

from src.utils import paths


@pytest.mark.slow
def test_fresh_kernel_output(isolated_output, monkeypatch):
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
    nb = nbformat.v4.new_notebook(
        cells=[
            nbformat.v4.new_code_cell(
                "%matplotlib inline\n"
                "import matplotlib.pyplot as plt\n"
                "from matplotlib_inline.backend_inline import set_matplotlib_formats\n"
                "set_matplotlib_formats('retina', 'svg')\n"
                "from src.visualize import figures, style\n"
                "style.apply()\n"
                "save = figures.FigureSaver('report')\n"
                "fig, ax = plt.subplots()\n"
                "ax.plot([0, 1])\n"
                "save(fig, 'line', caption='Line segment.')\n"
            ),
            nbformat.v4.new_code_cell("print('Output ready')"),
        ]
    )
    nbformat.validate(nb)
    km = KernelManager(
        kernel_name="example",
        kernel_spec_manager=KernelSpecManager(kernel_dirs=[str(folder.parent)]),
    )
    try:
        NotebookClient(
            nb, km=km, timeout=90, resources={"metadata": {"path": str(paths.REPO_ROOT)}}
        ).execute()
    finally:
        if km.has_kernel:
            km.shutdown_kernel(now=True)
    cells = [c for c in nb.cells if c.cell_type == "code"]
    assert all(c.execution_count == i for i, c in enumerate(cells, 1))
    images = [
        key
        for c in cells
        for out in c.outputs
        for key in out.get("data", {})
        if key.startswith("image/")
    ]
    assert images == ["image/png"]
    summary = "".join(o.text for o in cells[-1].outputs if o.output_type == "stream")
    assert "Output ready" in summary and str(Path.home()) not in summary
    assert len(list(paths.figures_dir("report").glob("*.pdf"))) == 1
