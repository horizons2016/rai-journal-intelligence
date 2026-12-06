"""RAI Journal Matching Core — evidence-based, explainable, deterministic.

Pipeline (numbers match the directive, section 8):
 1 normalize input → 2 extract concepts → 3 concept phrases → 5 per-journal topical volume
 (OpenAlex group_by) + lexical retrieval of published works → 6 related articles → 7 candidate journals
 → 8/9 identity + dedup by OpenAlex source id / ISSN-L → 10 scope fit → 11 hard
 constraints → 12 explainable ranking → 13 evidence → 14 confidence & completeness.
"""
from __future__ import annotations

import asyncio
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
    if req.min_two_year_citedness is not None:
        v = j.two_year_mean_citedness.value
        checks.append(ConstraintCheck(constraint=f"2-yr mean citedness ≥ {req.min_two_year_citedness:g}",
            status=E.unverified if v is None else (E.eligible if v >= req.min_two_year_citedness else E.ineligible),
            detail="OpenAlex 2-yr mean citedness" + ("" if v is None else f" = {v:.2f}")))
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
        n_user = len({k.strip().lower() for k in req.keywords if k.strip()})
        phrases = concepts[: max(4, min(len(concepts), n_user + 2))][: settings.max_queries]
        phrase_w = [1.0 if i < n_user else 0.5 for i in range(len(phrases))]

        def q(p):
            return f'"{p}"' if " " in p else p

        # (A) In parallel: concept totals (how generic each phrase is) and lenient relevance
        # retrieval of the works most similar to the research input.
        rel_qs = [req.title, " ".join(req.keywords) or req.title]
        stage1 = await asyncio.gather(
            *[self.oa.source_counts(p, req.from_year) for p in phrases],
            *[self.oa.search_works(x, req.from_year, settings.works_per_query, relevance=True)
              for x in rel_qs])
        first, rel_batches = stage1[: len(phrases)], stage1[len(phrases):]
        totals = {p: t for p, (_, t) in zip(phrases, first)}

        works: dict[str, dict] = {}
        for bt in rel_batches:
            for w in bt:
                works.setdefault(w["id"], w)
        q_toks = tokens(f"{req.title} {req.title} {req.abstract} {' '.join(req.keywords * 2)}")

        # Research-field profile: OpenAlex fields of the works most similar to the input.
        prelim = TfidfSpace([q_toks, *[self._wtoks(w) for w in works.values()]])
        pq = prelim.vec(q_toks)
        top_rel = sorted(works.values(), key=lambda w: -prelim.cosine(pq, prelim.vec(self._wtoks(w))))[:40]
        fcount = Counter(((w.get("primary_topic") or {}).get("field") or {}).get("id") for w in top_rel)
        fcount.pop(None, None)
        field_ids, acc, tot = [], 0, sum(fcount.values())
        for fid, n in fcount.most_common(3):
            if n < 3 or (tot and acc / tot >= 0.8):
                break
            field_ids.append(fid)
            acc += n

        # Topic profile (OpenAlex topic classification uses titles, abstracts AND references, so it
        # still works for publishers that withhold abstracts, e.g. Elsevier).
        tcount = Counter((w.get("primary_topic") or {}).get("id") for w in top_rel)
        tcount.pop(None, None)
        topic_ids = [t for t, n in tcount.most_common(3) if n >= 3]

        # (B) Core concepts = most specific user keywords with real literature; the rest is context.
        user = phrases[:n_user] or phrases[:2]
        viable = [p for p in user if totals[p] >= settings.min_core_total] or user
        core = sorted(viable, key=lambda p: totals[p])[:2]
        context = [p for p in phrases if p not in core and totals[p] >= settings.min_core_total][:4]
        core_or = " OR ".join(q(p) for p in core)
        intersections = [f"({core_or}) AND {q(c)}" for c in context]
        kw_query = f"({core_or}) AND ({' OR '.join(q(c) for c in context)})" if context else core_or

        # (C) Topical volume per journal inside the research field(s): core concepts (half weight)
        # and core×context co-occurrences (full weight). Plus strict concept retrieval for evidence.
        stage2 = await asyncio.gather(
            *[self.oa.source_counts(x, req.from_year, raw=True, field_ids=field_ids)
              for x in [core_or, *intersections]],
            *([self.oa.source_counts("", req.from_year, topic_ids=topic_ids)] if topic_ids else []),
            self.oa.search_works(kw_query, req.from_year, settings.works_per_query, field_ids=field_ids))
        kw_batch = stage2[-1]
        vol_counts = stage2[: 1 + len(intersections)]
        topic_counts = stage2[1 + len(intersections)][0] if topic_ids else {}
        volume: dict[str, float] = defaultdict(float)
        topical_n: dict[str, int] = defaultdict(int)
        for i, (counts, _) in enumerate(vol_counts):
            wgt = 0.5 if i == 0 else 1.0
            for sid, n in counts.items():
                volume[sid] += wgt * math.log1p(n)
                topical_n[sid] = max(topical_n[sid], n) if i == 0 else topical_n[sid]
        # Topic-classification volume: same weight as one concept co-occurrence.
        for sid, n in topic_counts.items():
            volume[sid] += math.log1p(n)
        for w in kw_batch:
            works.setdefault(w["id"], w)
        retrieval_qs = [*rel_qs, kw_query]
        self._fields = field_ids

        # (D) Candidate set: top journals by topical volume ∪ journals found in retrieval.
        top_by_vol = sorted(volume, key=lambda k: -volume[k])[: settings.candidate_pool]
        # (E) Evidence: retrieve matching articles *inside* the top candidates so each has support.
        ev_batches = await asyncio.gather(*[
            self.oa.search_works(kw_query, req.from_year, settings.works_per_query, top_by_vol[i:i + 40])
            for i in range(0, min(len(top_by_vol), 80), 40)])
        for b in ev_batches:
            for w in b:
                works.setdefault(w["id"], w)

        w_toks = {wid: tokens(f"{w.get('title') or ''} {reconstruct_abstract(w.get('abstract_inverted_index'))}")
                  for wid, w in works.items()}
        space = TfidfSpace([q_toks, *w_toks.values()])
        qv = space.vec(q_toks)
        sims = {wid: space.cosine(qv, space.vec(t)) for wid, t in w_toks.items()}

        cands: dict[str, Candidate] = {sid: Candidate(sid) for sid in top_by_vol}
        for wid, w in works.items():
            sid = (((w.get("primary_location") or {}).get("source") or {}).get("id"))
            if sid:
                cands.setdefault(sid, Candidate(sid)).works.append((w, sims[wid]))
        cands = {k: c for k, c in cands.items()
                 if len(c.works) >= settings.min_evidence_works or topical_n.get(k, 0) >= 5}

        top_works = sorted(works.values(), key=lambda w: -sims[w["id"]])[:40]
        q_subfields = Counter(((w.get("primary_topic") or {}).get("subfield") or {}).get("display_name")
                              for w in top_works)
        q_subfields.pop(None, None)
        q_sf_total = sum(q_subfields.values()) or 1

        for s in await self.oa.get_sources(list(cands)) if cands else []:
            if s["id"] in cands:
                cands[s["id"]].source = s
        cands = {k: c for k, c in cands.items() if c.source and c.source.get("type") in (None, "journal")}

        by_issn: dict[str, Candidate] = {}
        for c in list(cands.values()):
            issn = c.source.get("issn_l")
            if issn and issn in by_issn:
                by_issn[issn].works.extend(c.works)
                del cands[c.source_id]
            elif issn:
                by_issn[issn] = c

        # Topic similarity = volume (absolute) + concentration (share of journal output) + evidence similarity.
        def conc(sid):
            wc = (cands[sid].source or {}).get("works_count") or 0
            return math.log1p(10000 * topical_n.get(sid, 0) / wc) if wc else 0.0
        def ev_sim(sid):
            top = sorted((s for _, s in cands[sid].works), reverse=True)[:3]
            return sum(top) / 3 if top else 0.0
        mv = max((volume.get(k, 0) for k in cands), default=1) or 1
        mc = max((conc(k) for k in cands), default=1) or 1
        ms = max((ev_sim(k) for k in cands), default=1) or 1
        topic_parts = {k: (volume.get(k, 0) / mv, conc(k) / mc, ev_sim(k) / ms) for k in cands}
        raw_topic = {k: 0.4 * v + 0.3 * c + 0.3 * s for k, (v, c, s) in topic_parts.items()}
        max_topic = max(raw_topic.values(), default=1.0) or 1.0

        # Score every candidate (≈≤100): an early topic-only cut would drop journals whose
        # quality, cost or eligibility would have lifted them in the final ranking.
        shortlist = sorted(cands, key=lambda k: -raw_topic[k])[: settings.max_scored_candidates]
        self.debug = {"topics": topic_ids, "fields": field_ids, "core": core, "context": context, "totals": totals,
                      "topic": {(cands[k].source or {}).get("display_name"): (round(raw_topic[k] / max_topic, 3),
                                [round(x, 2) for x in topic_parts[k]], topical_n.get(k, 0), len(cands[k].works))
                                for k in cands}}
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
                "quality_indicators": self._quality(j.two_year_mean_citedness.value),
            }
            if req.require_doaj:
                comp["indexing_preference"] = None if j.in_doaj.value is None else float(j.in_doaj.value)
            if req.max_apc_usd is not None:
                apc = j.apc_usd.value
                comp["cost_timeline"] = None if apc is None else max(
                    0.0, 1 - 0.5 * min(apc, req.max_apc_usd) / max(req.max_apc_usd, 1))
            score, completeness, used = combine(comp, weights)
            n_ev = len(c.works)
            confidence = round(0.4 * min(1.0, n_ev / 5) + 0.3 * min(1.0, topical_n.get(sid, 0) / 30)
                               + 0.3 * topic_parts[sid][2], 3)
            ev = sorted(c.works, key=lambda x: -x[1])[:5]
            recs.append(Recommendation(
                rank=0, journal=j, match_score=round(score * 100, 1),
                evidence_confidence=confidence, data_completeness=round(completeness, 3),
                eligibility=elig, constraint_checks=checks,
                breakdown=ScoreBreakdown(**{k: (None if comp.get(k) is None else round(comp[k], 3))
                                            for k in weights}, weights_used=used),
                evidence=[EvidenceWork(title=w.get("title") or "(untitled)", doi=w.get("doi"),
                                       year=w.get("publication_year"), openalex_id=w["id"],
                                       similarity=round(s, 3)) for w, s in ev],
                explanation=self._explain(c, comp, j, q_subfields, topical_n.get(sid, 0)),
            ))

        recs.sort(key=lambda r: (-r.match_score, -r.evidence_confidence))
        recs = recs[: req.limit]
        for i, r in enumerate(recs, 1):
            r.rank = i
        return SearchResponse(query_concepts=concepts, queries_issued=[*phrases, *intersections, *retrieval_qs],
                              works_retrieved=len(works), candidate_journals=len(cands),
                              recommendations=recs, excluded_ineligible=excluded,
                              api_calls=self.oa.calls, api_cost_usd=round(self.oa.cost_usd, 4))

    @staticmethod
    def _wtoks(w: dict) -> list[str]:
        return tokens(f"{w.get('title') or ''} {reconstruct_abstract(w.get('abstract_inverted_index'))}")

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
    def _quality(v: float | None) -> float | None:
        """Absolute scale: OpenAlex 2-yr mean citedness, log-scaled, saturating at 8."""
        if v is None:
            return None
        return round(min(1.0, math.log1p(max(v, 0)) / math.log1p(8)), 4)

    @staticmethod
    def _explain(c: Candidate, comp: dict, j: JournalRecord, q_sf: Counter, n_topic: int) -> list[str]:
        best = max((s for _, s in c.works), default=0.0)
        out = [f"Published {n_topic} articles matching your key concepts since the chosen year; "
               f"{len(c.works)} retrieved as evidence (best similarity {best:.2f})."]
        if comp.get("scope_fit") is not None and q_sf:
            out.append(f"Journal subject profile overlaps your research area "
                       f"({', '.join(sf for sf, _ in q_sf.most_common(2))}) at {comp['scope_fit']:.0%}.")
        if comp.get("quality_indicators") is not None and j.two_year_mean_citedness.value is not None \
                and j.two_year_mean_citedness.value < 1:
            out.append(f"Low citation impact (OpenAlex 2-yr mean citedness "
                       f"{j.two_year_mean_citedness.value:.2f}); review journal standing before submitting.")
        if j.apc_usd.value is not None:
            out.append(f"APC USD {j.apc_usd.value:,.0f} — source: {j.apc_usd.source} ({j.apc_usd.status.value}).")
        else:
            out.append("APC/mandatory charges: not available from open sources.")
        out.append("Scopus/Web of Science quartiles are not shown: they require licensed data.")
        return out
