"""DOAJ connector — used to cross-check APC and OA status by ISSN.

DOAJ journal metadata is CC0 (article metadata CC BY-SA). https://doaj.org/api/docs
"""
from __future__ import annotations

import httpx

from ..config import settings


class DoajClient:
    def __init__(self, client: httpx.AsyncClient):
        self.http = client

    async def journal_by_issn(self, issn: str) -> dict | None:
        r = await self.http.get(f"{settings.doaj_base}/search/journals/issn:{issn}")
        if r.status_code == 404:
            return None
        r.raise_for_status()
        res = r.json().get("results", [])
        return res[0] if res else None

    @staticmethod
    def apc_usd(record: dict) -> tuple[bool | None, float | None, str | None]:
        """Returns (has_apc, max_price_in_usd_if_listed_in_usd, raw_currency)."""
        apc = (record.get("bibjson") or {}).get("apc") or {}
        has = apc.get("has_apc")
        prices = apc.get("max") or []
        for p in prices:
            if p.get("currency") == "USD":
                return has, float(p.get("price")), "USD"
        if prices:
            return has, None, prices[0].get("currency")
        return has, (0.0 if has is False else None), None
