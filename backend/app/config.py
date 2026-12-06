from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="RJI_", extra="ignore")

    # OpenAlex/Crossref "polite pool": identify ourselves with a contact address.
    contact_email: str = "dev@example.org"
    openalex_base: str = "https://api.openalex.org"
    crossref_base: str = "https://api.crossref.org"
    doaj_base: str = "https://doaj.org/api"
    openalex_api_key: str | None = None
    http_timeout_s: float = 20.0
    works_per_query: int = 100
    max_queries: int = 6
    candidate_pool: int = 60
    min_core_total: int = 100
    max_scored_candidates: int = 120

    # Provisional scoring weights (see MATCHING_METHODOLOGY.md). Must be evaluated empirically.
    w_topic: float = 0.40
    w_scope: float = 0.25
    w_indexing: float = 0.15
    w_cost: float = 0.10
    w_quality: float = 0.10

    min_evidence_works: int = 2
    rate_limit_per_minute: int = 20


settings = Settings()
