"""Azure clients built from .env settings (D-006). One place, so retries/timeouts are consistent."""

from __future__ import annotations

from functools import lru_cache

from regdoc.config import Settings, get_settings


def _require(settings: Settings, *names: str) -> None:
    missing = [n for n in names if not getattr(settings, n)]
    if missing:
        names_ = ", ".join(n.upper() for n in missing)
        raise RuntimeError(f"Missing settings in .env: {names_} (see infra/provision.ps1)")


@lru_cache(maxsize=1)
def openai_client():
    from openai import AzureOpenAI

    s = get_settings()
    _require(s, "azure_openai_endpoint", "azure_openai_api_key")
    # The SDK retries 429/5xx with exponential backoff and honours Retry-After.
    return AzureOpenAI(
        azure_endpoint=s.azure_openai_endpoint,
        api_key=s.azure_openai_api_key,
        api_version=s.azure_openai_api_version,
        max_retries=6,
        timeout=60,
    )


def search_index_client():
    from azure.core.credentials import AzureKeyCredential
    from azure.search.documents.indexes import SearchIndexClient

    s = get_settings()
    _require(s, "azure_search_endpoint", "azure_search_api_key")
    return SearchIndexClient(s.azure_search_endpoint, AzureKeyCredential(s.azure_search_api_key))


def search_client(index_name: str | None = None):
    from azure.core.credentials import AzureKeyCredential
    from azure.search.documents import SearchClient

    s = get_settings()
    _require(s, "azure_search_endpoint", "azure_search_api_key")
    credential = AzureKeyCredential(s.azure_search_api_key)
    return SearchClient(s.azure_search_endpoint, index_name or s.azure_search_index, credential)
