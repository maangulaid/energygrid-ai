"""Append-only raw zone: every source payload is stored verbatim with a manifest entry."""

from __future__ import annotations

import gzip
import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ManifestEntry:
    source: str
    route: str
    path: str
    sha256: str
    row_count: int
    fetched_at: str
    params: list[tuple[str, Any]] | dict[str, Any]


class RawStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def write(
        self,
        source: str,
        route: str,
        payload: dict[str, Any],
        params: list[tuple[str, Any]] | dict[str, Any],
        row_count: int,
        fetched_at: datetime | None = None,
    ) -> ManifestEntry:
        """Write payload as gzip JSON; idempotent for identical payloads (content-addressed)."""
        fetched = (fetched_at or datetime.now(UTC)).astimezone(UTC)
        body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        digest = hashlib.sha256(body).hexdigest()
        safe_route = route.replace("/", "__")
        folder = self.root / source / safe_route / f"ingest_date={fetched.date().isoformat()}"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{digest[:16]}.json.gz"
        if not path.exists():
            with gzip.open(path, "wb") as fh:
                fh.write(body)
        entry = ManifestEntry(
            source=source,
            route=route,
            path=str(path.relative_to(self.root)),
            sha256=digest,
            row_count=row_count,
            fetched_at=fetched.isoformat(),
            params=params,
        )
        with (self.root / "manifest.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(asdict(entry), default=str) + "\n")
        return entry

    def read(self, relative_path: str) -> dict[str, Any]:
        with gzip.open(self.root / relative_path, "rb") as fh:
            data: dict[str, Any] = json.loads(fh.read())
        return data
