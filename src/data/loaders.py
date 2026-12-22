"""Verify immutable inputs before use."""

import hashlib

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
