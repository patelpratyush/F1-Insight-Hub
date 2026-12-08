"""URL canonicalisation and plain-text excerpts for news articles."""

import html
import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import bleach

TRACKING_PARAMS = frozenset({"fbclid", "gclid", "ref"})
# bleach strip=True keeps the text inside <script>/<style>; drop those blocks first.
_BLOCKS = re.compile(r"<(script|style)\b[^>]*>.*?</\1\s*>", re.IGNORECASE | re.DOTALL)
_TAG = re.compile(r"<[^>]*>")
_WS = re.compile(r"\s+")


def canonical_url(url: str) -> str:
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return url
    if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
        return url
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in TRACKING_PARAMS
    ]
    return urlunsplit(("https", parts.netloc.lower(), parts.path.rstrip("/"), urlencode(query), ""))


def fold_accents(text: str) -> str:
    """'Pérez' -> 'Perez' (keeps case)."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def clean_text(html_or_text: str, max_len: int = 280) -> str:
    text = html.unescape(bleach.clean(_BLOCKS.sub(" ", html_or_text), tags=set(), strip=True))
    # Entity-encoded markup ("&lt;img ...&gt;") becomes a tag after unescaping; drop it too.
    text = _WS.sub(" ", _TAG.sub(" ", _BLOCKS.sub(" ", text))).strip()
    if len(text) <= max_len:
        return text
    cut = text[: max_len - 1]
    head, sep, _ = cut.rpartition(" ")
    return (head if sep and head else cut).rstrip(" ,.;:-") + "…"
