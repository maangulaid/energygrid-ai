from __future__ import annotations

from pathlib import Path

from energygrid.ingest.raw_store import RawStore


def test_raw_store_is_content_addressed_and_readable(tmp_path: Path) -> None:
    store = RawStore(tmp_path)
    payload = {"response": {"data": [1, 2, 3]}}
    a = store.write("eia", "electricity/rto/region-data", payload, {"x": 1}, 3)
    b = store.write("eia", "electricity/rto/region-data", payload, {"x": 1}, 3)
    assert a.path == b.path
    assert store.read(a.path) == payload
    manifest = (tmp_path / "manifest.jsonl").read_text().strip().splitlines()
    assert len(manifest) == 2  # every fetch is logged, payload stored once
