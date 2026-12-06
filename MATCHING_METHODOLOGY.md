# Matching methodology (v0.1)

Deterministic and explainable. There are **no LLM calls** in the search path.

## Pipeline
1. **Normalize** the title, abstract and keywords (Unicode NFKC, lowercase; Arabic tokens kept).
2. **Concepts.** User keywords come first (authoritative), then salient bigrams from the title and abstract.
3. **Query expansion.** The full title, the keyword set, and keyword pairs (up to 6 queries).
4. **Retrieval.** OpenAlex works search (journal articles, published from the chosen year onward, 100 per query).
5. **Similarity.** TF-IDF cosine between the research input and each retrieved work (title + reconstructed abstract).
6. **Candidates.** Works are grouped by OpenAlex source. Journals with fewer than 2 supporting works are dropped.
7. **Identity and dedup.** Records are merged by ISSN-L.
8. **Enrichment.** For DOAJ journals in the shortlist, the APC is cross-checked with DOAJ (verified or conflicting).
9. **Constraints, applied before ranking.** Each constraint is `eligible`, `unverified` or `ineligible`. Ineligible journals are excluded and counted.
10. **Scoring and ranking.** See below.

## Score components (0–1 each)
| Component | Provisional weight | Computation | When it is missing |
|---|---|---|---|
| Topic similarity | 0.40 | Mean of the top-5 evidence similarities × evidence-volume damping, normalised to the best candidate | never missing |
| Scope / method fit | 0.25 | Overlap between the journal's OpenAlex subfield distribution and the subfields of the 30 works most similar to the query | `null` if the journal has no topic profile |
| Indexing preference | 0.15 | DOAJ membership (the only openly verifiable indexing) | *not applicable* unless the user asks for it |
| Cost / timeline | 0.10 | 1 − 0.5 × APC / budget (within budget) | `null` if the APC is unknown; *not applicable* without a budget |
| Quality indicators | 0.10 | Percentile of OpenAlex 2-yr mean citedness **within the candidate set** | `null` if absent |

**Missing data is neither rewarded nor penalised.** A `null` component's weight is removed and the
remaining weights are renormalised. `data_completeness` = available weight ÷ applicable weight.
*Not applicable* components (no preference given) are excluded from both.

## Outputs (kept separate)
- `match_score` (0–100): topical and preference fit. **It is not a probability of acceptance.**
- `evidence_confidence` (0–1): 0.5 × min(1, n_works/8) + 0.5 × normalised topic similarity.
- `data_completeness` (0–1).
- `eligibility`: eligible / unverified / ineligible.

## Mandatory-cost rule
- APC known and ≤ budget → eligible.
- APC known and > budget, journal fully OA → ineligible.
- APC known and > budget, journal hybrid → unverified (a no-fee subscription route may exist).
- APC unknown → unverified, with an explanation.

## Known limitations (v0.1)
- Lexical similarity only. A local embedding model (e.g. bge-small via ONNX, CPU) is planned behind
  the same interface. It must be benchmarked against the lexical version before it replaces it.
- Scope fit uses OpenAlex topic classification, not the journal's published aims and scope.
- The quality percentile is relative to each result set, not to a field-wide norm.
- The weights are provisional. They are to be tuned on the benchmark set (Precision@5, nDCG@10) once expert relevance judgments exist.
