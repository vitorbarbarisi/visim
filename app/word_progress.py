"""Rules that turn a word's correct-answer count into visibility and dots.

The count lives on the word-api (correct_count). A word keeps a local copy:
the server total plus the answers not yet sent (pendingCorrect), so the dots
move at once even offline. Raising confidence_level at 10, 20 and
51 is the server's job.
"""
from typing import Dict, Optional, Tuple

HIDE_PINYIN_AT = 1
CONFIDENCE_2_AT = 10
CONFIDENCE_3_AT = 20
DOTS_PER_ROUND = 10


def register_correct(word_data: Dict) -> None:
    """Count one correct answer locally and apply the milestone it reaches.

    The answer is queued in pendingCorrect until the word-api takes it.
    Milestones match on equality so a manual Cmd+P/Cmd+T holds until the next
    one, and nothing is forced again past the last.
    """
    word_data['correctCount'] = word_data.get('correctCount', 0) + 1
    word_data['pendingCorrect'] = word_data.get('pendingCorrect', 0) + 1
    count = word_data['correctCount']
    if count in (HIDE_PINYIN_AT, CONFIDENCE_2_AT, CONFIDENCE_3_AT):
        word_data['hasPinyin'] = False
    if count == CONFIDENCE_3_AT:
        word_data['hasTranslation'] = False


def apply_server_progress(word_data: Dict, server_count: Optional[int],
                          level: Optional[int]) -> bool:
    """Take the server's correct_count and confidence_level; True if either changed.

    A word still waiting to seed the server with its old per-file count keeps
    that count: it is what the seed sends.
    """
    changed = False
    if server_count is not None and not word_data.get('seedCorrect'):
        total = server_count + word_data.get('pendingCorrect', 0)
        if total != word_data.get('correctCount', 0):
            word_data['correctCount'] = total
            changed = True
    if level is not None and level != word_data.get('confidenceLevel', 0):
        word_data['confidenceLevel'] = level
        changed = True
    return changed


def seed_amount(local_count: int, server_count: int) -> int:
    """Answers to add so the server is at least at the old per-file count."""
    return max(0, local_count - server_count)


def dots(count: int) -> Tuple[int, int]:
    """(round, filled dots) to draw: round 1 up to 9, round 2 from 10 on.

    Reaching 10 empties the row for round 2; 20 and beyond stay full.
    """
    if count >= CONFIDENCE_3_AT:
        return 2, DOTS_PER_ROUND
    if count >= CONFIDENCE_2_AT:
        return 2, count - CONFIDENCE_2_AT
    return 1, max(0, count)
