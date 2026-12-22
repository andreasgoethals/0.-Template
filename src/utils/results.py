"""Immutable experiment-0 NPZ batches. One writer per batch, no mutable global index."""

import hashlib
import json
import os
import tempfile
from pathlib import Path
from zipfile import BadZipFile

import numpy as np

from src.utils import paths


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":"))


def directory(cfg):
    return paths.results_dir(cfg["version"], experiment="experiment0")


def batches(cfg):
    return range((cfg["draws"] + cfg["batch_size"] - 1) // cfg["batch_size"])


def bounds(cfg, index):
    if index not in batches(cfg):
        raise ValueError("Unknown batch index")
    start = index * cfg["batch_size"]
    return start, min(start + cfg["batch_size"], cfg["draws"])


def filename(index):
    return f"batch-{index:06d}.npz"


def metadata(cfg, index, scores):
    start, stop = bounds(cfg, index)
    if (
        scores.shape != (len(cfg["variants"]), stop - start)
        or scores.dtype.str != "<f8"
        or not np.isfinite(scores).all()
    ):
        raise ValueError("Invalid score matrix")
    return canonical(
        dict(
            schema=1,
            experiment="experiment0",
            config=cfg,
            batch=index,
            rows=[start, stop],
            dtype=scores.dtype.str,
            shape=scores.shape,
            status="complete",
            generator="numpy.default_rng.normal/v1",
            numpy=np.__version__,
            sha256=digest(scores.tobytes()),
        )
    )


def read_batch(path, cfg, index):
    paths.reject_links(path)
    try:
        with np.load(path, allow_pickle=False) as archive:
            if sorted(archive.files) != ["manifest", "scores"]:
                raise ValueError("Unexpected batch members")
            scores = archive["scores"]
            if archive["manifest"].item() != metadata(cfg, index, scores):
                raise ValueError("Batch identity, provenance or checksum mismatch")
            return scores
    except (BadZipFile, EOFError) as exc:
        raise ValueError("Damaged result batch") from exc


def publish(root, cfg, index, scores, *, source=None):
    """Finalize only verified siblings. A stale claim needs manual reconciliation."""
    manifest = metadata(cfg, index, scores)
    path = paths.checked_child(root, filename(index))
    root.mkdir(exist_ok=True, parents=True)
    claim = path.with_suffix(".lock")
    with claim.open("x"):
        pass
    try:
        if path.exists():
            if read_batch(path, cfg, index).tobytes() != scores.tobytes():
                raise ValueError("Conflicting existing result. Preserve both versions.")
            return path
        with tempfile.NamedTemporaryFile(dir=root, suffix=".partial", delete=False) as stream:
            tmp = Path(stream.name)
            if source is None:
                np.savez_compressed(stream, manifest=manifest, scores=scores)
            else:
                stream.write(source)
            stream.flush()
            os.fsync(stream.fileno())
        if read_batch(tmp, cfg, index).tobytes() != scores.tobytes():
            raise ValueError("Round-trip mismatch")
        if os.path.lexists(path):
            raise FileExistsError(path)
        tmp.rename(path)
        return path
    finally:
        claim.unlink()


def _check_file_set(root, cfg):
    """A complete, quiescent version has exactly the planned files and no conflicts."""
    paths.reject_links(root)
    if not root.is_dir() or {p.name for p in root.iterdir()} != {filename(i) for i in batches(cfg)}:
        raise ValueError(
            "Incomplete or unexpected results. Run python -m scripts.experiment0 or inspect stale claims."
        )


def verify(root, cfg):
    """Validate every batch and return a portable inventory of file digests."""
    _check_file_set(root, cfg)
    hashes = {}
    for i in batches(cfg):
        path = root / filename(i)
        read_batch(path, cfg, i)
        hashes[path.name] = digest(path.read_bytes())
    return hashes


def load(cfg, root=None):
    root = root or directory(cfg)
    _check_file_set(root, cfg)
    matrix = np.concatenate([read_batch(root / filename(i), cfg, i) for i in batches(cfg)], axis=1)
    return {row[0]: matrix[k] for k, row in enumerate(cfg["variants"])}


def collect(source, expected, cfg, destination=None):
    """Use a trusted source inventory captured before transfer. Never replace local results."""
    root = destination or directory(cfg)
    if verify(source, cfg) != expected:
        raise ValueError("Source inventory mismatch")
    for i in batches(cfg):
        path = source / filename(i)
        data = path.read_bytes()
        if digest(data) != expected[path.name]:
            raise ValueError("Changed during collection")
        target = paths.checked_child(root, path.name)
        if target.exists() and digest(target.read_bytes()) != expected[path.name]:
            raise ValueError("Conflicting local bytes. Reconcile independently.")
    for i in batches(cfg):
        path = source / filename(i)
        data = path.read_bytes()
        if digest(data) != expected[path.name]:
            raise ValueError("Changed during collection")
        publish(root, cfg, i, read_batch(path, cfg, i), source=data)
    if verify(root, cfg) != expected:
        raise ValueError("Destination inventory mismatch")
