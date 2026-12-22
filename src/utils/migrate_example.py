"""Non-destructive example for a specific historical layout, never a generic importer."""

import argparse
import json
from pathlib import Path

import numpy as np

from src.utils import paths, results
from src.utils.config import load_config


def inspect(source, cfg):
    """Require a complete ordered historical inventory, including version and provenance."""
    paths.reject_links(source)
    raw = paths.checked_child(source, "inventory.json").read_text("utf-8")
    info = json.loads(raw)
    if (
        set(info) != {"config", "numpy", "files", "format"}
        or info["format"] != "synthetic-chunks-v1"
        or results.canonical(info["config"]) != results.canonical(cfg)
        or info["numpy"] != np.__version__
    ):
        raise ValueError("Unknown metadata or provenance mismatch")
    expected = [
        (v, start) for v in range(len(cfg["variants"])) for start in range(0, cfg["draws"], 100)
    ]
    names = [f"v{v}-{start}.npy" for v, start in expected]
    if [row[0] for row in info["files"]] != names or {p.name for p in source.iterdir()} != {
        "inventory.json",
        *names,
    }:
        raise ValueError("Missing, extra, duplicate or reordered partitions")
    matrix = np.empty((len(cfg["variants"]), cfg["draws"]), dtype="<f8")
    for (v, start), (name, sha) in zip(expected, info["files"], strict=True):
        path = paths.checked_child(source, name)
        if results.digest(path.read_bytes()) != sha:
            raise ValueError("Corrupt historical partition")
        values = np.load(path, allow_pickle=False)
        dest = matrix[v, start : start + 100]
        if values.shape != dest.shape or values.dtype.str != "<f8" or not np.isfinite(values).all():
            raise ValueError("Invalid historical array")
        dest[:] = values
    return matrix


def convert(source, target, cfg, *, apply=False):
    if target.resolve().is_relative_to(source.resolve()) or source.resolve().is_relative_to(
        target.resolve()
    ):
        raise ValueError("Use separate protected staging")
    matrix = inspect(source, cfg)
    if not apply:
        return len(results.batches(cfg))
    for i in results.batches(cfg):
        start, stop = results.bounds(cfg, i)
        results.publish(target, cfg, i, matrix[:, start:stop])
    restored = np.stack(list(results.load(cfg, target).values()))
    if restored.tobytes() != matrix.tobytes() or inspect(source, cfg).tobytes() != matrix.tobytes():
        raise ValueError("Equivalence failed. Retain both representations.")
    return results.verify(target, cfg)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    print(convert(args.source, args.target, load_config(), apply=args.apply))
