# RAI Journal Intelligence

An evidence-based, cross-publisher journal recommendation platform by **RAI Technologies**.
It is independent of Raseen, RAI Statistical Intelligence Core and Smart Decisions, and integrates
with them only through its documented API.

> Status: **v0.1, Phase 1.** The matching engine and API work and are tested offline. Live
> benchmarking is waiting on network access (see DEVELOPMENT_STATUS.md). The web portal is not built yet.

## Quick start (macOS / Linux)
```bash
cp .env.example .env            # add your free OpenAlex API key + contact email
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -q                        # offline tests (synthetic data)
uvicorn app.main:app --reload    # API at http://localhost:8000/docs
```
Or with Docker: `docker compose up --build`.

### Try a search
```bash
curl -s localhost:8000/api/v1/journals/search -H 'content-type: application/json' -d '{
  "title": "Monetizing Data Through Collaborative Ecosystems in Oman",
  "abstract": "This study explores opportunities, barriers and governance mechanisms for data monetization...",
  "keywords": ["Data monetization","Data sharing","Digital economy","Governance"],
  "max_apc_usd": 1500, "access_model": "any"}'
```

### Run the live benchmark
```bash
cd backend && python ../benchmark/run_benchmark.py
```

## Documents
[PRODUCT_REQUIREMENTS](PRODUCT_REQUIREMENTS.md) · [ARCHITECTURE](ARCHITECTURE.md) ·
[DATA_SOURCES](DATA_SOURCES.md) · [MATCHING_METHODOLOGY](MATCHING_METHODOLOGY.md) ·
[DEVELOPMENT_STATUS](DEVELOPMENT_STATUS.md) · [SECURITY](SECURITY.md) · [TEST_REPORT](TEST_REPORT.md) ·
[CHANGELOG](CHANGELOG.md) · [AGENTS](AGENTS.md) · [Competitive analysis](docs/COMPETITIVE_ANALYSIS.md) ·
API: OpenAPI at `/docs` and `/openapi.json`.

Data: OpenAlex (CC0), DOAJ, Crossref. Match scores are **not** probabilities of acceptance.
