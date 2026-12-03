"""When a word, and a whole file, count as mastered.

A word is mastered at confidence level 3 — the green check on the canvas. A
file is mastered when every one of its words is, and learned when every word is
at level 2 or above. A word whose level is not known yet (0) holds the file back
like a level 1 does; an empty file has no status to show.
"""
from enum import Enum
from typing import Dict, Iterable

LEARNED_LEVEL = 2
MASTERED_LEVEL = 3
LEARNED_COLOR = "#185FA5"
MASTERED_COLOR = "#1D9E75"


class FileStatus(Enum):
    EMPTY = "empty"
    IN_PROGRESS = "in_progress"
    LEARNED = "learned"
    MASTERED = "mastered"


def is_mastered(word_data: Dict) -> bool:
    return word_data.get('confidenceLevel') == MASTERED_LEVEL


def all_mastered(words: Iterable[Dict]) -> bool:
    words = list(words)
    return bool(words) and all(is_mastered(w) for w in words)


def file_status(words: Iterable[Dict]) -> FileStatus:
    words = list(words)
    if not words:
        return FileStatus.EMPTY
    if all_mastered(words):
        return FileStatus.MASTERED
    if all(w.get('confidenceLevel') in (LEARNED_LEVEL, MASTERED_LEVEL) for w in words):
        return FileStatus.LEARNED
    return FileStatus.IN_PROGRESS
