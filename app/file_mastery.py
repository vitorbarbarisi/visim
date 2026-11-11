"""When a word, and a whole file, count as mastered.

A word is mastered at confidence level 3 — the green check on the canvas. A
file is mastered when every one of its words is; an empty file is not.
"""
from typing import Dict, Iterable

MASTERED_LEVEL = 3
MASTERED_COLOR = "#1D9E75"


def is_mastered(word_data: Dict) -> bool:
    return word_data.get('confidenceLevel') == MASTERED_LEVEL


def all_mastered(words: Iterable[Dict]) -> bool:
    words = list(words)
    return bool(words) and all(is_mastered(w) for w in words)
