"""RAI Journal Matching Core — evidence-based, explainable, deterministic.

Pipeline (numbers match the directive, section 8):
 1 normalize input → 2 extract concepts → 3 expand into query set → 5 lexical retrieval
 of published works (OpenAlex relevance) → 6 related articles → 7 candidate journals
 → 8/9 identity + dedup by OpenAlex source id / ISSN-L → 10 scope fit → 11 hard
 constraints → 12 explainable ranking → 13 evidence → 14 confidence & completeness.
"""
from __future__ import annotations

import asyncio
import itertools
import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field

import httpx

from ..config import settings
from ..connectors import DoajClient, OpenAlexClient
from ..models import (AccessModel, ConstraintCheck, EligibilityStatus, EvidenceWork, FieldStatus,
                      JournalRecord, ProvField, Recommendation, ScoreBreakdown, SearchRequest,
                      SearchResponse)
from .text import TfidfSpace, extract_concepts, reconstruct_abstract, tokens

OA = "OpenAlex"


@dataclass
class Candidate:
    source_id: str
    works: list[tuple[dict, float]] = field(default_factory=list)  # (work, similarity)
    source: dict | None = None
    doaj: dict | None = None


def build_queries(req: SearchRequest, concepts: list[str]) -> list[str]:
    qs = [req.title]
    kws = [k for k in concepts[: max(2, len(req.keywords))]]
    if kws:
        qs.append(" ".join(kws[:4]))
    for a, b in itertools.combinations(kws[:4], 2):
        qs.append(f"{a} {b}")
    seen, out = set(), []
    for q in qs:
        key = q.lower().strip()
        if key and key not in seen:
            seen.add(key)
            out.append(q)
    return out[: settings.max_queries]


def _oa_source_url(sid: str) -> str:
    return f"{settings.openalex_base}/sources/{sid.rsplit('/', 1)[-1]}"


def journal_record(c: Candidate) -> JournalRecord:
    s = c.source or {}
    url = _oa_source_url(c.source_id)
    stats = s.get("summary_stats") or {}
    subfields = Counter()
    for t in (s.get("topics") or [])[:25]:
        sf = ((t.get("subfield") or {}).get("display_name"))
        if sf:
            subfields[sf] += t.get("count", 1)

    # APC: OpenAlex aggregates DOAJ/OpenAPC; DOAJ record (if fetched) is the primary check.
    apc = ProvField.of(s.get("apc_usd"), OA, url, FieldStatus.unverified)
    if c.doaj is not None:
        has, usd, cur = DoajClient.apc_usd(c.doaj)
        durl = f"https://doaj.org/toc/{s.get('issn_l')}"
        if usd is not None:
            status = FieldStatus.verified
            if apc.value is not None and abs(apc.value - usd) > 1:
                status = FieldStatus.conflicting
            apc = ProvField.of(usd, "DOAJ", durl, status)
        elif has is True and cur:
            apc = ProvField(status=FieldStatus.unverified, source=f"DOAJ (APC listed in {cur}, not USD)",
                            source_url=durl, retrieved_at=apc.retrieved_at)

    return JournalRecord(
        openalex_id=c.source_id,
        name=ProvField.of(s.get("display_name"), OA, url),
        issn_l=ProvField.of(s.get("issn_l"), OA, url),
        issns=ProvField.of(s.get("issn"), OA, url),
        publisher=ProvField.of(s.get("host_organization_name"), OA, url, FieldStatus.unverified),
        homepage=ProvField.of(s.get("homepage_url"), OA, url, FieldStatus.unverified),
        is_oa=ProvField.of(s.get("is_oa"), OA, url, FieldStatus.unverified),
        in_doaj=ProvField.of(s.get("is_in_doaj"), OA, url) if s.get("is_in_doaj") is not None
        else ProvField(source=OA),
        apc_usd=apc,
        two_year_mean_citedness=ProvField.of(stats.get("2yr_mean_citedness"), OA, url),
        h_index=ProvField.of(stats.get("h_index"), OA, url),
        fields=ProvField.of([k for k, _ in subfields.most_common(5)], OA, url),
    )


def check_constraints(req: SearchRequest, j: JournalRecord) -> list[ConstraintCheck]:
    checks: list[ConstraintCheck] = []
    E = EligibilityStatus
    if req.max_apc_usd is not None:
        apc = j.apc_usd.value
        if apc is None:
            checks.append(ConstraintCheck(constraint=f"Mandatory cost ≤ USD {req.max_apc_usd:,.0f}",
                status=E.unverified,
                detail="No verifiable mandatory-charge data. Subscription/hybrid journals often "
                       "charge nothing for non-OA publication, but this is not verified."))
        elif apc <= req.max_apc_usd:
            checks.append(ConstraintCheck(constraint=f"Mandatory cost ≤ USD {req.max_apc_usd:,.0f}",
                status=E.eligible, detail=f"APC USD {apc:,.0f} ({j.apc_usd.source})"))
        elif j.is_oa.value is True:
            checks.append(ConstraintCheck(constraint=f"Mandatory cost ≤ USD {req.max_apc_usd:,.0f}",
                status=E.ineligible, detail=f"Fully OA journal with APC USD {apc:,.0f} ({j.apc_usd.source})"))
        else:
            checks.append(ConstraintCheck(constraint=f"Mandatory cost ≤ USD {req.max_apc_usd:,.0f}",
                status=E.unverified,
                detail=f"Optional OA APC is USD {apc:,.0f}; journal is not fully OA, so a "
                       "no-fee subscription route may exist (not verified)."))
    if req.access_model == AccessModel.open_access:
        v = j.is_oa.value
        checks.append(ConstraintCheck(constraint="Fully open access",
            status=E.unverified if v is None else (E.eligible if v else E.ineligible),
            detail="OpenAlex is_oa flag" if v is not None else "OA status unknown"))
    if req.require_doaj:
        v = j.in_doaj.value
        checks.append(ConstraintCheck(constraint="Indexed in DOAJ",
            status=E.unverified if v is None else (E.eligible if v else E.ineligible),
            detail="OpenAlex is_in_doaj flag"))
    return checks


def overall_eligibility(checks: list[ConstraintCheck]) -> EligibilityStatus:
    sts = {c.status for c in checks}
    if EligibilityStatus.ineligible in sts:
        return EligibilityStatus.ineligible
    if EligibilityStatus.unverified in sts:
        return EligibilityStatus.unverified
    return EligibilityStatus.eligible


def combine(components: dict[str, float | None], weights: dict[str, float]) -> tuple[float, float, dict]:
    """Weighted mean over components that have data. Missing data is neither rewarded nor
    penalised: its weight is removed and reported through data_completeness."""
    applicable = {k: w for k, w in weights.items() if k in components}
    have = {k: w for k, w in applicable.items() if components[k] is not None}
    tot_app, tot_have = sum(applicable.values()), sum(have.values())
    if tot_have == 0:
        return 0.0, 0.0, {}
    score = sum(components[k] * w for k, w in have.items()) / tot_have
    used = {k: round(w / tot_have, 4) for k, w in have.items()}
    return score, tot_have / tot_app, used


class MatchingEngine:
    def __init__(self, http: httpx.AsyncClient):
        self.oa = OpenAlexClient(http)
        self.doaj = DoajClient(http)

    async def search(self, req: SearchRequest) -> SearchResponse:
        concepts = extract_concepts(req.title, req.abstract, req.keywords)
        queries = build_queries(req, concepts)
        batches = await asyncio.gather(*[
            self.oa.search_works(q, req.from_year, settings.works_per_query) for q in queries])

        works: dict[str, dict] = {}
        for b in batches:
            for w in b:
                works.setdefault(w["id"], w)

        # Topic similarity between the research input and every retrieved work.
        q_toks = tokens(f"{req.title} {req.title} {req.abstract} {' '.join(req.keywords * 2)}")
        w_toks = {wid: tokens(f"{w.get('title') or ''} {reconstruct_abstract(w.get('abstract_inverted_index'))}")
                  for wid, w in works.items()}
        space = TfidfSpace([q_toks, *w_toks.values()])
        qv = space.vec(q_toks)
        sims = {wid: space.cosine(qv, space.vec(t)) for wid, t in w_toks.items()}

        cands: dict[str, Candidate] = {}
        for wid, w in works.items():
            src = ((w.get("primary_location") or {}).get("source") or {})
            sid = src.get("id")
            if not sid or src.get("type") not in (None, "journal"):
                continue
            cands.setdefault(sid, Candidate(sid)).works.append((w, sims[wid]))
        cands = {k: c for k, c in cands.items() if len(c.works) >= settings.min_evidence_works}

        # Research-area profile of the query: subfields of the most similar works.
        top_works = sorted(works.values(), key=lambda w: -sims[w["id"]])[:30]
        q_subfields = Counter(((w.get("primary_topic") or {}).get("subfield") or {}).get("display_name")
                              for w in top_works)
        q_subfields.pop(None, None)
        q_sf_total = sum(q_subfields.values()) or 1

        for s in await self.oa.get_sources(list(cands)) if cands else []:
            if s["id"] in cands:
                cands[s["id"]].source = s

        # ISSN-L dedup (OpenAlex occasionally holds duplicate source records).
        by_issn: dict[str, Candidate] = {}
        for c in list(cands.values()):
            issn = (c.source or {}).get("issn_l")
            if issn and issn in by_issn:
                keep = by_issn[issn]
                keep.works.extend(c.works)
                del cands[c.source_id]
            elif issn:
                by_issn[issn] = c

        # Raw topic scores (mean of top-5 evidence similarities, damped by evidence volume).
        raw_topic = {}
        for sid, c in cands.items():
            top = sorted((s for _, s in c.works), reverse=True)[:5]
            support = min(1.0, math.log1p(len(c.works)) / math.log1p(10))
            raw_topic[sid] = (sum(top) / len(top)) * (0.6 + 0.4 * support)
        max_topic = max(raw_topic.values(), default=1.0) or 1.0

        cited = sorted(v for c in cands.values()
                       if (v := ((c.source or {}).get("summary_stats") or {}).get("2yr_mean_citedness")) is not None)

        # Enrich APC from DOAJ for DOAJ journals among the top topical candidates only.
        shortlist = sorted(cands, key=lambda k: -raw_topic[k])[: req.limit * 3]
        await asyncio.gather(*[self._enrich_doaj(cands[k]) for k in shortlist])

        weights = {"topic_similarity": settings.w_topic, "scope_fit": settings.w_scope,
                   "indexing_preference": settings.w_indexing, "cost_timeline": settings.w_cost,
                   "quality_indicators": settings.w_quality}
        recs: list[Recommendation] = []
        excluded = 0
        for sid in shortlist:
            c = cands[sid]
            j = journal_record(c)
            checks = check_constraints(req, j)
            elig = overall_eligibility(checks)
            if elig == EligibilityStatus.ineligible:
                excluded += 1
                continue

            comp: dict[str, float | None] = {
                "topic_similarity": raw_topic[sid] / max_topic,
                "scope_fit": self._scope_fit(c, q_subfields, q_sf_total),
                "quality_indicators": self._percentile(cited, j.two_year_mean_citedness.value),
            }
            if req.require_doaj:
                comp["indexing_preference"] = None if j.in_doaj.value is None else float(j.in_doaj.value)
            if req.max_apc_usd is not None:
                apc = j.apc_usd.value
                comp["cost_timeline"] = None if apc is None else max(
                    0.0, 1 - 0.5 * min(apc, req.max_apc_usd) / max(req.max_apc_usd, 1))
            score, completeness, used = combine(comp, weights)

            ev = sorted(c.works, key=lambda x: -x[1])[:5]
            confidence = round(min(1.0, len(c.works) / 8) * 0.5 + 0.5 * comp["topic_similarity"], 3)
            recs.append(Recommendation(
                rank=0, journal=j, match_score=round(score * 100, 1),
                evidence_confidence=confidence, data_completeness=round(completeness, 3),
                eligibility=elig, constraint_checks=checks,
                breakdown=ScoreBreakdown(**{k: (None if comp.get(k) is None else round(comp[k], 3))
                                            for k in weights}, weights_used=used),
                evidence=[EvidenceWork(title=w.get("title") or "(untitled)", doi=w.get("doi"),
                                       year=w.get("publication_year"), openalex_id=w["id"],
                                       similarity=round(s, 3)) for w, s in ev],
                explanation=self._explain(c, comp, j, q_subfields),
            ))

        recs.sort(key=lambda r: (-r.match_score, -r.evidence_confidence))
        recs = recs[: req.limit]
        for i, r in enumerate(recs, 1):
            r.rank = i
        return SearchResponse(query_concepts=concepts, queries_issued=queries,
                              works_retrieved=len(works), candidate_journals=len(cands),
                              recommendations=recs, excluded_ineligible=excluded)

    async def _enrich_doaj(self, c: Candidate) -> None:
        s = c.source or {}
        if not s.get("is_in_doaj") or not s.get("issn_l"):
            return
        try:
            c.doaj = await self.doaj.journal_by_issn(s["issn_l"])
        except httpx.HTTPError:
            c.doaj = None  # keep OpenAlex value; status already 'unverified'

    @staticmethod
    def _scope_fit(c: Candidate, q_sf: Counter, q_total: int) -> float | None:
        topics = (c.source or {}).get("topics") or []
        if not topics or not q_sf:
            return None
        tot = sum(t.get("count", 0) for t in topics) or 1
        share = Counter()
        for t in topics:
            sf = (t.get("subfield") or {}).get("display_name")
            if sf:
                share[sf] += t.get("count", 0) / tot
        # Overlap between journal's subfield distribution and the query's research-area profile.
        overlap = sum(min(share[sf], cnt / q_total) for sf, cnt in q_sf.items())
        return round(min(1.0, overlap), 4)

    @staticmethod
    def _percentile(sorted_vals: list[float], v: float | None) -> float | None:
        if v is None or not sorted_vals:
            return None
        below = sum(1 for x in sorted_vals if x <= v)
        return below / len(sorted_vals)

    @staticmethod
    def _explain(c: Candidate, comp: dict, j: JournalRecord, q_sf: Counter) -> list[str]:
        out = [f"{len(c.works)} related articles published since the chosen year match your topic; "
               f"best match similarity {max(s for _, s in c.works):.2f}."]
        if comp.get("scope_fit") is not None and q_sf:
            out.append(f"Journal subject profile overlaps your research area "
                       f"({', '.join(sf for sf, _ in q_sf.most_common(2))}) at {comp['scope_fit']:.0%}.")
        if j.apc_usd.value is not None:
            out.append(f"APC USD {j.apc_usd.value:,.0f} — source: {j.apc_usd.source} ({j.apc_usd.status.value}).")
        else:
            out.append("APC/mandatory charges: not available from open sources.")
        out.append("Scopus/Web of Science quartiles are not shown: they require licensed data.")
        return out
