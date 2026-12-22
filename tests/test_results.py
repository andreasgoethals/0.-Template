"""Check numerical identity, integrity, collection and recovery of experiment 0."""

import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

from scripts.experiment0 import run
from src.utils import paths, results
from src.utils.config import load_config


def test_results_and_collection(tmp_path, isolated_output):
    cfg = load_config()
    source = results.directory(cfg)
    assert source.is_relative_to(paths.project_root())
    inventory = run(cfg)
    assert inventory == run(cfg)
    local = tmp_path / "local"
    results.collect(source, inventory, cfg, local)
    loaded = results.load(cfg, local)

    # Reference draws are independent of the loader, batching and storage implementation.
    rng = np.random.default_rng(20260811)
    assert list(loaded) == ["variant A", "variant B", "variant C"]
    params = [(0.72, 0.05), (0.76, 0.04), (0.69, 0.07)]
    for values, (mean, std) in zip(loaded.values(), params, strict=True):
        expected = rng.normal(mean, std, 2000)
        assert values.shape == expected.shape and values.dtype == expected.dtype
        assert values.tobytes() == expected.tobytes()
    for name in inventory:
        assert (local / name).read_bytes() == (source / name).read_bytes()
    with pytest.raises(ValueError, match="inventory"):
        results.collect(source, {}, cfg, local)
    first = local / results.filename(0)
    first.write_bytes(b"independent")
    with pytest.raises(ValueError, match="Conflicting"):
        results.collect(source, inventory, cfg, local)
    assert first.read_bytes() == b"independent"


@pytest.mark.parametrize(
    "defect", ["missing", "extra", "truncated", "swapped", "numpy", "sha256", "scores"]
)
def test_damage_refused_before_collection(tmp_path, defect):
    cfg = load_config()
    source = tmp_path / "source"
    target = tmp_path / "local"
    inventory = run(cfg, root=source)
    path = source / results.filename(1)
    if defect == "missing":
        path.unlink()
    elif defect == "extra":
        (source / "unaccounted").touch()
    elif defect == "truncated":
        path.write_bytes(b"")
    elif defect == "swapped":
        path.write_bytes((source / results.filename(0)).read_bytes())
    else:
        with np.load(path, allow_pickle=False) as archive:
            scores = archive["scores"]
            info = json.loads(archive["manifest"].item())
        if defect == "scores":
            scores[0, 0] += 1
        else:
            info[defect] = "changed"
        np.savez_compressed(path, manifest=results.canonical(info), scores=scores)
    with pytest.raises(ValueError):
        results.load(cfg, source)
    with pytest.raises(ValueError):
        results.collect(source, inventory, cfg, target)
    assert not target.exists()


def test_interrupted_run(tmp_path, monkeypatch):
    cfg = load_config()
    target = tmp_path / "results"
    publish = results.publish

    def interrupt(root, cfg, index, data):
        if index:
            raise InterruptedError
        return publish(root, cfg, index, data)

    with monkeypatch.context() as m:
        m.setattr(results, "publish", interrupt)
        with pytest.raises(InterruptedError):
            run(cfg, root=target)
    with pytest.raises(ValueError, match="Incomplete"):
        results.load(cfg, target)
    first = target / results.filename(0)
    stamp = first.stat().st_mtime_ns
    assert run(cfg, root=target) == run(cfg, root=tmp_path / "reference")
    assert first.stat().st_mtime_ns == stamp


def test_parallel_resume_and_fail_closed(tmp_path):
    cfg = load_config()
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda i: run(cfg, i, tmp_path), [1, 0]))
    assert len(run(cfg, root=tmp_path)) == 2
    path = tmp_path / results.filename(0)
    with pytest.raises(ValueError):
        run(dict(cfg, seed=8), root=tmp_path)
    with pytest.raises(ValueError):
        run(cfg, 2, tmp_path)
    path.unlink()
    claim = path.with_suffix(".lock")
    claim.touch()
    with pytest.raises(FileExistsError):
        run(cfg, 0, tmp_path)
    claim.unlink()
    run(cfg, 0, tmp_path)
    path.write_bytes(b"truncated")
    with pytest.raises(ValueError):
        run(cfg, root=tmp_path)
    assert path.read_bytes() == b"truncated"


def test_uneven_batches_and_conflicts(tmp_path):
    cfg = dict(load_config(), draws=13, batch_size=5)
    assert len(run(cfg, root=tmp_path)) == 3
    assert results.load(cfg, tmp_path)["variant A"].shape == (13,)
    with pytest.raises(ValueError, match="Conflicting"):
        results.publish(tmp_path, cfg, 0, np.zeros((3, 5)))
    with pytest.raises(ValueError):
        results.publish(tmp_path, cfg, 0, np.zeros((3, 5), dtype="f4"))
    (tmp_path / "unverified.partial").touch()
    with pytest.raises(ValueError):
        results.verify(tmp_path, cfg)
