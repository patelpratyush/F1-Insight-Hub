from f1_core.fantasy.invite import ALPHABET, CODE_LENGTH, new_invite_code, normalise_invite_code
from hypothesis import given
from hypothesis import strategies as st


def test_alphabet_has_no_ambiguous_characters() -> None:
    assert not set("01ILO") & set(ALPHABET)
    assert len(set(ALPHABET)) == len(ALPHABET) == 31


@given(st.integers(min_value=0, max_value=50))
def test_codes_are_8_chars_from_the_alphabet(_: int) -> None:
    code = new_invite_code()
    assert len(code) == CODE_LENGTH == 8
    assert set(code) <= set(ALPHABET)
    assert normalise_invite_code(code) == code


def test_codes_are_not_repeated() -> None:
    assert len({new_invite_code() for _ in range(1000)}) == 1000


def test_normalise_trims_uppercases_and_strips_spaces_and_dashes() -> None:
    assert normalise_invite_code("  abcd-efgh ") == "ABCDEFGH"
    assert normalise_invite_code("AB CD EF GH") == "ABCDEFGH"


@given(st.text(max_size=20))
def test_normalise_returns_a_valid_code_or_none(raw: str) -> None:
    got = normalise_invite_code(raw)
    assert got is None or (len(got) == 8 and set(got) <= set(ALPHABET))


def test_malformed_codes_are_rejected() -> None:
    for raw in ("", "ABCDEFG", "ABCDEFGHJ", "ABCDEFG0", "ABCDEFGI", "ABCD_EFG"):
        assert normalise_invite_code(raw) is None
