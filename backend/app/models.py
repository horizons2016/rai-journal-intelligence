"""Domain models for RAI Journal Intelligence.

Every journal fact is wrapped in `Field[T]`, which carries field-level provenance:
where the value came from, when it was retrieved, and its verification status.
Missing values are represented explicitly (status="unavailable"), never invented.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Generic, Optional, TypeVar

from pydantic import BaseModel, Field as PField

T = TypeVar("T")


class FieldStatus(str, Enum):
    verified = "verified"          # taken from an authoritative or primary-aggregator source
    unverified = "unverified"      # value present but source is secondary / not cross-checked
    conflicting = "conflicting"    # sources disagree
    outdated = "outdated"          # older than the freshness window
    unavailable = "unavailable"    # no permitted source provides it


class ProvField(BaseModel, Generic[T]):
    value: Optional[T] = None
    status: FieldStatus = FieldStatus.unavailable
    source: Optional[str] = None
    source_url: Optional[str] = None
    retrieved_at: Optional[datetime] = None

    @classmethod
    def of(cls, value, source: str, url: str | None = None,
           status: FieldStatus = FieldStatus.verified) -> "ProvField":
        if value is None or value == "" or value == []:
            return cls(status=FieldStatus.unavailable, source=source, source_url=url,
                       retrieved_at=now())
        return cls(value=value, status=status, source=source, source_url=url,
                   retrieved_at=now())


def now() -> datetime:
    return datetime.now(timezone.utc)


class AccessModel(str, Enum):
    any = "any"
    open_access = "open_access"
    subscription = "subscription"


class SearchRequest(BaseModel):
    title: str = PField(min_length=5, max_length=500)
    abstract: str = PField(default="", max_length=6000)
    keywords: list[str] = PField(default_factory=list, max_length=15)
    max_apc_usd: Optional[float] = PField(default=None, ge=0)
    access_model: AccessModel = AccessModel.any
    require_doaj: bool = False
    min_two_year_citedness: Optional[float] = PField(
        default=None, ge=0, description="Optional floor on OpenAlex 2-yr mean citedness (open proxy for impact)")
    from_year: int = PField(default=2018, ge=1950, le=2100)
    limit: int = PField(default=10, ge=1, le=30)


class EligibilityStatus(str, Enum):
    eligible = "eligible"          # all mandatory constraints verified as satisfied
    unverified = "unverified"      # at least one mandatory constraint cannot be verified
    ineligible = "ineligible"      # a mandatory constraint is verifiably violated


class ConstraintCheck(BaseModel):
    constraint: str
    status: EligibilityStatus
    detail: str


class EvidenceWork(BaseModel):
    title: str
    doi: Optional[str] = None
    year: Optional[int] = None
    openalex_id: str
    similarity: float


class JournalRecord(BaseModel):
    openalex_id: str
    name: ProvField[str]
    issn_l: ProvField[str]
    issns: ProvField[list[str]]
    publisher: ProvField[str]
    homepage: ProvField[str]
    is_oa: ProvField[bool]
    in_doaj: ProvField[bool]
    apc_usd: ProvField[float]
    two_year_mean_citedness: ProvField[float]
    h_index: ProvField[int]
    fields: ProvField[list[str]]
    # Not obtainable from open sources without a licence — always reported as unavailable
    scopus_quartile: ProvField[str] = PField(default_factory=lambda: ProvField(
        status=FieldStatus.unavailable, source="requires licensed Scopus/SJR data"))
    wos_indexing: ProvField[str] = PField(default_factory=lambda: ProvField(
        status=FieldStatus.unavailable, source="requires licensed Clarivate data"))


class ScoreBreakdown(BaseModel):
    topic_similarity: Optional[float]
    scope_fit: Optional[float]
    indexing_preference: Optional[float]
    cost_timeline: Optional[float]
    quality_indicators: Optional[float]
    weights_used: dict[str, float]


class Recommendation(BaseModel):
    rank: int
    journal: JournalRecord
    match_score: float = PField(description="0-100 relevance score. NOT a probability of acceptance.")
    evidence_confidence: float = PField(description="0-1, strength of supporting evidence")
    data_completeness: float = PField(description="0-1, share of scoring weight backed by available data")
    eligibility: EligibilityStatus
    constraint_checks: list[ConstraintCheck]
    breakdown: ScoreBreakdown
    evidence: list[EvidenceWork]
    explanation: list[str]


class SearchResponse(BaseModel):
    query_concepts: list[str]
    queries_issued: list[str]
    works_retrieved: int
    candidate_journals: int
    recommendations: list[Recommendation]
    excluded_ineligible: int
    api_calls: int = 0
    api_cost_usd: float = 0.0
    disclaimer: str = ("Match scores express topical and preference fit based on published "
                       "research. They are not a prediction or probability of acceptance.")
    generated_at: datetime = PField(default_factory=now)
