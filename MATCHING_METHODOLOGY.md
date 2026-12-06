# Matching methodology (v0.2)

Deterministic and explainable. There are **no LLM calls** in the search path.

## Pipeline
1. **Normalize** the input and **extract concepts**. User keywords come first (authoritative), then salient bigrams from the title and abstract.
2. **Stage 1 (parallel):**
   - The total OpenAlex article count for each concept phrase, which measures how generic it is (e.g. "governance" ≈ 440k, "data monetization" ≈ 140).
   - Lenient relevance retrieval (OpenAlex `search`) for the title and for the keyword string.
3. **Research-field profile.** The OpenAlex *fields* and *topics* of the 40 works most similar to the input (TF-IDF cosine). Up to 3 fields, covering ≈80% of those works.
4. **Core vs context concepts.** Core = the 2 most specific **user** keywords with at least 100 articles behind them. Context = the other concepts with at least 100 articles. Generic terms never drive results on their own.
5. **Stage 2, topical volume per journal**, restricted to the research fields (OpenAlex `group_by=primary_location.source.id`):
   - core concepts (weight 0.5)
   - each core × context co-occurrence (weight 1.0)
   - the topic classification (weight 1.0). This works for publishers that withhold abstracts.
6. **Evidence.** Strict concept retrieval inside the top journals, so each candidate has real supporting articles.
7. **Identity and dedup** by ISSN-L. Non-journal sources (repositories, preprint servers) are removed.
8. **Enrichment.** For DOAJ journals, the APC is cross-checked with DOAJ (verified or conflicting).
9. **Constraints, applied before ranking:** cost, OA, DOAJ, and an optional minimum 2-yr citedness. Each is `eligible`, `unverified` or `ineligible`. Ineligible journals are excluded and counted.
10. **All candidates are scored** (up to 120). There is no early topic-only cut, which in v0.2-dev dropped eligible, high-impact journals.

## Topic similarity (0–1)
0.4 × absolute topical volume + 0.3 × concentration (topical articles ÷ the journal's total output, log-scaled)
+ 0.3 × mean similarity of the 3 best evidence articles. Each part is normalised to the best candidate.

## Score components
| Component | Provisional weight | Computation | When it is missing |
|---|---|---|---|
| Topic similarity | 0.40 | see above | never missing |
| Scope / method fit | 0.25 | Overlap between the journal's OpenAlex subfield distribution and the query's subfield profile | `null` |
| Indexing preference | 0.15 | DOAJ membership (the only openly verifiable indexing) | *not applicable* unless requested |
| Cost / timeline | 0.10 | 1 − 0.5 × APC / budget | `null` if the APC is unknown; *not applicable* without a budget |
| Quality indicators | 0.10 | log(1 + 2-yr mean citedness) / log(9), capped at 1. **Absolute scale** (v0.1 used a within-result percentile) | `null` |

Missing data is neither rewarded nor penalised: its weight is removed and reported in `data_completeness`.

## Outputs (kept separate)
`match_score` (0–100, **not** an acceptance probability) · `evidence_confidence` · `data_completeness` · `eligibility`.

## Known limitations
- **Open-data bias:** Elsevier abstracts are not in OpenAlex, so Elsevier journals (e.g. Government
  Information Quarterly, Telecommunications Policy) are under-represented in concept matching. The topic
  classification partly compensates, but not fully. Candidate fix: licensed Scopus/Elsevier data, or
  RAI-curated journal scope profiles in the Registry.
- Lexical similarity only. Local embeddings are still planned and will be benchmarked before adoption.
- The weights are provisional. They need expert relevance judgments before they can be tuned.
