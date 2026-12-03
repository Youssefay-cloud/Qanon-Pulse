import re

from transform.arabic_text import normalize

# Ordinal words, already normalized (alef variants folded by normalize()).
ORDINALS = {
    "الاولى": 1, "اولى": 1,
    "الثانية": 2, "ثانية": 2,
    "الثالثة": 3, "ثالثة": 3,
    "الرابعة": 4, "رابعة": 4,
    "الخامسة": 5, "خامسة": 5,
    "السادسة": 6, "سادسة": 6,
    "السابعة": 7, "سابعة": 7,
    "الثامنة": 8, "ثامنة": 8,
    "التاسعة": 9, "تاسعة": 9,
    "العاشرة": 10, "عاشرة": 10,
    "الحادية عشرة": 11,
    "الثانية عشرة": 12,
    "الثالثة عشرة": 13,
}


def normalize_article_number(raw) -> str | None:
    """Canonical article number used for keys.

    '05'             -> '5'
    '١٢٤'            -> '124'
    '11 مكرر'        -> '11-1'
    '18 مكرر ثانيا'  -> '18-2'
    'الاولى'         -> 'ord-1'
    anything else    -> normalized text (fallback, never dropped)
    """
    if raw is None:
        return None

    s = normalize(str(raw))
    if not s:
        return None

    # Plain number: remove leading zeros.
    if re.fullmatch(r"[0-9]+", s):
        return str(int(s))

    # Repeated article: "11 مكرر" -> "11-1"
    m = re.fullmatch(r"([0-9]+)\s*مكرر\s*(.*)", s)
    if m:
        base = str(int(m.group(1)))
        tail = m.group(2)
        if "ثانيا" in tail:
            return f"{base}-2"
        if "ثالثا" in tail:
            return f"{base}-3"
        return f"{base}-1"

    # Ordinal word: "الاولى" -> "ord-1"
    if s in ORDINALS:
        return f"ord-{ORDINALS[s]}"

    # Fallback: keep the text so no row is lost.
    return s