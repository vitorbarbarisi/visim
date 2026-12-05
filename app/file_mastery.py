"""When a word, and a whole file, count as mastered.

A word is mastered at confidence level 3 — the green check on the canvas. A
file is mastered when every one of its words is, and learned when every word is
at level 2 or above. A word whose level is not known yet (0) holds the file back
like a level 1 does; an empty file has no status to show.

Such a word is pending: it still has to reach level 2, which the server grants
at CONFIDENCE_2_AT correct answers.
"""
from enum import Enum
from typing import Dict, Iterable, Optional, Sequence

from word_progress import CONFIDENCE_2_AT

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
    if not any(is_pending(w) for w in words):
        return FileStatus.LEARNED
    return FileStatus.IN_PROGRESS


def is_pending(word_data: Dict) -> bool:
    """Below level 2, or with a level the server has not told us yet."""
    return word_data.get('confidenceLevel') not in (LEARNED_LEVEL, MASTERED_LEVEL)


def answers_to_learned(words: Iterable[Dict]) -> int:
    """Correct answers the furthest pending word still needs to reach level 2.

    0 when no word is pending, or when the pending ones already have the
    answers and only wait for the server to raise their level.
    """
    return max((max(0, CONFIDENCE_2_AT - w.get('correctCount', 0))
                for w in words if is_pending(w)), default=0)


def next_pending(words: Sequence[Dict], after: Optional[int]) -> Optional[int]:
    """Index of the first pending word after `after`, wrapping; Tab's order."""
    count = len(words)
    start = 0 if after is None else int(after) + 1
    for offset in range(count):
        index = (start + offset) % count
        if is_pending(words[index]):
            return index
    return None
