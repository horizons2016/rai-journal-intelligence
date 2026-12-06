"""Run the benchmark cases against LIVE data sources and write benchmark/results/*.json.

Usage (from backend/):  RJI_OPENALEX_API_KEY=... python ../benchmark/run_benchmark.py
Requires network access to api.openalex.org and doaj.org. Results are only ever recorded from
real runs; nothing here is simulated.
"""
import asyncio
import json
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.config import settings  # noqa: E402
from app.matching.engine import MatchingEngine  # noqa: E402
from app.models import SearchRequest  # noqa: E402

HERE = Path(__file__).parent


def norm(s: str) -> str:
    return "".join(ch for ch in s.lower().replace("&", "and") if ch.isalnum())


async def main():
    cases = json.loads((HERE / "cases.json").read_text())
    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    summary = []
    async with httpx.AsyncClient(timeout=settings.http_timeout_s) as http:
        engine = MatchingEngine(http)
        for case in cases:
            t0 = time.perf_counter()
            res = await engine.search(SearchRequest(**case["request"], limit=15))
            latency = time.perf_counter() - t0
            names = [r.journal.name.value or "" for r in res.recommendations]
            comp = case.get("comparison_journals", [])
            found = {c: next((i + 1 for i, n in enumerate(names) if norm(n) == norm(c)), None) for c in comp}
            row = {"case": case["id"], "latency_s": round(latency, 2),
                   "openalex_calls": len(res.queries_issued) + 1,
                   "est_openalex_cost_usd": round(len(res.queries_issued) * 0.001 + 0.0001, 4),
                   "works_retrieved": res.works_retrieved, "candidates": res.candidate_journals,
                   "top10": names[:10], "comparison_journal_ranks": found}
            summary.append(row)
            (out_dir / f"{case['id']}.json").write_text(res.model_dump_json(indent=2))
            print(json.dumps(row, indent=2, ensure_ascii=False))
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
