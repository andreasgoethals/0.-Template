"""Exercise optional batch storage using small in-memory arrays and temporary directories."""

import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

from src.utils import results

META = {"dataset": "fixture", "revision": 1}
PLAN = {"count": 2, "metadata": META}


def write_pair(root):
    results.publish(root, 0, np.array([3, 5], dtype="<i4"), **PLAN)
    results.publish(root, 1, np.array([7], dtype="<i4"), **PLAN)
    return results.verify(root, **PLAN)


@pytest.mark.parametrize("dtype", ["<i4", ">u2", "<f4", "<f8", "complex128", "bool"])
def test_shape_dtype_and_order(tmp_path, dtype):
    values = np.arange(12).reshape(3, 4).astype(dtype)[:, ::-1]
    path = results.publish(tmp_path, 0, values, count=1, metadata=META)
    read = results.read_batch(tmp_path, 0, count=1, metadata=META)
    assert read.shape == values.shape and read.dtype == values.dtype
    assert read.tobytes() == values.tobytes()
    assert list(results.verify(tmp_path, count=1, metadata=META)) == [path.name]


def test_verified_collection_and_resume(tmp_path):
    source, local = tmp_path / "source", tmp_path / "local"
    inventory = write_pair(source)
    with pytest.raises(ValueError, match="inventory"):
        results.collect(source, local, dict.fromkeys(inventory, "incorrect"), metadata=META)
    assert not local.exists()
    local.mkdir()
    second = local / "batch-000001.npz"
    second.write_bytes(b"independent")
    with pytest.raises(ValueError, match="Conflicting"):
        results.collect(source, local, inventory, metadata=META)
    assert list(local.iterdir()) == [second] and second.read_bytes() == b"independent"
    second.write_bytes((source / second.name).read_bytes())
    stamp = second.stat().st_mtime_ns
    results.collect(source, local, inventory, metadata=META)
    results.collect(source, local, inventory, metadata=META)
    assert second.stat().st_mtime_ns == stamp
    assert results.verify(local, **PLAN) == inventory
    assert all((local / name).read_bytes() == (source / name).read_bytes() for name in inventory)


@pytest.mark.parametrize(
    "defect", ["missing", "extra", "truncated", "swapped", "numpy", "sha256", "values"]
)
def test_damage_refused_before_collection(tmp_path, defect):
    source, target = tmp_path / "source", tmp_path / "local"
    inventory = write_pair(source)
    path = source / "batch-000001.npz"
    if defect == "missing":
        path.unlink()
    elif defect == "extra":
        (source / "unaccounted").touch()
    elif defect == "truncated":
        path.write_bytes(b"")
    elif defect == "swapped":
        path.write_bytes((source / "batch-000000.npz").read_bytes())
    else:
        with np.load(path, allow_pickle=False) as archive:
            values = archive["values"]
            record = json.loads(archive["manifest"].item())
        if defect == "values":
            values[0] += 1
        else:
            record[defect] = "changed"
        manifest = json.dumps(record, sort_keys=True, separators=(",", ":"))
        np.savez_compressed(path, manifest=manifest, values=values)
    with pytest.raises(ValueError):
        results.verify(source, **PLAN)
    with pytest.raises(ValueError):
        results.collect(source, target, inventory, metadata=META)
    assert not target.exists()


def test_interrupted_publication_and_restart(tmp_path, monkeypatch):
    first = results.publish(tmp_path, 0, np.array([3, 5], dtype="<i4"), **PLAN)
    stamp = first.stat().st_mtime_ns

    def interrupt(*args):
        raise InterruptedError

    with monkeypatch.context() as m:
        m.setattr(results.os, "fsync", interrupt)
        with pytest.raises(InterruptedError):
            results.publish(tmp_path, 1, np.array([7]), **PLAN)
    (partial,) = tmp_path.glob("*.partial")
    with pytest.raises(ValueError, match="Incomplete"):
        results.verify(tmp_path, **PLAN)
    partial.unlink()
    assert len(write_pair(tmp_path)) == 2
    assert first.stat().st_mtime_ns == stamp


def test_parallel_writers_and_conflicts(tmp_path):
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda i: results.publish(tmp_path, i, np.array([i]), **PLAN), [1, 0]))
    assert len(results.verify(tmp_path, **PLAN)) == 2
    with pytest.raises(ValueError, match="identity"):
        results.verify(tmp_path, count=2, metadata={"revision": 2})
    with pytest.raises(ValueError, match="identity"):
        results.read_batch(tmp_path, 0, count=1, metadata=META)
    for conflict in [np.array([5]), np.array([[0]]), np.array([0.0])]:
        with pytest.raises(ValueError, match="Conflicting"):
            results.publish(tmp_path, 0, conflict, **PLAN)
    assert results.read_batch(tmp_path, 0, **PLAN).tolist() == [0]


def test_refuse_bad_inputs_and_stale_claims(tmp_path):
    for index in (-1, 2):
        with pytest.raises(ValueError, match="index"):
            results.publish(tmp_path, index, np.array([0]), **PLAN)
    with pytest.raises(ValueError, match="positive"):
        results.verify(tmp_path, count=0, metadata=META)
    with pytest.raises(ValueError, match="numeric"):
        results.publish(tmp_path, 0, np.array([None], dtype=object), **PLAN)
    with pytest.raises(ValueError, match="metadata"):
        results.publish(tmp_path, 0, np.array([1]), count=1, metadata={})
    claim = tmp_path / "batch-000000.lock"
    claim.touch()
    with pytest.raises(FileExistsError):
        results.publish(tmp_path, 0, np.array([0]), **PLAN)
    assert list(tmp_path.iterdir()) == [claim]
