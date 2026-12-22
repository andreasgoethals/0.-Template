# Protect reports from failed replacement; project writers can reuse the same helper.
import pytest

from src.utils import atomic


def test_replace_failure_keeps_previous_file_and_removes_temporary(tmp_path, monkeypatch):
    path = tmp_path / "report.md"
    path.write_text("previous", encoding="utf-8")

    def fail(*args):
        raise OSError("replacement failed")

    monkeypatch.setattr(atomic.os, "replace", fail)
    with pytest.raises(OSError):
        atomic.write_text(path, "new")
    assert path.read_text() == "previous"
    assert list(tmp_path.iterdir()) == [path]


def test_complete_utf8_replacement(tmp_path):
    path = tmp_path / "nested" / "report.md"
    atomic.write_text(path, "résultats\n")
    assert path.read_bytes() == "résultats\n".encode()


@pytest.mark.parametrize("winerror", [5, 32, 33])
def test_temporary_windows_denial_reuses_completed_file(tmp_path, monkeypatch, winerror):
    path = tmp_path / "receipt.json"
    path.write_text("previous")
    replace = atomic.os.replace
    sources = []
    delays = []

    def briefly_busy(source, target):
        sources.append(source)
        assert target.read_text() == "previous"
        assert source.read_text() == "complete"
        if len(sources) == 1:
            error = PermissionError("busy")
            error.winerror = winerror
            raise error
        replace(source, target)

    monkeypatch.setattr(atomic.os, "replace", briefly_busy)
    monkeypatch.setattr(atomic.time, "sleep", delays.append)
    atomic.write_text(path, "complete")
    assert len(delays) == 1 and len(sources) == 2 and sources[0] == sources[1]
    assert path.read_text() == "complete"
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize(("winerror", "retries"), [(5, 4), (112, 0)])
def test_persistent_failure_preserves_receipt(tmp_path, monkeypatch, winerror, retries):
    path = tmp_path / "receipt.json"
    path.write_text("previous")
    delays = []

    def fail(source, target):
        error = OSError("replacement failed")
        error.winerror = winerror
        raise error

    monkeypatch.setattr(atomic.os, "replace", fail)
    monkeypatch.setattr(atomic.time, "sleep", delays.append)
    with pytest.raises(OSError, match="replacement failed"):
        atomic.write_text(path, "new")
    assert len(delays) == retries and sum(delays) < 1
    assert path.read_text() == "previous"
    assert list(tmp_path.iterdir()) == [path]
