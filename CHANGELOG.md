# Changelog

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
