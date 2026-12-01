"""Chunk, embed and upload to Azure AI Search.

Phase 1. Run: python -m regdoc.index
- Create the index if missing: searchable `text`, filterable `module`/`section`,
  collection `refs`, `url`, `download_date`, vector field `embedding` (HNSW).
- Embed in batches with retry/backoff; cache embeddings to data/processed/ by chunk hash
  so re-indexing doesn't pay twice.
- Watch the Free tier 50 MB limit: log index size after upload.
"""

from __future__ import annotations


def main() -> None:
    raise NotImplementedError("Phase 1")


if __name__ == "__main__":
    main()
