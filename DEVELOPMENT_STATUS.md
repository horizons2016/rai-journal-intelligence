# Development status

**Updated:** 2026-12-06 · **Phase:** 1 (repository and architecture), with the Phase 3 matching core pulled forward as the vertical slice
**Branch:** `feat/phase1-matching-core` → PR into `main`

## Completed
- Repository governance files, CI, Docker, env template.
- Matching engine v0.1 and its REST API (offline-tested, 6/6).
- Connectors: OpenAlex, DOAJ (wired); Crossref (client only).
- Desk review of competing tools (docs/COMPETITIVE_ANALYSIS.md).

## Genuine blockers
| Blocker | Impact | Who / fix |
|---|---|---|
| Sandbox network blocks OpenAlex, DOAJ, Crossref, Europe PMC, NCBI | No live search or benchmark from the cloud workspace | Mohammed: allow the domains in claude.ai Settings → Capabilities, **or** run locally on the Mac |
| OpenAlex API key (required since Feb 2026) | Live runs need `RJI_OPENALEX_API_KEY` | Mohammed: free key at openalex.org/settings/api; put it in `.env` (never in chat or Git) |
| Scopus/WoS quartiles are licensed | The quartile filter cannot be verified | Business decision: licence, or show "not available" (current behaviour) |
| No hosting credentials | No staging deployment | Later: choose a host (Namecheap shared hosting cannot run FastAPI; a small VPS is needed) |

## Known defects / limitations
- Lexical similarity only (no embeddings yet). Scope fit is based on OpenAlex topics, not the journals' published aims and scope.
- The rate limiter is in-memory (single instance).
- The quality percentile is relative to each result set.

## Definition-of-done tracker (directive §22)
- [~] Real journal search: code done; live run blocked
- [~] Recommendations supported by published research (evidence list implemented)
- [x] Provenance and verification dates on journal metadata
- [x] Missing data clearly identified
- [ ] Compare and save journals · [ ] Request RAI services · [ ] Case management
- [ ] Expert tasks · [ ] Publication tracking · [ ] Confidential data isolation
- [x] Automated tests pass (offline) · [~] Documented · [~] Reproducible env (Docker written, not yet run here)

## Next development action
1. Once network and key are available: run `benchmark/run_benchmark.py` on B01 and record real results.
2. Add 19 more public benchmark cases from open-access papers in several disciplines, with their actual published journal as one reference point.
3. Phase 2: Postgres schema and migrations (Alembic) for the journal registry with field provenance; cache search results.
4. Phase 4: Next.js portal (AR/EN, RTL): search, results, comparison, saved journals.
