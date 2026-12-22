"""Keep synthetic generation separate from access to real, immutable inputs."""

import hashlib

import numpy as np

from src.utils.paths import find_input


def raw_input(name: str, sha256: str):
    path = find_input("raw", name)
    if path is None or not path.is_file():
        raise FileNotFoundError(
            f"Stage the authorized version of {name} in data/raw before running."
        )
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != sha256:
            raise ValueError("Input checksum mismatch. Check dataset version and transfer.")
    return path


def synthetic(cfg):
    """Keep the original draw order, including across different batch boundaries."""
    rng = np.random.default_rng(cfg["seed"])
    return np.array(
        [rng.normal(mean, std, cfg["draws"]) for _, mean, std in cfg["variants"]], dtype="<f8"
    )
