import json

import httpx
import pytest

from regdoc.config import Settings, Source
from regdoc.ingest.download import USER_AGENT, HandbookApi, Manifest, PoliteClient, fetch_file, fetch_handbook_module

URL = "https://www.fca.org.uk/publication/finalised-guidance/fg22-5.pdf"


def make_client(handler, sleeps=None):
    return PoliteClient(
        delay_seconds=0,
        transport=httpx.MockTransport(handler),
        sleep=(sleeps.append if sleeps is not None else lambda s: None),
    )


def test_download_then_skip(tmp_path):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, content=b"%PDF-1.7 fake")

    m = Manifest(tmp_path)
    client = make_client(handler)
    assert fetch_file(client, URL, "FG22_5/fg22-5.pdf", "FG22_5", m) is True
    m.save()
    assert (tmp_path / "FG22_5" / "fg22-5.pdf").read_bytes() == b"%PDF-1.7 fake"
    assert calls[0].headers["User-Agent"] == USER_AGENT

    # Fresh manifest object reading the saved file: nothing to fetch.
    m2 = Manifest(tmp_path)
    assert m2.download_date is not None
    assert fetch_file(client, URL, "FG22_5/fg22-5.pdf", "FG22_5", m2) is False
    assert len(calls) == 1


def test_redownload_when_file_changed_on_disk(tmp_path):
    def handler(request):
        return httpx.Response(200, content=b"original")

    m = Manifest(tmp_path)
    client = make_client(handler)
    fetch_file(client, URL, "x/f.pdf", "X", m)
    (tmp_path / "x" / "f.pdf").write_bytes(b"corrupted")
    assert fetch_file(client, URL, "x/f.pdf", "X", m) is True
    assert (tmp_path / "x" / "f.pdf").read_bytes() == b"original"


def test_retries_429_honouring_retry_after(tmp_path):
    responses = iter([httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200, content=b"ok")])
    sleeps = []
    client = make_client(lambda request: next(responses), sleeps)
    assert fetch_file(client, URL, "x/f.pdf", "X", Manifest(tmp_path)) is True
    assert 7.0 in sleeps


def test_gives_up_on_persistent_errors(tmp_path):
    client = make_client(lambda request: httpx.Response(503))
    with pytest.raises(httpx.HTTPStatusError):
        fetch_file(client, URL, "x/f.pdf", "X", Manifest(tmp_path))
    assert not (tmp_path / "x" / "f.pdf").exists()


TREE = {
    "generated_at": "2026-12-02",
    "tree": [{"id": 1, "entityId": "hls", "type": "blocks", "parts": [
        {"id": 2, "entityId": "prin", "type": "sourcebook", "parts": [
            {"id": 3, "entityId": "prin1", "type": "chapter", "parts": []},
            {"id": 4, "entityId": "prin2a", "type": "chapter", "parts": []},
            {"id": 5, "entityId": "prin9", "type": "chapter", "isDeleted": True, "parts": []},
        ]},
    ]}],
}


def fake_api():
    calls = []

    def handler(request):
        calls.append(request)
        assert request.headers["Authorization"] == "Bearer secret-token"
        if request.url.path == "/get_all_handbook_tree":
            return httpx.Response(200, json=TREE)
        body = json.loads(request.content)
        return httpx.Response(200, json={"provision": [{"Id": 1, "ProvisionName": f"{body['chapter_id']}.1.1",
                                                        "ProvisionId": "p1", "ProvisionDate": "2026-01-01"}]})

    return handler, calls


def make_api(tmp_path, handler, force=False):
    settings = Settings(fca_handbook_api_token="secret-token", fca_handbook_api_base="https://api.test")
    manifest = Manifest(tmp_path)
    return HandbookApi(make_client(handler), settings, manifest, force), manifest


def test_handbook_chapter_selection(tmp_path):
    handler, _ = fake_api()
    api, _ = make_api(tmp_path, handler)
    assert api.chapter_ids("PRIN", ["2A"]) == ["prin2a"]
    assert api.chapter_ids("PRIN", None) == ["prin1", "prin2a"]  # deleted chapter skipped
    with pytest.raises(ValueError):
        api.chapter_ids("PRIN", ["7"])
    with pytest.raises(ValueError):
        api.chapter_ids("COBS", None)


def test_handbook_module_fetch_is_idempotent_and_token_not_stored(tmp_path):
    handler, calls = fake_api()
    api, manifest = make_api(tmp_path, handler)
    src = Source(id="PRIN_2A", kind="handbook_api", module="PRIN", chapters=["2A"])
    fetch_handbook_module(api, src)
    manifest.save()
    assert (tmp_path / "handbook" / "PRIN_2A" / "prin2a.json").exists()
    assert [c.url.path for c in calls] == ["/get_all_handbook_tree", "/get_latest_handbook_provisions"]
    assert json.loads(calls[1].content) == {"chapter_id": "prin2a"}
    assert "secret-token" not in (tmp_path / "manifest.json").read_text(encoding="utf-8")

    # Second run with a fresh API object over the saved manifest: no network calls at all.
    api2, _ = make_api(tmp_path, handler)
    api2.manifest = Manifest(tmp_path)
    fetch_handbook_module(api2, src)
    assert len(calls) == 2


def test_chapter_404_is_skipped_and_recorded(tmp_path):
    base_handler, _ = fake_api()

    def handler(request):
        is_chapter_call = request.url.path == "/get_latest_handbook_provisions"
        if is_chapter_call and json.loads(request.content)["chapter_id"] == "prin1":
            return httpx.Response(404, json={"detail": "Not Found"})
        return base_handler(request)

    api, manifest = make_api(tmp_path, handler)
    fetch_handbook_module(api, Source(id="PRIN", kind="handbook_api", module="PRIN"))
    manifest.save()
    saved = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert "prin1" in saved["not_available"]
    assert (tmp_path / "handbook" / "PRIN" / "prin2a.json").exists()


def test_404_is_not_retried(tmp_path):
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(404)

    with pytest.raises(httpx.HTTPStatusError):
        fetch_file(make_client(handler), URL, "x/f.pdf", "X", Manifest(tmp_path))
    assert len(calls) == 1
