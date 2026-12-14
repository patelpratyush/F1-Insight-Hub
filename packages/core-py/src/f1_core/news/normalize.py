"""URL canonicalisation and plain-text excerpts for news articles."""

import html
import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import bleach

TRACKING_PARAMS = frozenset({"fbclid", "gclid", "ref"})
# An excerpt needs ~280 chars; the cap bounds html5lib (bleach) work on hostile 2 MB feeds
# (~0.9 s per 64 KB of "<").
MAX_INPUT = 8 * 1024
_OPEN_BLOCK = re.compile(r"<(script|style)\b", re.IGNORECASE)
_CLOSE_BLOCK = {name: re.compile(rf"</{name}\s*>", re.IGNORECASE) for name in ("script", "style")}
# Complete or unterminated tags ("</script</script"); [^<>] keeps the scan linear. "a < b" stays.
_TAG = re.compile(r"<[A-Za-z/!?][^<>]*>?")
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


def _drop_blocks(text: str) -> str:
    """Remove <script>/<style> blocks with their content (bleach strip=True keeps the text).
    Single forward pass, so it stays linear; an unclosed block swallows the rest, as in a
    browser."""
    out: list[str] = []
    pos = 0
    while (m := _OPEN_BLOCK.search(text, pos)) is not None:
        out.append(text[pos : m.start()])
        close = _CLOSE_BLOCK[m.group(1).lower()].search(text, m.end())
        if close is None:
            return " ".join(out)
        out.append(" ")
        pos = close.end()
    out.append(text[pos:])
    return "".join(out)


def clean_text(html_or_text: str, max_len: int = 280) -> str:
    raw = _drop_blocks(html_or_text[:MAX_INPUT])
    text = html.unescape(bleach.clean(raw, tags=set(), strip=True))
    # Entity-encoded markup ("&lt;img ...&gt;") becomes a tag after unescaping; drop it too.
    text = _WS.sub(" ", _TAG.sub(" ", _drop_blocks(text))).strip()
    if len(text) <= max_len:
        return text
    cut = text[: max_len - 1]
    head, sep, _ = cut.rpartition(" ")
    return (head if sep and head else cut).rstrip(" ,.;:-") + "…"
