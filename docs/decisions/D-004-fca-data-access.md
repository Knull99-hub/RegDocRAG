# D-004: How we get FCA data (terms, licence, access)
Date: 2026-12-02 · Status: accepted

## Context
The README planned to "download FCA pages by script". Checks on 2026-12-02 found:
- `handbook.fca.org.uk` is now a JavaScript (Angular) app. Every URL, including `/robots.txt`, returns the same empty app shell, so HTML scraping would need a headless browser.
- The [Handbook terms of use](https://handbook.fca.org.uk/footer-widget/terms-and-conditions), clause 35.3, forbid any "scraper, robot, bot, spider, crawler … to access, acquire, copy, or monitor any portion of the website … without Our prior written consent, **other than by access to the API Data through the API**."
- The FCA launched an official, free **Handbook API** on 2026-08-06 ([FCA blog](https://www.fca.org.uk/news/blogs/making-compliance-simpler-opening-fca-handbook-new-api)). It needs a free account and a personal API token, gives structured access to the Handbook, Technical Standards and Glossary, includes current and future rule versions, and explicitly names "supporting AI solutions" as a use.
- Licence (clauses 25–26): Handbook content may be reused under the **Open Government Licence v3.0**, acknowledged as "© FCA".
- Other API terms: use only our own token and username (14.1); respect API limits (14.2); don't hide our identity (17); keep the token secure (15.1); delete data if access is revoked (13.3).
- `www.fca.org.uk/robots.txt` allows `/publication/`, so FG22/5 (a PDF on fca.org.uk, not part of the Handbook site) can be fetched directly.

## Options
- A: Scrape the Handbook website with a headless browser. **Rejected:** breaches clause 35.3.
- B: Copy text by hand. Rejected: doesn't scale and isn't reproducible.
- C: Official Handbook API for PRIN 2A, DISP and CONC; direct download for the FG22/5 PDF.

## Decision
**C.**
- Handbook modules come from the API with your personal token (`FCA_HANDBOOK_API_TOKEN` in `.env`, never committed, never logged).
- An honest User-Agent (`regdoc-rag/0.1 …`), at most one request every `request_delay_seconds`, retry with backoff on 429/5xx, honouring `Retry-After`.
- Every file is recorded in `data/raw/manifest.json` (URL, sha256, size, fetch time, licence), so runs are reproducible and re-runs fetch nothing.
- We still don't commit raw data, for size and freshness (the manifest is enough to rebuild), even though the OGL would allow it.
- The UI and README credit "Contains FCA Handbook material © FCA, reused under the Open Government Licence v3.0".
- **No more automated requests to `handbook.fca.org.uk` pages**, including during development. One page (the terms) was fetched once, through a rendering service, to read the terms themselves.

## Consequences
- Implemented 2026-12-02 (`regdoc/ingest/download.py`). The API spec (bearer auth, 5 POST endpoints) is saved locally at `data/raw/handbook_api_openapi.json`. We use `get_all_handbook_tree` once, then `get_latest_handbook_provisions` per chapter.
- Some chapters return 404 (no provisions served; so far only `dispsch4` "Powers Exercised"). They are recorded under `not_available` in the manifest and are not fatal.
- `timeline_date` **cannot be in the past**: no historical versions, so the corpus is "as of the download date". A *future* date returns rules made but not yet in force, which could give us clean temporal canaries (D-001). Decide in Phase 2.
- README §5 (corpus) and §11 (licence) updated.
