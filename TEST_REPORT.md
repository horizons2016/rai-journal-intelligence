# Test report

## 2026-12-06, v0.1.0, branch `feat/phase1-matching-core`

### Automated tests (offline, synthetic data): **7 passed, 0 failed** (v0.2)
Environment: Python 3.13, FastAPI 0.165, httpx 0.29, respx (HTTP mocked).

| Test | Verifies |
|---|---|
| end_to_end_ranking_and_constraints | Off-topic journal ranks below on-topic; fully-OA journal with verified APC over budget is excluded; disclaimer present |
| missing_apc_is_unverified_not_assumed | Unknown APC gives `unverified` eligibility, `unavailable` field, null cost component, completeness < 1; Scopus quartile `unavailable` |
| verified_apc_and_evidence | DOAJ-verified APC carries provenance and timestamp; evidence works with DOIs; score in 0–100 |
| combine_excludes_missing_weight | Missing data neither rewarded nor penalised; non-applicable components excluded |
| text_helpers | Abstract reconstruction, concept extraction, stopwords, Arabic tokenisation |
| validation_rejects_bad_input | 422 on invalid input |
| min_citedness_constraint_and_cost_reported | Optional impact floor excludes journals below it; API calls and cost are reported |

**These tests check engine logic only. They say nothing about recommendation quality.**

### Live run 1: B01 Oman data monetization (2026-12-06 22:12 GST, no OpenAlex key)
Real data from OpenAlex and DOAJ. Latency 2.24 s; 7 OpenAlex calls (est. USD 0.006); 473 works; 43 candidate journals; 10 excluded as ineligible.

Comparison journals (evaluation candidates, not ground truth): **Electronic Markets ranked #5**
(unverified: optional APC USD 3,590, hybrid). Government Information Quarterly, Telecommunications Policy,
Information Systems Management and Data & Policy did **not** appear in the top 15.

Top 5: J. of Open Innovation: Technology, Market and Complexity (eligible, APC USD 1,250, DOAJ);
Ekonomika i Upravlenie; Communications of the AIS; Administrative Sciences; Electronic Markets.

**Assessment: not good enough yet.** Defects found:
1. Thin evidence: only 2–4 supporting works per journal, so retrieval recall is too low (6 queries × 100).
2. Low-impact venues rank high on topical similarity alone (e.g. rank 2 with 2-yr citedness 0.31).
3. Scope-fit values are low and noisy across the board.
No Precision@5 / nDCG@10 is computed: there are no expert relevance judgments yet.

### Not yet tested
Security and authorization (no auth yet), Arabic/English UI (no UI yet), metadata accuracy against
official journal sites, DOI validity, comparison with external tools.

### Live run 2: B01 with engine v0.2 (2026-12-06, no OpenAlex key, dev response cache)
Real OpenAlex and DOAJ data. 58 candidate journals; about 13 OpenAlex calls ≈ USD 0.012 per uncached search.

| Comparison journal | v0.1 rank | v0.2 rank | Note |
|---|---|---|---|
| Electronic Markets | 5 | **1** (score 79.7) | hybrid; optional APC USD 3,590, so cost is *unverified* |
| Data & Policy | not found | excluded | 2nd-best topical fit, but fully OA with APC USD 3,550 (OpenAlex) > budget, so correctly *ineligible* |
| Government Information Quarterly | not found | not found | Elsevier, no abstracts in OpenAlex (see limitations) |
| Telecommunications Policy | not found | not found | Elsevier, same issue |
| Information Systems Management | not found | not found | not investigated yet |

With `min_two_year_citedness = 1`, low-impact venues drop out of the top 10. The top 3 become Electronic Markets,
IEEE Transactions on Engineering Management, and Journal of Open Innovation (eligible, DOAJ-verified APC USD 1,250).

**Defects fixed in v0.2:** title retrieval returned 0 works under the strict filter; generic keywords
dominated volume; health-data journals crowded in (now field-restricted); an early topic-only cut dropped
eligible, high-impact journals.

**Still open:** the Elsevier abstract gap; low-impact venues in the default ranking (mitigated only by the
optional filter); a single benchmark case; no expert judgments, so Precision@5 / nDCG@10 are not computed.
