# Data sources

| Source | Used for | Licence of data | Access / cost (checked Dec 2026) | Status in code |
|---|---|---|---|---|
| **OpenAlex** | Article retrieval (evidence), journal (source) metadata, OA/DOAJ flags, APC (aggregated), 2-yr mean citedness, h-index, topics | CC0 | **API key required since 13 Feb 2026.** Usage-based pricing: free key = USD 1/day of usage; search ≈ USD 0.001/call, list/filter ≈ USD 0.0001/call; prepaid top-ups available. | `connectors/openalex.py`, primary |
| **DOAJ** | APC cross-check, OA licence, DOAJ membership | Journal metadata CC0 | Free public API, no key for search | `connectors/doaj.py`, enrichment of the shortlist |
| **Crossref** | Journal identity by ISSN, DOI validation | Metadata open (facts); abstracts excluded from reuse | Free; polite pool via `mailto` | `connectors/crossref.py`, not yet wired into ranking |
| Europe PMC / PubMed (E-utilities) | Biomedical evidence retrieval | Varies; metadata generally open | Free; NCBI key recommended | Planned (Phase 2) |
| Scopus / SJR quartiles | Quartiles, CiteScore | **Licensed** | Requires an Elsevier agreement | **Not used.** Reported as `unavailable` |
| Web of Science / JCR | JIF, quartile, WoS indexing | **Licensed** | Requires a Clarivate agreement | **Not used.** Reported as `unavailable` |
| Official journal websites | Aims & scope, submission URL, charges | Copyright of publisher | Manual verification by RAI staff (Registry, Phase 2) | Planned |

## Cost per search (estimate, not yet measured live)
One search = up to 6 OpenAlex search calls + 1 source list call ≈ **USD 0.006**.
The free daily allowance covers about 160 searches/day. DOAJ calls are free.
The live figure will be measured and recorded in TEST_REPORT.md.

## Rules
- An LLM is never a source of journal facts.
- Every stored field carries `source`, `source_url`, `retrieved_at` and `status`.
- Credentials (`RJI_OPENALEX_API_KEY`) live in `.env`, which is never committed.
- Attribution: "Data from OpenAlex (CC0), DOAJ, Crossref" is shown in the UI footer.
