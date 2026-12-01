"""Fetch FCA sources into data/raw/<source_id>/ with a manifest (URL, date, sha256).

Phase 1. Run: python -m regdoc.ingest.download

Requirements:
- Check the FCA site terms / robots.txt first; record the outcome in docs/decisions/.
- Rate-limit (config.corpus.request_delay_seconds) and send an honest generic User-Agent.
- Idempotent: skip files whose sha256 already matches the manifest.
- Write data/raw/manifest.json with download_date so the UI can show it.
"""

from __future__ import annotations


def main() -> None:
    raise NotImplementedError("Phase 1: implement FCA download (see docs/PLAN.md)")


if __name__ == "__main__":
    main()
