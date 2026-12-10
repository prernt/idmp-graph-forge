"""Download raw source files and record where they came from."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import httpx


def snapshot(
    source: str,
    url: str,
    filename: str,
    *,
    params: dict[str, str | int] | None = None,
    root: Path = Path("data/raw"),
    client: httpx.Client | None = None,
) -> Path:
    """Download one file into data/raw/{source}/{timestamp}/ with a manifest."""
    client = client or httpx.Client(follow_redirects=True, timeout=60)
    response = client.get(url, params=params)
    response.raise_for_status()

    run_ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out_dir = root / source / run_ts
    out_dir.mkdir(parents=True, exist_ok=True)

    path = out_dir / filename
    path.write_bytes(response.content)

    manifest = {
        "source": source,
        "url": str(response.request.url),
        "retrieved_at": run_ts,
        "sha256": hashlib.sha256(response.content).hexdigest(),
        "bytes": len(response.content),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return path