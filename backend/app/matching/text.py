"""Deterministic text processing: normalization, concept extraction, TF-IDF similarity.

No paid model calls. A local embedding model can be plugged in later through
`SemanticEncoder` (see MATCHING_METHODOLOGY.md); until then retrieval is
lexical + OpenAlex's own relevance ranking, which is documented as such.
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

STOPWORDS = set("""
a about above after again against all also am an and any are as at be because been before being
below between both but by can could did do does doing down during each few for from further had has
have having he her here hers him his how i if in into is it its itself just me more most my no nor
not now of off on once only or other our ours out over own same she should so some such than that the
their theirs them then there these they this those through to too under until up very was we were
what when where which while who whom why will with you your study paper research article this using
based approach results analysis findings explores examine examines investigate investigates focusing
focus through via among within toward towards new use used however thus therefore
""".split())

# A small Arabic stopword set so Arabic input is handled rather than ignored.
AR_STOPWORDS = set("في من على إلى عن مع هذا هذه التي الذي و أو ثم كما بين لدى خلال حول".split())

TOKEN_RE = re.compile(r"[\w؀-ۿ]+", re.UNICODE)


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = text.replace("&", " and ")
    return re.sub(r"\s+", " ", text).strip().lower()


def stem(tok: str) -> str:
    # Light, deterministic suffix stripping (plural/-ing/-ation) for matching only.
    for suf in ("ations", "ation", "ings", "ing", "ies", "es", "s"):
        if len(tok) > len(suf) + 3 and tok.endswith(suf):
            return tok[: -len(suf)] + ("y" if suf == "ies" else "")
    return tok


def tokens(text: str) -> list[str]:
    out = []
    for t in TOKEN_RE.findall(normalize(text)):
        if t.isdigit() or len(t) < 3 or t in STOPWORDS or t in AR_STOPWORDS:
            continue
        out.append(stem(t))
    return out


def extract_concepts(title: str, abstract: str, keywords: list[str], k: int = 8) -> list[str]:
    """User keywords first (authoritative), then salient title/abstract bigrams and unigrams."""
    concepts: list[str] = []
    for kw in keywords:
        kw = normalize(kw)
        if kw and kw not in concepts:
            concepts.append(kw)
    raw = [t for t in TOKEN_RE.findall(normalize(title + ". " + abstract))]
    bigrams = Counter()
    for a, b in zip(raw, raw[1:]):
        if a in STOPWORDS or b in STOPWORDS or len(a) < 3 or len(b) < 3:
            continue
        bigrams[f"{a} {b}"] += 1 + (2 if f"{a} {b}" in normalize(title) else 0)
    for bg, _ in bigrams.most_common(k):
        if len(concepts) >= k + len(keywords):
            break
        if not any(bg in c or c in bg for c in concepts):
            concepts.append(bg)
    return concepts


def reconstruct_abstract(inv: dict | None) -> str:
    """OpenAlex stores abstracts as an inverted index {word: [positions]}."""
    if not inv:
        return ""
    pos = {}
    for word, idxs in inv.items():
        for i in idxs:
            pos[i] = word
    return " ".join(pos[i] for i in sorted(pos))


class TfidfSpace:
    """TF-IDF over a small corpus (the query + retrieved works). Pure Python, deterministic."""

    def __init__(self, docs: list[list[str]]):
        n = len(docs)
        df = Counter()
        for d in docs:
            df.update(set(d))
        self.idf = {t: math.log((1 + n) / (1 + c)) + 1.0 for t, c in df.items()}

    def vec(self, toks: list[str]) -> dict[str, float]:
        tf = Counter(toks)
        v = {t: (1 + math.log(c)) * self.idf.get(t, 1.0) for t, c in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {t: x / norm for t, x in v.items()}

    @staticmethod
    def cosine(a: dict[str, float], b: dict[str, float]) -> float:
        if len(a) > len(b):
            a, b = b, a
        return sum(x * b.get(t, 0.0) for t, x in a.items())
