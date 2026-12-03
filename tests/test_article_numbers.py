from transform.article_numbers import normalize_article_number


def test_plain_number():
    assert normalize_article_number("54") == "54"


def test_leading_zero():
    assert normalize_article_number("05") == "5"


def test_arabic_digits():
    assert normalize_article_number("١٢٤") == "124"


def test_repeated_article():
    assert normalize_article_number("11 مكرر") == "11-1"


def test_repeated_second():
    assert normalize_article_number("18 مكرر ثانيًا") == "18-2"


def test_ordinal():
    assert normalize_article_number("الاولى") == "ord-1"


def test_ordinal_with_hamza():
    assert normalize_article_number("الأولى") == "ord-1"


def test_compound_ordinal():
    assert normalize_article_number("الثالثة عشرة") == "ord-13"


def test_fallback_keeps_text():
    raw = "الثانية مكررا من القانون 4 لسنة 1996"
    assert normalize_article_number(raw) == raw


def test_none():
    assert normalize_article_number(None) is None