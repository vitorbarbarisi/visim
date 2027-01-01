"""Uncommitted edits to word fields. Pure logic: no Tk, no HTTP."""
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

PINYIN = 'pinyin'
TRANSLATION = 'translation'
CONFIDENCE = 'confidence_level'

FIELD_LABELS = {
    PINYIN: 'Pinyin',
    TRANSLATION: 'Tradução',
    CONFIDENCE: 'Confidence',
}

_CONFIDENCE_LEVELS = ('1', '2', '3', '4')  # the range the word-api accepts


@dataclass(frozen=True)
class WordEdit:
    word: str
    field: str
    original: str
    value: str


def normalize_edit(field: str, text: str) -> Optional[str]:
    """The value to store for what was typed, or None if it is not acceptable."""
    value = text.strip()
    if field == CONFIDENCE:
        return value if value in _CONFIDENCE_LEVELS else None
    return value or None


class PendingEdits:
    """Edits waiting for a commit, keyed by word text.

    Keying by text rather than by table row lets them outlive the rows: they
    survive moving to another word and show up on every tab listing the word.
    """

    def __init__(self) -> None:
        self._edits: Dict[Tuple[str, str], WordEdit] = {}

    def __len__(self) -> int:
        return len(self._edits)

    def set(self, word: str, field: str, original: str, value: str) -> None:
        """Record an edit. Typing the original value back undoes it, and the
        first original stands however many times the cell is edited."""
        key = (word, field)
        known = self._edits.get(key)
        base = known.original if known else original
        if value == base:
            self._edits.pop(key, None)
        else:
            self._edits[key] = WordEdit(word, field, base, value)

    def get(self, word: str, field: str) -> Optional[WordEdit]:
        return self._edits.get((word, field))

    def all(self) -> List[WordEdit]:
        return list(self._edits.values())

    def of_word(self, word: str) -> List[WordEdit]:
        return [e for e in self._edits.values() if e.word == word]

    def remove_word(self, word: str) -> None:
        for edit in self.of_word(word):
            del self._edits[(edit.word, edit.field)]

    def clear(self) -> None:
        self._edits.clear()
