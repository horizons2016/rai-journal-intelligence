# Test report

## 2026-12-06, v0.1.0, branch `feat/phase1-matching-core`

### Automated tests (offline, synthetic data): **6 passed, 0 failed**
Environment: Python 3.13, FastAPI 0.165, httpx 0.29, respx (HTTP mocked).

| Test | Verifies |
|---|---|
| end_to_end_ranking_and_constraints | Off-topic journal ranks below on-topic; fully-OA journal with verified APC over budget is excluded; disclaimer present |
| missing_apc_is_unverified_not_assumed | Unknown APC gives `unverified` eligibility, `unavailable` field, null cost component, completeness < 1; Scopus quartile `unavailable` |
| verified_apc_and_evidence | DOAJ-verified APC carries provenance and timestamp; evidence works with DOIs; score in 0–100 |
| combine_excludes_missing_weight | Missing data neither rewarded nor penalised; non-applicable components excluded |
| text_helpers | Abstract reconstruction, concept extraction, stopwords, Arabic tokenisation |
| validation_rejects_bad_input | 422 on invalid input |

**These tests check engine logic only. They say nothing about recommendation quality.**

### Live benchmark: **NOT RUN**
Blocker: the development sandbox's network allowlist blocks api.openalex.org, doaj.org,
api.crossref.org and www.ebi.ac.uk. Also, OpenAlex has required an API key since Feb 2026.
No Precision@5, Recall@10, nDCG@10, latency or cost-per-search figures exist yet. None are claimed.

### Not yet tested
Security and authorization (no auth yet), Arabic/English UI (no UI yet), metadata accuracy against
official journal sites, DOI validity, comparison with external tools.
