# Competitive analysis: journal discovery tools

Status: **initial desk review (Dec 2026)**, built from public documentation and library guides.
Live side-by-side testing with the benchmark set is still pending (see TEST_REPORT.md). Coverage and
features change often, so check each provider before relying on this table.

| Tool | Coverage | Method (as publicly described) | Strengths | Limitations for RAI's users |
|---|---|---|---|---|
| Elsevier Journal Finder | Elsevier journals only | Title/abstract text matching against Elsevier publications | Shows impact metrics, acceptance/speed data, APC for Elsevier titles | Single publisher; neutral comparison is impossible |
| Springer Nature Journal Suggester | Springer, Nature, BMC | Title/abstract matching | Good filters (OA, impact factor, time to decision) | Single publisher |
| Wiley Journal Finder | Wiley journals | Title/abstract matching | Integrated with Wiley submission | Single publisher |
| Taylor & Francis Journal Suggester | T&F journals | Title/abstract matching | Strong humanities and social-science coverage | Single publisher |
| Clarivate Manuscript Matcher (Master Journal List / EndNote) | Web of Science Core Collection | Trained per-journal classifiers using title, abstract and citations (Clarivate, BIR 2017 paper) | Cross-publisher; shows JIF, quartile, category rank; 2–10 results | Only WoS-indexed journals; JCR metrics need a subscription; the method is a black box |
| JANE (Erasmus MC) | PubMed/MEDLINE, past 10 years | Finds the ~50 most similar articles, then aggregates by journal | Transparent evidence (shows the similar articles); free | Biomedicine only |
| B!son (TIB/SLUB) | DOAJ open-access journals | Semantic + bibliometric (reference) matching | Cross-publisher, OA-focused, open | OA journals only |

## Where RAI can be different (design implications applied)

1. **Cross-publisher and neutral.** No publisher steers results (unlike the first four tools).
2. **Evidence-first, like JANE, for all disciplines.** Every recommendation lists the published articles behind it, with DOIs.
3. **Separated outputs.** Match score, evidence confidence, data completeness and eligibility are kept apart. No tool above separates them.
4. **Honest about missing data.** Unknown APCs and indexing are marked *unverified*. They are never treated as passes.
5. **Hard constraints before ranking** (budget, OA, DOAJ) with a per-journal explanation.
6. **Arabic/English** interface and the GCC research context, which none of the tools target.
7. **A bridge to managed services** (RAI's publishing team). The tools above stop at the recommendation.

## Licensing notes
- We do not scrape publisher tools or reuse their algorithms. This review uses their public descriptions only.
- WoS/JCR and Scopus/SJR quartiles are licensed data. They are shown only if RAI obtains a licence (see DATA_SOURCES.md).
