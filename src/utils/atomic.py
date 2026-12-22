"""Publish a complete text file. Callers coordinate concurrent writers."""

import os
import tempfile
import time
from pathlib import Path


def _replace(temporary: Path, path: Path) -> None:
    # Windows readers can briefly deny replacement. Retry only the same staged file.
    for delay in (0.01, 0.03, 0.10, 0.25):
        try:
            os.replace(temporary, path)
            return
        except OSError as exc:
            if getattr(exc, "winerror", None) not in {5, 32, 33}:
                raise
            time.sleep(delay)
    os.replace(temporary, path)


def write_text(path: Path, text: str) -> None:
    # Same-directory staging keeps replacement on one filesystem.
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        _replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
