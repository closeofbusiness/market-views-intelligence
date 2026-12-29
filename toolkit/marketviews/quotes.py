"""Is the quoted sentence really in the document?

A model that extracts a number must also return the sentence it read. Code checks the sentence
word for word, and that the number stands in it. What fails is dropped, not repaired.
"""
from __future__ import annotations

import re
import unicodedata

_SAME = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-",
                       "\u2014": "-", "\u2212": "-", "\u00ad": None})


def normalise(text: str) -> str:
    """Same words, whatever the line breaks, ligatures and quote marks."""
    return " ".join(unicodedata.normalize("NFKC", text).translate(_SAME).split()).casefold()


def quote_in(quote: str, document: str, *, min_words: int = 4) -> bool:
    q = normalise(quote)
    return len(q.split()) >= min_words and q in normalise(document)


def number_in(value: float, quote: str) -> bool:
    """True when the quote prints `value`, with a point or a comma as decimal mark."""
    for raw in re.findall(r"\d[\d.,]*", quote):
        raw = raw.rstrip(".,")
        readings = {raw.replace(",", ""), raw.replace(".", "").replace(",", ".")}
        for r in readings:
            try:
                if abs(float(r) - abs(value)) < 1e-9:
                    return True
            except ValueError:
                continue
    return False
