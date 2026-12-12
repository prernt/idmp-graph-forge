import hashlib
import json
from pathlib import Path

import httpx
import pytest

from forge.ingest import latest_snapshot, snapshot, uniis_from_ndc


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




def test_uniis_from_ndc_and_latest_snapshot(tmp_path: Path) -> None:
    records = {
        "results": [
            {"openfda": {"unii": ["3Z9Y7UWC1J"]}},
            {"openfda": {"unii": ["3Z9Y7UWC1J"]}},
            {"openfda": {}},
            {},
        ]
    }
    for ts in ["20261210T100000Z", "20261212T100000Z"]:
        folder = tmp_path / "openfda" / "apixaban" / ts
        folder.mkdir(parents=True)
        (folder / "ndc.json").write_text(json.dumps(records))

    path = latest_snapshot("openfda/apixaban", "ndc.json", root=tmp_path)

    assert path.parent.name == "20261212T100000Z"
    assert uniis_from_ndc(path) == ["3Z9Y7UWC1J"]