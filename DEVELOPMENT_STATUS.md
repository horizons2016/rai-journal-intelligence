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
| Europe PMC (www.ebi.ac.uk) still blocked; OpenAlex, DOAJ, Crossref, NCBI allowed (6 Dec) | Biomedical evidence source unavailable | Low priority |
| OpenAlex API key | Without a key the daily allowance is small (fine for tuning with the cache; not for 20 cases or production) | Mohammed: free key at openalex.org/settings/api; put it in `.env` (never in chat or Git) |
| Scopus/WoS quartiles are licensed | The quartile filter cannot be verified | Business decision: licence, or show "not available" (current behaviour) |
| No hosting credentials | No staging deployment | Later: choose a host (Namecheap shared hosting cannot run FastAPI; a small VPS is needed) |

## Known defects / limitations
- Lexical similarity only (no embeddings yet). Scope fit is based on OpenAlex topics, not the journals' published aims and scope.
- Elsevier journals are under-represented (no abstracts in OpenAlex).
- The default ranking still includes low-impact venues; an optional citedness floor is available.
- The rate limiter is in-memory (single instance).
- The quality percentile is relative to each result set.

## Definition-of-done tracker (directive §22)
- [x] Real journal search works on live data (v0.2; quality still being tuned)
- [~] Recommendations supported by published research (evidence list implemented)
- [x] Provenance and verification dates on journal metadata
- [x] Missing data clearly identified
- [ ] Compare and save journals · [ ] Request RAI services · [ ] Case management
- [ ] Expert tasks · [ ] Publication tracking · [ ] Confidential data isolation
- [x] Automated tests pass (offline) · [~] Documented · [~] Reproducible env (Docker written, not yet run here)

## Next development action
1. Investigate the Elsevier abstract gap (GIQ, Telecommunications Policy) and Information Systems Management.
2. Add 19 more public benchmark cases from open-access papers in several disciplines, with their actual published journal as one reference point.
3. Phase 2: Postgres schema and migrations (Alembic) for the journal registry with field provenance; cache search results.
4. Phase 4: Next.js portal (AR/EN, RTL): search, results, comparison, saved journals.
