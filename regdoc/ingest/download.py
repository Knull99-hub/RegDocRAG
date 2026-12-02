"""Fetch FCA sources into data/raw/ and record them in data/raw/manifest.json.

Run:  python -m regdoc.ingest.download            # all sources
      python -m regdoc.ingest.download --only FG22_5 --force

Access rules (D-004): Handbook modules ONLY through the official Handbook API with your own
token; FG22/5 is a PDF on fca.org.uk (allowed by its robots.txt). Honest User-Agent, a
minimum delay between requests, backoff on 429/5xx. Re-running fetches nothing that is
already on disk with a matching sha256.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx

from regdoc.config import DATA_RAW, Settings, Source, get_settings, load_config

USER_AGENT = "regdoc-rag/0.1 (non-commercial research project; FCA Handbook API user)"
LICENCE = "Contains FCA material (c) FCA, reused under the Open Government Licence v3.0"
RETRY_STATUSES = {429, 500, 502, 503, 504}


# ---- Manifest ------------------------------------------------------------------------


@dataclass
class ManifestEntry:
    source_id: str
    url: str
    path: str  # relative to data/raw, forward slashes
    sha256: str
    bytes: int
    fetched_at: str  # ISO-8601 UTC
    licence: str = LICENCE
    request: dict | None = None  # POST body for API calls (never contains the token)


class Manifest:
    def __init__(self, root: Path = DATA_RAW):
        self.root = root
        self.file = root / "manifest.json"
        self.entries: dict[str, ManifestEntry] = {}
        self.not_available: dict[str, str] = {}  # chapter_id -> reason (API had nothing to serve)
        if self.file.exists():
            data = json.loads(self.file.read_text(encoding="utf-8"))
            self.entries = {e["path"]: ManifestEntry(**e) for e in data.get("files", [])}
            self.not_available = data.get("not_available", {})

    def get(self, rel_path: str) -> ManifestEntry | None:
        return self.entries.get(rel_path)

    def put(self, entry: ManifestEntry) -> None:
        self.entries[entry.path] = entry

    @property
    def download_date(self) -> str | None:
        """Date of the most recent fetch: what the UI shows as 'documents downloaded on'."""
        dates = [e.fetched_at for e in self.entries.values()]
        return max(dates)[:10] if dates else None

    def save(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        payload = {
            "download_date": self.download_date,
            "licence": LICENCE,
            "files": [asdict(e) for e in sorted(self.entries.values(), key=lambda e: e.path)],
            "not_available": dict(sorted(self.not_available.items())),
        }
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(self.file)


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


# ---- HTTP ------------------------------------------------------------------------------


class PoliteClient:
    """httpx wrapper: identifies itself, spaces requests out, retries transient failures."""

    def __init__(
        self,
        delay_seconds: float = 2.0,
        max_retries: int = 4,
        headers: dict[str, str] | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep=time.sleep,
    ):
        self.delay = delay_seconds
        self.max_retries = max_retries
        self._sleep = sleep
        self._last = 0.0
        self.client = httpx.Client(
            headers={"User-Agent": USER_AGENT, **(headers or {})},
            timeout=60,
            follow_redirects=True,
            transport=transport,
        )

    def _wait_turn(self) -> None:
        gap = time.monotonic() - self._last
        if gap < self.delay:
            self._sleep(self.delay - gap)
        self._last = time.monotonic()

    def get(self, url: str, **kwargs) -> httpx.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> httpx.Response:
        return self.request("POST", url, **kwargs)

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        for attempt in range(self.max_retries + 1):
            self._wait_turn()
            r = self.client.request(method, url, **kwargs)
            if r.status_code not in RETRY_STATUSES or attempt == self.max_retries:
                r.raise_for_status()
                return r
            retry_after = r.headers.get("Retry-After")
            backoff = float(retry_after) if retry_after and retry_after.isdigit() else 2.0 * 2**attempt
            self._sleep(min(backoff, 120))
        raise AssertionError("unreachable")

    def close(self) -> None:
        self.client.close()


def is_current(manifest: Manifest, rel_path: str) -> bool:
    """File exists on disk and matches the sha256 recorded in the manifest."""
    known = manifest.get(rel_path)
    dest = manifest.root / rel_path
    return bool(known and dest.exists() and sha256_of(dest) == known.sha256)


def fetch_file(
    client: PoliteClient,
    url: str,
    rel_path: str,
    source_id: str,
    manifest: Manifest,
    force: bool = False,
    json_body: dict | None = None,
    headers: dict[str, str] | None = None,
) -> bool:
    """Download url (GET, or POST when json_body is given) to data/raw/<rel_path>.
    Returns True if fetched, False if skipped because the file is already current."""
    if not force and is_current(manifest, rel_path):
        return False
    dest = manifest.root / rel_path
    method = "GET" if json_body is None else "POST"
    r = client.request(method, url, json=json_body, headers=headers)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    tmp.write_bytes(r.content)
    tmp.replace(dest)
    manifest.put(
        ManifestEntry(
            source_id=source_id,
            url=str(r.url),
            path=rel_path,
            sha256=sha256_of(dest),
            bytes=dest.stat().st_size,
            fetched_at=datetime.now(UTC).isoformat(timespec="seconds"),
            request=json_body,
        )
    )
    return True


# ---- Sources ---------------------------------------------------------------------------


def fetch_pdf(client: PoliteClient, src: Source, manifest: Manifest, force: bool) -> None:
    assert src.url
    rel = f"{src.id}/{Path(src.url).name}"
    fetched = fetch_file(client, src.url, rel, src.id, manifest, force)
    print(f"[{src.id}] {'downloaded' if fetched else 'up to date'}: {rel}")


class HandbookApi:
    """Official FCA Handbook API (spec: data/raw/handbook_api_openapi.json; D-004).

    POST /get_all_handbook_tree           {timeline_date?}            -> {generated_at, tree}
    POST /get_latest_handbook_provisions  {chapter_id, timeline_date?} -> {provision: [...]}
    Bearer auth. timeline_date may not be in the past, so we always fetch the current text.
    """

    TREE_PATH = "handbook/tree.json"

    def __init__(self, client: PoliteClient, settings: Settings, manifest: Manifest, force: bool = False):
        self.client = client
        self.base = settings.fca_handbook_api_base.rstrip("/")
        self._auth = {"Authorization": f"Bearer {settings.fca_handbook_api_token.strip()}"}
        self.manifest = manifest
        self.force = force
        self._tree: list[dict] | None = None

    def tree(self) -> list[dict]:
        if self._tree is None:
            fetched = fetch_file(
                self.client, f"{self.base}/get_all_handbook_tree", self.TREE_PATH, "HANDBOOK_TREE",
                self.manifest, self.force, json_body={}, headers=self._auth,
            )
            print(f"[tree] {'downloaded' if fetched else 'up to date'}: {self.TREE_PATH}")
            data = json.loads((self.manifest.root / self.TREE_PATH).read_text(encoding="utf-8"))
            self._tree = data["tree"]
        return self._tree

    def chapter_ids(self, module: str, chapters: list[str] | None) -> list[str]:
        """Chapter entityIds of a sourcebook, e.g. ('PRIN', ['2A']) -> ['prin2a']."""
        code = module.lower()
        for block in self.tree():
            for book in block.get("parts", []):
                if book.get("entityId") == code:
                    ids = [c["entityId"] for c in book.get("parts", []) if not c.get("isDeleted")]
                    if chapters is None:
                        return ids
                    wanted = [f"{code}{ch.lower()}" for ch in chapters]
                    missing = [w for w in wanted if w not in ids]
                    if missing:
                        raise ValueError(f"{module}: chapters not found in Handbook tree: {missing}")
                    return wanted
        raise ValueError(f"Sourcebook {module!r} not found in Handbook tree")

    def fetch_chapter(self, source_id: str, chapter_id: str) -> bool:
        """Returns True if downloaded. A 404 means the API has no provisions for that chapter
        (seen on some schedule / transitional-provision chapters): logged in the manifest, not fatal."""
        rel = f"handbook/{source_id}/{chapter_id}.json"
        try:
            fetched = fetch_file(
                self.client, f"{self.base}/get_latest_handbook_provisions", rel, source_id,
                self.manifest, self.force, json_body={"chapter_id": chapter_id}, headers=self._auth,
            )
        except httpx.HTTPStatusError as e:
            if e.response.status_code != 404:
                raise
            self.manifest.not_available[chapter_id] = f"{source_id}: API returned 404 (no provisions)"
            print(f"[{source_id}] {chapter_id}: no provisions available via API (404), skipped")
            return False
        self.manifest.not_available.pop(chapter_id, None)
        if fetched:
            n = len(json.loads((self.manifest.root / rel).read_text(encoding="utf-8")).get("provision", []))
            if n == 0:
                print(f"[{source_id}] WARNING: {chapter_id} returned no provisions")
        return fetched


def fetch_handbook_module(api: HandbookApi | None, src: Source) -> None:
    if api is None:
        print(f"[{src.id}] skipped: set FCA_HANDBOOK_API_TOKEN in .env (see D-004)")
        return
    assert src.module
    ids = api.chapter_ids(src.module, src.chapters)
    fetched = sum(api.fetch_chapter(src.id, cid) for cid in ids)
    skipped = sum(cid in api.manifest.not_available for cid in ids)
    print(f"[{src.id}] {len(ids)} chapters: {fetched} downloaded, "
          f"{len(ids) - fetched - skipped} up to date, {skipped} not available via API")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--only", nargs="*", help="source ids to fetch (default: all)")
    ap.add_argument("--force", action="store_true", help="re-download even if unchanged on disk")
    args = ap.parse_args(argv)

    cfg = load_config()
    settings = get_settings()
    manifest = Manifest()
    delay = cfg.corpus.request_delay_seconds
    sources = [s for s in cfg.corpus.sources if not args.only or s.id in args.only]

    client = PoliteClient(delay_seconds=delay)
    api = HandbookApi(client, settings, manifest, args.force) if settings.fca_handbook_api_token.strip() else None
    try:
        for src in sources:
            if src.kind == "pdf":
                fetch_pdf(client, src, manifest, args.force)
            else:
                fetch_handbook_module(api, src)
    finally:
        client.close()
        manifest.save()
    print(f"manifest: {manifest.file} (download_date={manifest.download_date})")


if __name__ == "__main__":
    main()
