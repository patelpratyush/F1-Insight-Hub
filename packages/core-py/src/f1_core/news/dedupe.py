"""Near-duplicate detection of article titles with a 64-bit simhash."""

import hashlib
import re

from f1_core.news.normalize import fold_accents

STOPWORDS = frozenset(
    [
        "a",
        "an",
        "the",
        "and",
        "or",
        "but",
        "of",
        "in",
        "on",
        "at",
        "to",
        "for",
        "from",
        "by",
        "with",
        "as",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "it",
        "its",
        "this",
        "that",
        "after",
        "before",
        "over",
        "into",
        "vs",
    ]
)
# Outlets abbreviate differently; fold common variants before hashing.
SYNONYMS = (("grand prix", "gp"), ("formula 1", "f1"), ("formula one", "f1"))
_WORD = re.compile(r"[a-z0-9]+")
SHINGLE = 3


def title_tokens(title: str) -> list[str]:
    text = fold_accents(title).lower()
    for long, short in SYNONYMS:
        text = re.sub(rf"\b{long}\b", short, text)
    return [w for w in _WORD.findall(text) if w not in STOPWORDS]


def simhash64(title: str) -> int:
    tokens = title_tokens(title)
    if not tokens:
        return 0
    n = min(SHINGLE, len(tokens))
    votes = [0] * 64
    for i in range(len(tokens) - n + 1):
        shingle = " ".join(tokens[i : i + n]).encode()
        h = int.from_bytes(hashlib.blake2b(shingle, digest_size=8).digest(), "big")
        for bit in range(64):
            votes[bit] += 1 if h >> bit & 1 else -1
    return sum(1 << bit for bit in range(64) if votes[bit] > 0)


def is_near_duplicate(a: int, b: int, max_distance: int = 3) -> bool:
    return (a ^ b).bit_count() <= max_distance
