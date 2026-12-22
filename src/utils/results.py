"""Optional immutable numeric batches. The caller defines the data and their identity."""

import hashlib
import json
import os
import tempfile
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile

import numpy as np

from src.utils import paths


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _filename(index: int, count: int) -> str:
    if type(count) is not int or count < 1:
        raise ValueError("Expected a positive batch count")
    if type(index) is not int or not 0 <= index < count:
        raise ValueError("Unknown batch index")
    return f"batch-{index:06d}.npz"


def _manifest(values: np.ndarray, index: int, count: int, metadata: dict) -> str:
    if not isinstance(metadata, dict) or not metadata:
        raise ValueError("Supply identifying metadata for this result set")
    if not isinstance(values, np.ndarray) or values.dtype.kind not in "biufc":
        raise ValueError("Expected a numeric NumPy array")
    record = {
        "schema": 2,
        "metadata": metadata,
        "batch": index,
        "count": count,
        "dtype": values.dtype.str,
        "shape": values.shape,
        "numpy": np.__version__,
        "sha256": _digest(values.tobytes()),
    }
    return json.dumps(record, sort_keys=True, allow_nan=False, separators=(",", ":"))


def _decode(data: bytes, index: int, count: int, metadata: dict) -> np.ndarray:
    try:
        with np.load(BytesIO(data), allow_pickle=False) as archive:
            if sorted(archive.files) != ["manifest", "values"]:
                raise ValueError("Unexpected batch members")
            values = archive["values"]
            if archive["manifest"].item() != _manifest(values, index, count, metadata):
                raise ValueError("Batch identity, provenance or checksum mismatch")
            return values
    except (BadZipFile, EOFError, TypeError) as exc:
        raise ValueError("Damaged result batch") from exc


def read_batch(root: Path, index: int, *, count: int, metadata: dict) -> np.ndarray:
    """Check identity, shape, dtype and bytes before returning one array."""
    path = paths.checked_child(root, _filename(index, count))
    return _decode(path.read_bytes(), index, count, metadata)


def _publish_bytes(path: Path, data: bytes) -> None:
    """One cooperating writer per batch. A stale claim needs manual reconciliation."""
    path.parent.mkdir(exist_ok=True, parents=True)
    claim = path.with_suffix(".lock")
    with claim.open("x"):
        pass
    try:
        if path.exists():
            if path.read_bytes() != data:
                raise ValueError("Conflicting existing result. Preserve both versions.")
            return
        with tempfile.NamedTemporaryFile(
            dir=path.parent, suffix=".partial", delete=False
        ) as stream:
            tmp = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if tmp.read_bytes() != data:
            raise ValueError("Round-trip mismatch")
        if os.path.lexists(path):
            raise FileExistsError(path)
        tmp.rename(path)
    finally:
        claim.unlink()


def publish(root: Path, index: int, values: np.ndarray, *, count: int, metadata: dict) -> Path:
    """Write one complete batch or reuse a verified identical batch."""
    path = paths.checked_child(root, _filename(index, count))
    manifest = _manifest(values, index, count, metadata)
    if path.exists():
        existing = read_batch(root, index, count=count, metadata=metadata)
        if _manifest(existing, index, count, metadata) != manifest:
            raise ValueError("Conflicting existing result. Preserve both versions.")
        return path
    with BytesIO() as stream:
        np.savez_compressed(stream, manifest=manifest, values=values)
        data = stream.getvalue()
    _decode(data, index, count, metadata)
    _publish_bytes(path, data)
    return path


def verify(root: Path, *, count: int, metadata: dict) -> dict[str, str]:
    """Require the planned file set and return the hashes of the verified bytes."""
    paths.reject_links(root)
    _filename(0, count)
    names = [_filename(i, count) for i in range(count)]
    if not root.is_dir() or {p.name for p in root.iterdir()} != set(names):
        raise ValueError("Incomplete or unexpected results. Inspect active writers and claims.")
    hashes = {}
    for index, name in enumerate(names):
        data = paths.checked_child(root, name).read_bytes()
        _decode(data, index, count, metadata)
        hashes[name] = _digest(data)
    return hashes


def collect(source: Path, destination: Path, expected: dict[str, str], *, metadata: dict) -> None:
    """Compare with a trusted inventory before copying. Preserve conflicts on both sides."""
    count = len(expected)
    if verify(source, count=count, metadata=metadata) != expected:
        raise ValueError("Source inventory mismatch")
    paths.reject_links(destination)
    if destination.exists():
        if not destination.is_dir() or any(p.name not in expected for p in destination.iterdir()):
            raise ValueError("Unexpected destination contents")
        for name, digest in expected.items():
            target = paths.checked_child(destination, name)
            if target.exists() and _digest(target.read_bytes()) != digest:
                raise ValueError("Conflicting local bytes. Reconcile independently.")
    for name, digest in expected.items():
        data = paths.checked_child(source, name).read_bytes()
        if _digest(data) != digest:
            raise ValueError("Changed during collection")
        _publish_bytes(paths.checked_child(destination, name), data)
    if verify(destination, count=count, metadata=metadata) != expected:
        raise ValueError("Destination inventory mismatch")
