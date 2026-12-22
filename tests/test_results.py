"""Independent old-format fixture, exact scientific comparisons and recovery."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

from scripts.experiment0 import run
from src.utils import migrate_example, paths, results
from src.utils.config import load_config


def historical(root, cfg):
    """Use the original notebook's exact RNG calls, independently of the new writer."""
    rng = np.random.default_rng(20260811)
    arrays = [
        rng.normal(0.72, 0.05, 2000),
        rng.normal(0.76, 0.04, 2000),
        rng.normal(0.69, 0.07, 2000),
    ]
    root.mkdir()
    files = []
    for i, arr in enumerate(arrays):
        for start in range(0, len(arr), 100):
            path = root / f"v{i}-{start}.npy"
            np.save(path, arr[start : start + 100], allow_pickle=False)
            files.append([path.name, hashlib.sha256(path.read_bytes()).hexdigest()])
    info = dict(config=cfg, numpy=np.__version__, format="synthetic-chunks-v1", files=files)
    (root / "inventory.json").write_text(json.dumps(info), encoding="utf-8")
    return arrays


def test_native_migration_and_collection(tmp_path, isolated_output):
    cfg = load_config()
    legacy, staging, local = (tmp_path / n for n in ("legacy", "converted", "local"))
    original = historical(legacy, cfg)
    before = {p: p.read_bytes() for p in legacy.iterdir()}
    assert migrate_example.convert(legacy, staging, cfg) == 2 and not staging.exists()
    converted = migrate_example.convert(legacy, staging, cfg, apply=True)
    native = run(cfg)
    assert results.directory(cfg).is_relative_to(paths.project_root())
    assert native == converted == run(cfg)
    assert before == {p: p.read_bytes() for p in legacy.iterdir()}
    for root in (legacy, staging):
        print(root.name, len(list(root.iterdir())), sum(p.stat().st_size for p in root.iterdir()))
    results.collect(results.directory(cfg), native, cfg, local)
    loaded = results.load(cfg, local)
    assert list(loaded) == ["variant A", "variant B", "variant C"]
    for i, values in enumerate(loaded.values()):
        assert values.shape == original[i].shape and values.dtype == original[i].dtype
        assert values.tobytes() == original[i].tobytes()
    for name in native:
        assert (local / name).read_bytes() == (staging / name).read_bytes()
    with pytest.raises(ValueError, match="inventory"):
        results.collect(staging, {}, cfg, local)
    first = local / results.filename(0)
    first.write_bytes(b"independent")
    with pytest.raises(ValueError, match="Conflicting"):
        results.collect(staging, native, cfg, local)
    assert first.read_bytes() == b"independent"


@pytest.mark.parametrize(
    "defect", ["missing", "duplicate", "truncated", "damaged", "extra", "version", "order"]
)
def test_damage_refused_before_writing(tmp_path, defect):
    cfg = load_config()
    source = tmp_path / "old"
    target = tmp_path / "stage"
    historical(source, cfg)
    path = source / "inventory.json"
    info = json.loads(path.read_text())
    if defect == "missing":
        (source / "v0-0.npy").unlink()
    if defect == "duplicate":
        info["files"][1] = info["files"][0]
    if defect == "truncated":
        (source / "v0-0.npy").write_bytes(b"")
    if defect == "damaged":
        info["files"][0][1] = "wrong"
    if defect == "extra":
        (source / "unaccounted").touch()
    if defect == "version":
        info["numpy"] = "unverified"
    if defect == "order":
        info["files"].reverse()
    path.write_text(json.dumps(info))
    with pytest.raises(ValueError):
        migrate_example.convert(source, target, cfg, apply=True)
    assert not target.exists()


def test_interrupted_conversion(tmp_path, monkeypatch):
    cfg = load_config()
    source = tmp_path / "old"
    target = tmp_path / "stage"
    historical(source, cfg)
    publish = results.publish

    def interrupt(root, cfg, index, data):
        if index:
            raise InterruptedError
        return publish(root, cfg, index, data)

    with monkeypatch.context() as m:
        m.setattr(results, "publish", interrupt)
        with pytest.raises(InterruptedError):
            migrate_example.convert(source, target, cfg, apply=True)
    with pytest.raises(ValueError, match="Incomplete"):
        results.load(cfg, target)
    first = target / results.filename(0)
    stamp = first.stat().st_mtime_ns
    assert migrate_example.convert(source, target, cfg, apply=True) == run(
        cfg, root=tmp_path / "native"
    )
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
