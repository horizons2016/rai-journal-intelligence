"""Crossref connector — journal identity check by ISSN and DOI validation.

Crossref metadata is open (facts not copyrightable; abstracts excluded from reuse).
https://api.crossref.org/swagger-ui/index.html
"""
from __future__ import annotations

import httpx

from ..config import settings


class CrossrefClient:
    def __init__(self, client: httpx.AsyncClient):
        self.http = client

    async def journal(self, issn: str) -> dict | None:
        r = await self.http.get(f"{settings.crossref_base}/journals/{issn}",
                                params={"mailto": settings.contact_email})
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json().get("message")

    async def doi_exists(self, doi: str) -> bool:
        doi = doi.replace("https://doi.org/", "")
        r = await self.http.get(f"{settings.crossref_base}/works/{doi}",
                                params={"mailto": settings.contact_email})
        return r.status_code == 200
