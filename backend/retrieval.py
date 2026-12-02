"""Deterministic sparse TF-IDF cosine; no downloaded models or services."""
import math
import re
from collections import Counter
from datetime import datetime

STOP = frozenset("a an the is are was were i my me what where who does do did now current currently please tell about of to in at and for it has have with this that".split())
ALIASES = {"resides": "lives", "reside": "lives", "live": "lives", "living": "lives", "home": "lives", "based": "lives", "location": "lives", "city": "lives", "employer": "works", "work": "works", "job": "works", "employed": "works", "working": "works", "favourite": "favorite", "likes": "favorite", "loves": "favorite", "drink": "beverage", "drinks": "beverage"}


def terms(text: str, semantic: bool = True) -> list[str]:
    words = re.findall(r"[^\W_]+", text.casefold(), re.UNICODE)
    return [ALIASES.get(w, w) if semantic else w for w in words if w not in STOP]


def cosine_scores(query: str, documents: list[str]) -> list[float]:
    bags = [Counter(terms(d)) for d in documents]
    df = Counter(t for bag in bags for t in bag)
    n = len(bags)
    idf = {t: math.log((n + 1) / (v + 1)) + 1 for t, v in df.items()}

    def vector(bag):
        return {t: (1 + math.log(c)) * idf.get(t, math.log(n + 1) + 1) for t, c in bag.items()}

    q = vector(Counter(terms(query)))
    qnorm = math.sqrt(sum(v * v for v in q.values()))
    scores = []
    for bag in bags:
        d = vector(bag)
        norm = math.sqrt(sum(v * v for v in d.values())) * qnorm
        scores.append(sum(v * q.get(t, 0) for t, v in d.items()) / norm if norm else 0.0)
    return scores


def recency(occurred_at: datetime, now: datetime, half_life_days: float) -> float:
    age_days = max(0, (now - occurred_at).total_seconds() / 86400)
    return math.exp(-math.log(2) * age_days / half_life_days)


def token_count(text: str) -> int:
    # A reproducible lexical-token estimate, not a model-specific tokenizer.
    return len(re.findall(r"\w+|[^\w\s]", text, re.UNICODE))

