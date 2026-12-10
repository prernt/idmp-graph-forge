import hashlib
import json
from pathlib import Path

import httpx
import pytest

from forge.ingest import snapshot


def fake_client(status: int, body: bytes) -> httpx.Client:
    transport = httpx.MockTransport(lambda request: httpx.Response(status, content=body))
    return httpx.Client(transport=transport)


def test_snapshot_writes_file_and_manifest(tmp_path: Path) -> None:
    body = b"example content"
    path = snapshot(
        "demo", "https://example.org/data", "data.bin",
        root=tmp_path, client=fake_client(200, body),
    )
    assert path.read_bytes() == body
    manifest = json.loads((path.parent / "manifest.json").read_text())
    assert manifest["sha256"] == hashlib.sha256(body).hexdigest()
    assert manifest["bytes"] == len(body)


def test_snapshot_raises_on_http_error(tmp_path: Path) -> None:
    with pytest.raises(httpx.HTTPStatusError):
        snapshot(
            "demo", "https://example.org/missing", "data.bin",
            root=tmp_path, client=fake_client(404, b""),
        )
    assert not any(tmp_path.rglob("data.bin"))