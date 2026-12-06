"""OpenAlex connector (CC0 data; API key required for production since Feb 2026).

Docs: https://developers.openalex.org
Calls used per search (v0.2): phrase group_by counts, works retrieval, evidence-in-candidates,
one batched sources lookup. Each response carries meta.cost_usd, which we accumulate.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import httpx

from ..config import settings

WORK_FIELDS = ",".join([
    "id", "doi", "title", "publication_year", "relevance_score", "type",
    "abstract_inverted_index", "primary_location", "primary_topic",
])
SOURCE_FIELDS = ",".join([
    "id", "display_name", "issn_l", "issn", "host_organization_name", "homepage_url",
    "is_oa", "is_in_doaj", "apc_usd", "apc_prices", "summary_stats", "topics", "type",
    "works_count",
])


def _phrase(q: str) -> str:
    q = q.replace('"', "").strip()
    return f'"{q}"' if " " in q else q


class OpenAlexClient:
    def __init__(self, client: httpx.AsyncClient):
        self.http = client
        self.base = settings.openalex_base
        self.cost_usd = 0.0
        self.calls = 0
        # Dev-only response cache (RJI_HTTP_CACHE_DIR) so tuning runs don't spend API budget.
        cache = os.environ.get("RJI_HTTP_CACHE_DIR")
        self.cache = Path(cache) if cache else None

    def _params(self, extra: dict) -> dict:
        p = {"mailto": settings.contact_email, **extra}
        if settings.openalex_api_key:
            p["api_key"] = settings.openalex_api_key
        return p

    async def _get(self, path: str, params: dict) -> dict:
        key_params = {k: v for k, v in params.items() if k != "api_key"}
        if self.cache:
            h = hashlib.sha1(json.dumps([path, key_params], sort_keys=True).encode()).hexdigest()
            f = self.cache / f"{h}.json"
            if f.exists():
                return json.loads(f.read_text())
        r = await self.http.get(f"{self.base}{path}", params=self._params(params))
        r.raise_for_status()
        data = r.json()
        self.calls += 1
        self.cost_usd += float((data.get("meta") or {}).get("cost_usd") or 0)
        if self.cache:
            self.cache.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(data))
        return data

    @staticmethod
    def _base_filter(from_year: int) -> str:
        return (f"type:article,from_publication_date:{from_year}-01-01,"
                "primary_location.source.type:journal")

    async def search_works(self, query: str, from_year: int, per_page: int,
                           source_ids: list[str] | None = None, relevance: bool = False,
                           field_ids: list[str] | None = None) -> list[dict]:
        """relevance=True: lenient ranked full-text search (good for free text such as a title).
        Otherwise: strict boolean title/abstract filter (good for concept combinations)."""
        flt = self._base_filter(from_year)
        params = {"per-page": per_page, "select": WORK_FIELDS}
        if relevance:
            params["search"] = query
        else:
            flt += f",title_and_abstract.search:{query}"
        if source_ids:
            flt += ",primary_location.source.id:" + "|".join(s.rsplit("/", 1)[-1] for s in source_ids)
        if field_ids:
            flt += ",primary_topic.field.id:" + "|".join(f.rsplit("/", 1)[-1] for f in field_ids)
        params["filter"] = flt
        data = await self._get("/works", params)
        return data.get("results", [])

    async def source_counts(self, query: str, from_year: int, top: int = 100,
                            raw: bool = False, field_ids: list[str] | None = None,
                            topic_ids: list[str] | None = None) -> tuple[dict[str, int], int]:
        """Per-journal article counts for a title/abstract query across all of OpenAlex,
        plus the total number of matching articles (used to measure how generic a concept is)."""
        flt = self._base_filter(from_year)
        if query:
            flt += f",title_and_abstract.search:{query if raw else _phrase(query)}"
        if topic_ids:
            flt += ",primary_topic.id:" + "|".join(t.rsplit("/", 1)[-1] for t in topic_ids)
        if field_ids:
            flt += ",primary_topic.field.id:" + "|".join(f.rsplit("/", 1)[-1] for f in field_ids)
        data = await self._get("/works", {"filter": flt, "group_by": "primary_location.source.id",
                                          "per-page": top})
        counts = {g["key"]: g["count"] for g in data.get("group_by", []) if g.get("key")}
        return counts, int((data.get("meta") or {}).get("count") or 0)

    async def get_sources(self, ids: list[str]) -> list[dict]:
        """Batch-fetch sources (journals) by OpenAlex short id, 50 per request."""
        out: list[dict] = []
        short = sorted({i.rsplit("/", 1)[-1] for i in ids})
        for i in range(0, len(short), 50):
            chunk = short[i:i + 50]
            data = await self._get("/sources", {"filter": "openalex:" + "|".join(chunk),
                                                "per-page": 50, "select": SOURCE_FIELDS})
            out.extend(data.get("results", []))
        return out
