import re
import time

import pytest
from f1_core.news.normalize import MAX_INPUT, canonical_url, clean_text


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("http://Example.com/a/?utm_source=x&id=2#top", "https://example.com/a?id=2"),
        ("https://example.com/a/", "https://example.com/a"),
        ("not a url", "not a url"),
        ("https://example.com/a?fbclid=abc", "https://example.com/a"),
        (
            "https://example.com/a?gclid=1&ref=rss&utm_medium=x&b=2&a=1",
            "https://example.com/a?b=2&a=1",
        ),
        ("https://example.com/", "https://example.com"),
        ("javascript:alert(1)", "javascript:alert(1)"),
    ],
)
def test_canonical_url(raw: str, expected: str) -> None:
    assert canonical_url(raw) == expected


def test_clean_text_strips_script_and_entities() -> None:
    assert clean_text("<p>Hi <script>alert(1)</script>&amp; bye</p>") == "Hi & bye"


def test_clean_text_strips_style_and_collapses_whitespace() -> None:
    assert clean_text("<style>p{}</style><p>a\n\n  b</p>\t<br/>c") == "a b c"


def test_clean_text_removes_entity_encoded_tags() -> None:
    assert clean_text("&lt;img src=x onerror=alert(1)&gt;safe") == "safe"


def test_clean_text_truncates_at_word_boundary_with_ellipsis() -> None:
    out = clean_text("word " * 100, max_len=28)
    assert len(out) <= 28
    assert out == "word word word word word…"


def test_clean_text_short_text_is_unchanged() -> None:
    assert clean_text("Short title", max_len=280) == "Short title"


def test_clean_text_single_long_word_is_hard_cut() -> None:
    assert clean_text("x" * 50, max_len=10) == "x" * 9 + "…"


@pytest.mark.parametrize("chunk", ["<script>", "<style>", "<", "<script x", "</script"])
def test_hostile_repetition_is_fast(chunk: str) -> None:
    payload = chunk * (200 * 1024 // len(chunk))
    start = time.process_time()  # CPU time: wall time is noisy on a loaded machine
    out = clean_text(payload)
    assert time.process_time() - start < 0.5
    assert re.search(r"<[A-Za-z/!?]", out) is None  # a lone "<" is plain text, not a tag


def test_unclosed_script_swallows_rest() -> None:
    assert clean_text("before <script>alert(1) after") == "before"


def test_input_is_capped() -> None:
    assert clean_text("a " * 200_000, max_len=10**6) == " ".join(["a"] * (MAX_INPUT // 2))


def test_javascript_urls_are_not_preserved() -> None:
    out = clean_text('<a href="javascript:alert(1)">click</a> <img src=x onerror="alert(2)">')
    assert out == "click"
