"""When a word, and a whole file, count as mastered.

A word is mastered from confidence level 3 up — the green check on the canvas. A
file is mastered when every one of its words is, and learned when every word is
at level 2 or above. A word whose level is not known yet (0) holds the file back
like a level 1 does; an empty file has no status to show.

Such a word is pending: it still has to reach level 2, which the server grants
at CONFIDENCE_2_AT correct answers. The words that lag are those of the file's
lowest stage: the pending ones while there are any, else those at level 2,
which still have to reach level 3 at CONFIDENCE_3_AT.
"""
from enum import Enum
from typing import Callable, Dict, Iterable, Optional, Sequence, Tuple

from word_progress import CONFIDENCE_2_AT, CONFIDENCE_3_AT

LEARNED_LEVEL = 2
MASTERED_LEVEL = 3
LEARNED_COLOR = "#185FA5"
MASTERED_COLOR = "#1D9E75"


class FileStatus(Enum):
    EMPTY = "empty"
    IN_PROGRESS = "in_progress"
    LEARNED = "learned"
    MASTERED = "mastered"


def _level(word_data: Dict) -> int:
    return word_data.get('confidenceLevel') or 0


def is_mastered(word_data: Dict) -> bool:
    return _level(word_data) >= MASTERED_LEVEL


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
    return _level(word_data) < LEARNED_LEVEL


def _is_learned(word_data: Dict) -> bool:
    return _level(word_data) == LEARNED_LEVEL


def _lagging_stage(words: Sequence[Dict]) -> Optional[Tuple[Callable[[Dict], bool], int]]:
    """(which words lag, the correct count that lifts them a level), or None
    when no word lags: every one is mastered, or there are none."""
    if any(is_pending(w) for w in words):
        return is_pending, CONFIDENCE_2_AT
    if any(_is_learned(w) for w in words):
        return _is_learned, CONFIDENCE_3_AT
    return None


def answers_to_next_level(words: Iterable[Dict]) -> int:
    """Correct answers the furthest lagging word still needs for its next level.

    0 when no word lags, or when the lagging ones already have the answers and
    only wait for the server to raise their level.
    """
    words = list(words)
    stage = _lagging_stage(words)
    if stage is None:
        return 0
    lags, target = stage
    return max(max(0, target - w.get('correctCount', 0)) for w in words if lags(w))


def next_lagging(words: Sequence[Dict], after: Optional[int]) -> Optional[int]:
    """Index of the first lagging word after `after`, wrapping; Tab's order."""
    stage = _lagging_stage(words)
    if stage is None:
        return None
    lags, _target = stage
    count = len(words)
    start = 0 if after is None else int(after) + 1
    for offset in range(count):
        index = (start + offset) % count
        if lags(words[index]):
            return index
    return None
