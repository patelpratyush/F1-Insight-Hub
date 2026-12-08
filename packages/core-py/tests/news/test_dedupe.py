from f1_core.news.dedupe import is_near_duplicate, simhash64, title_tokens


def test_near_duplicate_titles_detected() -> None:
    a = simhash64("Verstappen wins dramatic Monaco Grand Prix")
    b = simhash64("Verstappen wins dramatic Monaco GP")
    assert is_near_duplicate(a, b)


def test_case_punctuation_and_stopwords_ignored() -> None:
    a = simhash64("Norris takes pole in Singapore!")
    b = simhash64("NORRIS TAKES POLE AT SINGAPORE")
    assert a == b


def test_unrelated_titles_not_duplicates() -> None:
    a = simhash64("Verstappen wins dramatic Monaco Grand Prix")
    b = simhash64("Ferrari confirm new technical director for next season")
    assert not is_near_duplicate(a, b)


def test_signature_is_64_bit_and_deterministic() -> None:
    a = simhash64("Hamilton leads opening practice in Bahrain")
    assert 0 <= a < 2**64
    assert a == simhash64("Hamilton leads opening practice in Bahrain")


def test_short_and_empty_titles() -> None:
    assert simhash64("Pole") == simhash64("pole")
    assert simhash64("") == 0
    assert title_tokens("The a of") == []


def test_max_distance_boundary() -> None:
    assert is_near_duplicate(0, 0b111)
    assert not is_near_duplicate(0, 0b1111)
    assert is_near_duplicate(0, 0b1111, max_distance=4)
