"""OpenAlex connector (CC0 data; free API, polite pool via mailto).

Docs: https://docs.openalex.org  — works search, sources entity.
"""
from __future__ import annotations

import httpx

from ..config import settings

WORK_FIELDS = ",".join([
    "id", "doi", "title", "publication_year", "relevance_score", "type",
    "abstract_inverted_index", "primary_location", "primary_topic",
])
SOURCE_FIELDS = ",".join([
    "id", "display_name", "issn_l", "issn", "host_organization_name", "homepage_url",
    "is_oa", "is_in_doaj", "apc_usd", "apc_prices", "summary_stats", "topics", "type",
])


class OpenAlexClient:
    def __init__(self, client: httpx.AsyncClient):
        self.http = client
        self.base = settings.openalex_base

    def _params(self, extra: dict) -> dict:
        p = {"mailto": settings.contact_email, **extra}
        if settings.openalex_api_key:
            p["api_key"] = settings.openalex_api_key
        return p

    async def search_works(self, query: str, from_year: int, per_page: int) -> list[dict]:
        r = await self.http.get(f"{self.base}/works", params=self._params({
            "search": query,
            "filter": f"type:article,from_publication_date:{from_year}-01-01,"
                      "primary_location.source.type:journal",
            "per-page": per_page,
            "select": WORK_FIELDS,
        }))
        r.raise_for_status()
        return r.json().get("results", [])

    async def get_sources(self, ids: list[str]) -> list[dict]:
        """Batch-fetch sources (journals) by OpenAlex short id, 50 per request."""
        out: list[dict] = []
        short = [i.rsplit("/", 1)[-1] for i in ids]
        for i in range(0, len(short), 50):
            chunk = short[i:i + 50]
            r = await self.http.get(f"{self.base}/sources", params=self._params({
                "filter": "openalex:" + "|".join(chunk),
                "per-page": 50,
                "select": SOURCE_FIELDS,
            }))
            r.raise_for_status()
            out.extend(r.json().get("results", []))
        return out
