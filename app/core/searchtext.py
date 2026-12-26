"""Text preparation for product search (app/services/search.py): the stored search text of a product and the
parsed form of a buyer's query. Pure functions, also used by the migration that fills the stored text."""

import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal

# ---------- Ge'ez script -> Latin letters ----------
# The Ethiopic block (U+1200-U+137F) is laid out in rows of 8: one consonant in 8 vowel orders. The first codepoint
# of each row maps to its consonant; the offset in the row gives the vowel. "" marks a row of vowel carriers (አ, ዐ).
_ROWS = {
    0x1200: "h", 0x1208: "l", 0x1210: "h", 0x1218: "m", 0x1220: "s", 0x1228: "r", 0x1230: "s", 0x1238: "sh",
    0x1240: "q", 0x1248: "qw", 0x1250: "q", 0x1258: "qw", 0x1260: "b", 0x1268: "v", 0x1270: "t", 0x1278: "ch",
    0x1280: "h", 0x1288: "hw", 0x1290: "n", 0x1298: "ny", 0x12A0: "", 0x12A8: "k", 0x12B0: "kw", 0x12B8: "h",
    0x12C0: "hw", 0x12C8: "w", 0x12D0: "", 0x12D8: "z", 0x12E0: "zh", 0x12E8: "y", 0x12F0: "d", 0x12F8: "d",
    0x1300: "j", 0x1308: "g", 0x1310: "gw", 0x1318: "g", 0x1320: "t", 0x1328: "ch", 0x1330: "p", 0x1338: "ts",
    0x1340: "ts", 0x1348: "f", 0x1350: "p",
}
# vowel of each order; the 6th order is usually spoken without a vowel ("ላፕቶፕ" -> "laptop")
_VOWELS = ("e", "u", "i", "a", "e", "", "o", "wa")
_GEEZ = re.compile(r"[\u1200-\u137F]")


def _syllable(ch: str) -> str | None:
    cp = ord(ch)
    base = cp - (cp - 0x1200) % 8
    if base not in _ROWS:
        return None
    consonant, vowel = _ROWS[base], _VOWELS[(cp - 0x1200) % 8]
    if not consonant:  # a vowel carrier: the first order is spoken "a" (አበበ -> abebe)
        return "a" if vowel == "e" and (cp - 0x1200) % 8 == 0 else (vowel or "i")
    return consonant + vowel


def transliterate(word: str) -> str:
    """Latin letters for the Ge'ez letters of `word` (others are kept): "ሻማ" -> "shama"."""
    return "".join(_syllable(ch) or ch if _GEEZ.match(ch) else ch for ch in word)


# ---------- normalizing ----------
_NON_WORD = re.compile(r"[^\w\u1200-\u137F]+")


def words(text: str) -> list[str]:
    """Lowercase words without punctuation; Ethiopic punctuation (። ፣ ...) counts as punctuation."""
    text = unicodedata.normalize("NFKC", text or "").lower()
    text = re.sub(r"[\u1361-\u1368]", " ", text)
    return [w for w in _NON_WORD.split(text) if w and w != "_"]


def indexed(text: str) -> str:
    """The stored form of `text`: its words, each word in Ge'ez followed by its transliteration."""
    out: list[str] = []
    for w in words(text):
        out.append(w)
        if _GEEZ.search(w):
            out.append(transliterate(w))
    return " ".join(out)


def product_head(title: str, brand: str, category_names: list[str]) -> str:
    return indexed(" ".join([title, brand, *category_names]))


def product_body(description: str, attributes: dict, options: list) -> str:
    parts = [description[:1000]]
    parts += [f"{k} {v}" for k, v in (attributes or {}).items()]
    for o in options or []:
        parts += [str(o.get("name", "")), *map(str, o.get("values", []))]
    return indexed(" ".join(parts))


# ---------- words with the same meaning ----------
# English and Amharic only; Afaan Oromoo and Tigrinya groups wait for a native speaker.
SYNONYMS: list[set[str]] = [
    {"phone", "phones", "mobile", "smartphone", "ስልክ"},
    {"shoe", "shoes", "sneakers", "ጫማ"},
    {"dress", "ቀሚስ"},
    {"bag", "bags", "handbag", "ቦርሳ"},
    {"clothes", "clothing", "ልብስ"},
    {"watch", "ሰዓት"},
    {"perfume", "ሽቶ"},
    {"laptop", "computer", "ኮምፒውተር", "ላፕቶፕ"},
    {"hair", "wig", "ፀጉር", "ጸጉር"},
    {"coffee", "ቡና"},
    {"honey", "ማር"},
    {"butter", "ቅቤ"},
    {"spice", "spices", "ቅመም"},
    {"jewelry", "ጌጣጌጥ"},
    {"book", "books", "መጽሐፍ"},
]
# a group is found by any of its words, and by the Latin spelling of its Ge'ez words: buyers type "chama" for ጫማ
_SYN_INDEX = {form: g for g in SYNONYMS for w in g for form in ((w, transliterate(w)) if _GEEZ.search(w) else (w,))}


def alternatives(word: str) -> list[str]:
    """`word` and the stored forms it should also match: its same-meaning words and their transliterations."""
    group = _SYN_INDEX.get(word, {word})
    out: list[str] = []
    for w in sorted(group, key=lambda x: (x != word, x)):
        for form in (w, transliterate(w)) if _GEEZ.search(w) else (w,):
            if form not in out:
                out.append(form)
    return out


# ---------- price limits in the query ----------
_NUM = r"(\d[\d,]*(?:\.\d+)?)"
_MAX_BEFORE = re.compile(r"(?:under|below|less\s+than|cheaper\s+than|max|up\s+to|<)\s*" + _NUM)
_MIN_BEFORE = re.compile(r"(?:over|above|more\s+than|min|from|>)\s*" + _NUM)
_MAX_AFTER = re.compile(r"(?:ከ\s*)?" + _NUM + r"\s*(?:ብር\s*)?(?:በታች|ያነሰ|የማይበልጥ)")
_MIN_AFTER = re.compile(r"(?:ከ\s*)?" + _NUM + r"\s*(?:ብር\s*)?(?:በላይ|የሚበልጥ)")
_CURRENCY = {"birr", "br", "etb", "ብር"}


def _amount(s: str) -> Decimal:
    return Decimal(s.replace(",", ""))


@dataclass
class Query:
    words: list[str] = field(default_factory=list)
    max_price: Decimal | None = None
    min_price: Decimal | None = None


def parse(text: str) -> Query:
    """Split a buyer's text into search words and price limits: "phone under 10,000 birr" -> ["phone"], max 10000."""
    text = unicodedata.normalize("NFKC", text or "").lower()[:100]
    q = Query()
    for pattern, attr in ((_MAX_AFTER, "max_price"), (_MIN_AFTER, "min_price"),
                          (_MAX_BEFORE, "max_price"), (_MIN_BEFORE, "min_price")):
        m = pattern.search(text)
        if m and getattr(q, attr) is None:
            setattr(q, attr, _amount(m.group(1)))
            text = text[: m.start()] + " " + text[m.end():]
    q.words = [w for w in words(text) if w not in _CURRENCY][:6]
    return q
