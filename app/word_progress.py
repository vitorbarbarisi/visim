"""Rules that turn a word's correct-answer count into visibility and confidence."""
from typing import Dict, Optional, Tuple

HIDE_PINYIN_AT = 1
CONFIDENCE_2_AT = 10
CONFIDENCE_3_AT = 20
DOTS_PER_ROUND = 10


def register_correct(word_data: Dict) -> None:
    """Count one correct answer and apply the milestone it reaches, if any.

    Milestones match on equality so a manual Cmd+P/Cmd+T holds until the next
    one, and nothing is forced again past the last.
    """
    word_data['correctCount'] = word_data.get('correctCount', 0) + 1
    count = word_data['correctCount']
    if count in (HIDE_PINYIN_AT, CONFIDENCE_2_AT, CONFIDENCE_3_AT):
        word_data['hasPinyin'] = False
    if count == CONFIDENCE_3_AT:
        word_data['hasTranslation'] = False


def target_confidence(count: int) -> Optional[int]:
    """The confidence level a count has earned; None before the first milestone."""
    if count >= CONFIDENCE_3_AT:
        return 3
    if count >= CONFIDENCE_2_AT:
        return 2
    return None


def dots(count: int) -> Tuple[int, int]:
    """(round, filled dots) to draw: round 1 up to 9, round 2 from 10 on.

    Reaching 10 empties the row for round 2; 20 and beyond stay full.
    """
    if count >= CONFIDENCE_3_AT:
        return 2, DOTS_PER_ROUND
    if count >= CONFIDENCE_2_AT:
        return 2, count - CONFIDENCE_2_AT
    return 1, max(0, count)
