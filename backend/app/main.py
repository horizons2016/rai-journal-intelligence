"""FastAPI entrypoint. OpenAPI docs served at /docs."""
from __future__ import annotations

import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .matching.engine import MatchingEngine
from .models import SearchRequest, SearchResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http = httpx.AsyncClient(
        timeout=settings.http_timeout_s,
        headers={"User-Agent": f"RAI-Journal-Intelligence/0.1 (mailto:{settings.contact_email})"})
    yield
    await app.state.http.aclose()


app = FastAPI(title="RAI Journal Intelligence API", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"],
                   allow_methods=["GET", "POST"], allow_headers=["*"])

_hits: dict[str, deque] = defaultdict(deque)


def _rate_limit(ip: str) -> None:
    q, now = _hits[ip], time.monotonic()
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= settings.rate_limit_per_minute:
        raise HTTPException(429, "Rate limit exceeded; try again in a minute.")
    q.append(now)


@app.get("/health")
async def health():
    return {"status": "ok", "version": app.version}


@app.post("/api/v1/journals/search", response_model=SearchResponse)
async def search(req: SearchRequest, request: Request):
    """Anonymous initial search is allowed (rate-limited); accounts arrive in Phase 4."""
    _rate_limit(request.client.host if request.client else "unknown")
    try:
        return await MatchingEngine(request.app.state.http).search(req)
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Upstream data source unavailable: {type(e).__name__}") from e
