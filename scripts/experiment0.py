"""Small reproducible validation workload. One Slurm array index per result batch."""

import argparse
import json
import os
from pathlib import Path

from src.data.loaders import synthetic
from src.utils import results
from src.utils.config import load_config


def run(cfg, index=None, root=None):
    root = root or results.directory(cfg)
    data = None
    for i in results.batches(cfg) if index is None else [index]:
        start, stop = results.bounds(cfg, i)
        path = root / results.filename(i)
        if path.exists():
            results.read_batch(path, cfg, i)
            continue
        if data is None:
            data = synthetic(cfg)
        results.publish(root, cfg, i, data[:, start:stop])
    if index is None:
        return results.verify(root, cfg)
    return {results.filename(index): results.digest(path.read_bytes())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--verify", action="store_true")
    modes.add_argument(
        "--collect", nargs=2, type=Path, metavar=("STAGED_VERSION", "INVENTORY_JSON")
    )
    modes.add_argument("--batch", type=int)
    args = parser.parse_args()
    cfg = load_config()
    task = os.getenv("SLURM_ARRAY_TASK_ID")
    if task is not None and (args.batch is not None or args.verify or args.collect):
        parser.error("Use a separate non-array job for verification and collection.")
    if args.collect:
        source, receipt = args.collect
        results.collect(source, json.loads(receipt.read_text("utf-8")), cfg)
    if args.collect or args.verify:
        hashes = results.verify(results.directory(cfg), cfg)
    else:
        hashes = run(cfg, int(task) if task is not None else args.batch)
    print(json.dumps(hashes, sort_keys=True))


if __name__ == "__main__":
    main()
