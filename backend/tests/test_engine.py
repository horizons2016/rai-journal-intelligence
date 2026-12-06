"""Offline tests of the matching engine.

ALL data below is SYNTHETIC, shaped like the documented OpenAlex/DOAJ response schemas.
These tests verify engine logic (ranking, constraints, provenance, missing-data handling).
They are NOT a benchmark of recommendation quality — that requires live data
(see benchmark/ and TEST_REPORT.md).
"""
import re

import httpx
import pytest
import respx

from app.config import settings
from app.main import app
from app.matching.engine import combine
from app.matching.text import extract_concepts, reconstruct_abstract, tokens
from app.models import EligibilityStatus, FieldStatus

OA = settings.openalex_base


def inv(text):
    d = {}
    for i, w in enumerate(text.split()):
        d.setdefault(w, []).append(i)
    return d


def work(i, src, title, abstract, sf):
    return {"id": f"https://openalex.org/W{i}", "doi": f"https://doi.org/10.9999/syn.{i}",
            "title": title, "publication_year": 2023, "relevance_score": 10.0, "type": "article",
            "abstract_inverted_index": inv(abstract),
            "primary_location": {"source": {"id": f"https://openalex.org/{src}", "type": "journal"}},
            "primary_topic": {"subfield": {"display_name": sf}}}


ON = ("data monetization governance ecosystems", "institutional data sharing creates economic value "
      "and innovation in the digital economy through governance of collaborative data ecosystems")
OFF = ("clinical outcomes of cardiac surgery", "patients undergoing cardiac surgery showed improved outcomes")

WORKS = (
    [work(i, "S1", *ON, "Information Systems") for i in range(1, 7)] +
    [work(i, "S2", ON[0] + " in public sector", ON[1], "Public Administration") for i in range(10, 15)] +
    [work(i, "S3", *OFF, "Cardiology") for i in range(20, 24)] +
    [work(i, "S4", *ON, "Information Systems") for i in range(30, 34)]
)


def src(sid, name, issn, is_oa, doaj, apc, cited, sf):
    return {"id": f"https://openalex.org/{sid}", "display_name": name, "issn_l": issn,
            "issn": [issn], "host_organization_name": "Synthetic Publisher", "homepage_url": None,
            "is_oa": is_oa, "is_in_doaj": doaj, "apc_usd": apc,
            "summary_stats": {"2yr_mean_citedness": cited, "h_index": 50}, "type": "journal",
            "works_count": 1000,
            "topics": [{"count": 100, "subfield": {"display_name": sf}}]}


SOURCES = [
    src("S1", "Synthetic Journal of Data Ecosystems", "1111-1111", True, True, 1200.0, 4.0, "Information Systems"),
    src("S2", "Synthetic Public Data Review", "2222-2222", False, False, None, 6.0, "Public Administration"),
    src("S3", "Synthetic Cardiology", "3333-3333", True, True, 3000.0, 9.0, "Cardiology"),
    src("S4", "Synthetic Expensive OA Data", "4444-4444", True, True, 2500.0, 3.0, "Information Systems"),
]

DOAJ = {"1111-1111": {"bibjson": {"apc": {"has_apc": True, "max": [{"currency": "USD", "price": 1200}]}}},
        "4444-4444": {"bibjson": {"apc": {"has_apc": True, "max": [{"currency": "USD", "price": 2600}]}}},
        "3333-3333": {"bibjson": {"apc": {"has_apc": True, "max": [{"currency": "USD", "price": 3000}]}}}}


def works_endpoint(request):
    if "group_by" in request.url.params:
        counts = {}
        for w in WORKS:
            sid = w["primary_location"]["source"]["id"]
            counts[sid] = counts.get(sid, 0) + 1
        return httpx.Response(200, json={"meta": {"count": 500, "cost_usd": 0.001},
                                         "group_by": [{"key": k, "count": v} for k, v in counts.items()]})
    return httpx.Response(200, json={"meta": {"cost_usd": 0.001}, "results": WORKS})


def mock_all(router):
    router.get(f"{OA}/works").mock(side_effect=works_endpoint)
    router.get(f"{OA}/sources").mock(return_value=httpx.Response(200, json={"results": SOURCES}))

    def doaj(request):
        issn = re.search(r"issn:([\d-]+)", str(request.url)).group(1)
        return httpx.Response(200, json={"results": [DOAJ[issn]] if issn in DOAJ else []})
    router.get(url__regex=r"https://doaj\.org/api/search/journals/.*").mock(side_effect=doaj)


BENCH = {"title": "Monetizing Data Through Collaborative Ecosystems in Oman",
         "abstract": "This study explores opportunities, barriers and governance mechanisms for data "
                     "monetization through collaborative ecosystems, focusing on institutional data "
                     "sharing, innovation and economic value creation in Oman.",
         "keywords": ["Data monetization", "Data sharing", "Digital economy", "Governance"],
         "max_apc_usd": 1500, "access_model": "any"}


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    with TestClient(app) as c:
        yield c


@respx.mock(assert_all_mocked=True)
def test_end_to_end_ranking_and_constraints(client, respx_mock):
    mock_all(respx_mock)
    r = client.post("/api/v1/journals/search", json=BENCH)
    assert r.status_code == 200, r.text
    body = r.json()
    names = [x["journal"]["name"]["value"] for x in body["recommendations"]]
    # Off-topic journal must rank below on-topic ones.
    assert names.index("Synthetic Cardiology") > names.index("Synthetic Journal of Data Ecosystems") \
        if "Synthetic Cardiology" in names else True
    # Fully-OA journal with verified APC above budget is excluded as ineligible.
    assert "Synthetic Expensive OA Data" not in names
    assert body["excluded_ineligible"] >= 1
    assert "not a prediction or probability of acceptance" in body["disclaimer"]


@respx.mock(assert_all_mocked=True)
def test_missing_apc_is_unverified_not_assumed(client, respx_mock):
    mock_all(respx_mock)
    recs = client.post("/api/v1/journals/search", json=BENCH).json()["recommendations"]
    s2 = next(x for x in recs if x["journal"]["name"]["value"] == "Synthetic Public Data Review")
    assert s2["eligibility"] == EligibilityStatus.unverified
    assert s2["journal"]["apc_usd"]["value"] is None
    assert s2["journal"]["apc_usd"]["status"] == FieldStatus.unavailable
    assert s2["breakdown"]["cost_timeline"] is None
    assert s2["data_completeness"] < 1.0
    assert s2["journal"]["scopus_quartile"]["status"] == "unavailable"


@respx.mock(assert_all_mocked=True)
def test_verified_apc_and_evidence(client, respx_mock):
    mock_all(respx_mock)
    recs = client.post("/api/v1/journals/search", json=BENCH).json()["recommendations"]
    s1 = next(x for x in recs if x["journal"]["name"]["value"] == "Synthetic Journal of Data Ecosystems")
    assert s1["eligibility"] == EligibilityStatus.eligible
    assert s1["journal"]["apc_usd"]["source"] == "DOAJ"
    assert s1["journal"]["apc_usd"]["status"] == FieldStatus.verified
    assert s1["journal"]["apc_usd"]["retrieved_at"]
    assert len(s1["evidence"]) >= 2 and all(e["doi"] for e in s1["evidence"])
    assert 0 <= s1["match_score"] <= 100


@respx.mock(assert_all_mocked=True)
def test_min_citedness_constraint_and_cost_reported(client, respx_mock):
    mock_all(respx_mock)
    body = client.post("/api/v1/journals/search", json={**BENCH, "min_two_year_citedness": 5}).json()
    names = [x["journal"]["name"]["value"] for x in body["recommendations"]]
    assert "Synthetic Journal of Data Ecosystems" not in names   # citedness 4.0 < 5 → ineligible
    assert "Synthetic Public Data Review" in names                # citedness 6.0
    assert body["api_calls"] > 0 and body["api_cost_usd"] > 0


def test_combine_excludes_missing_weight():
    w = {"a": 0.4, "b": 0.6}
    score, completeness, used = combine({"a": 1.0, "b": None}, w)
    assert score == 1.0 and completeness == pytest.approx(0.4) and used == {"a": 1.0}
    score, completeness, _ = combine({"a": 0.5}, w)  # 'b' not applicable → not in denominator
    assert completeness == 1.0


def test_text_helpers():
    assert reconstruct_abstract({"world": [1], "hello": [0]}) == "hello world"
    c = extract_concepts(BENCH["title"], BENCH["abstract"], BENCH["keywords"])
    assert c[0] == "data monetization" and len(c) > 4
    assert "the" not in tokens("the governance of data")
    assert tokens("حوكمة البيانات في عمان")  # Arabic input is tokenized, not dropped


def test_validation_rejects_bad_input(client):
    assert client.post("/api/v1/journals/search", json={"title": "x"}).status_code == 422
