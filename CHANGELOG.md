# Changelog

## [0.2.0] - 2026-12-06
### Changed
- Matching engine v0.2: concept specificity, core/context co-occurrence, field-restricted topical volume
  (OpenAlex group_by), topic-classification volume, evidence retrieval inside candidates, absolute quality scale,
  scoring all candidates.
### Added
- Optional `min_two_year_citedness` constraint. `api_calls` / `api_cost_usd` in responses.
- Dev response cache (`RJI_HTTP_CACHE_DIR`). Live benchmark runs 1–2 recorded in TEST_REPORT.md.
### Fixed
- Title retrieval returned no works under the strict filter (now uses relevance search).

## [0.1.0] - 2026-12-06 (branch `feat/phase1-matching-core`)
### Added
- FastAPI service with `POST /api/v1/journals/search`, `GET /health`, and OpenAPI docs.
- Matching engine: concept extraction, query expansion, OpenAlex retrieval, TF-IDF similarity,
  journal aggregation, ISSN-L dedup, scope fit, hard constraints, explainable scoring, evidence lists.
- Connectors: OpenAlex (works, sources), DOAJ (APC cross-check), Crossref (ISSN, DOI).
- Field-level provenance model (`ProvField`) and Scopus/WoS fields explicitly marked unavailable.
- Separated outputs: match score, evidence confidence, data completeness, eligibility.
- Offline test suite (6 tests, synthetic data), CI workflow, Dockerfile, docker-compose (Postgres + pgvector).
- Benchmark runner and the first case (Oman data monetization).
- Docs: architecture, data sources, methodology, competitive analysis, security, status.
