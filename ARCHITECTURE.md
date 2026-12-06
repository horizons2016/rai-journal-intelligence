# Architecture

```
Next.js (TS, AR/EN, RTL)  ──HTTP/JSON──▶  FastAPI (Python 3.11+)
   [Phase 4]                               ├── matching/   (engine, text, scoring)   ← Phase 1 ✅
                                           ├── connectors/ (OpenAlex, DOAJ, Crossref) ← Phase 1 ✅
                                           ├── registry/   (journal registry, provenance) [Phase 2]
                                           ├── portal/ ops/ experts/ finance/          [Phases 4–7]
                                           └── PostgreSQL 16 + pgvector (Docker)       [Phase 2]
```

## Decisions (ADR log)
| # | Decision | Reason |
|---|---|---|
| 1 | Stateless matching engine first, database later | Gets a working vertical slice before modelling the registry. Results can be cached once the DB exists. |
| 2 | Lexical TF-IDF in pure Python instead of an embedding model in v0.1 | No GPU or paid calls, deterministic, small Docker image. Embeddings come later behind the same interface, after a benchmark. |
| 3 | OpenAlex as the primary corpus | CC0, cross-publisher, all disciplines. Since 2026 it needs an API key and is metered (see DATA_SOURCES.md). |
| 4 | No Scopus/WoS data | Licensed. Fields exist in the model and are reported as `unavailable`. |
| 5 | Anonymous search allowed, rate-limited per IP (in-memory) | Directive §7. The limiter moves to Redis/Postgres when there are multiple instances. |
| 6 | Field-level provenance on every journal fact (`ProvField`) | Directive §10. |
| 7 | Independent of Raseen, RAI Core and the ops app | Directive §2. Integration only via the documented REST API (`/docs`). |

## Runs on
- macOS Apple Silicon: `docker compose up` (multi-arch images) or a plain `uvicorn` virtualenv.
- CI: GitHub Actions, Ubuntu, Python 3.12.
