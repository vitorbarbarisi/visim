"""Send the confidence level earned by correct answers to the word-api."""
from typing import Callable, Dict, List, Optional, Set

from word_progress import target_confidence


class ConfidenceSync:
    """Push pending levels one word at a time.

    What is pending is derived from the word itself (count vs syncedConfidence),
    both saved in the CSV, so a level that failed to send goes out again on the
    next call, even after a restart.
    """

    def __init__(self, api, tasks, on_synced: Callable[[Dict, int], None]):
        self._api = api
        self._tasks = tasks
        self._on_synced = on_synced
        self._words: List[Dict] = []
        self._attempted: Set[int] = set()
        self._running = False

    def sync_pending(self, words: List[Dict]) -> None:
        self._words = words
        self._attempted = set()
        if not self._running:
            self._send_next()

    def _send_next(self) -> None:
        word_data = next((w for w in self._words
                          if id(w) not in self._attempted and is_pending(w)), None)
        if word_data is None:
            self._running = False
            return

        self._running = True
        self._attempted.add(id(word_data))
        word = word_data['word']
        level = target_confidence(word_data.get('correctCount', 0))
        self._tasks.submit(
            lambda: self._raise_confidence(word, level),
            lambda actual: self._on_result(word_data, word, level, actual),
            lambda _error: self._send_next(),
        )

    def _raise_confidence(self, word: str, level: int) -> Optional[int]:
        """The level the word ended up on, or None if it couldn't be settled.

        Counts are per file, so a word may already stand higher than this file
        has earned; it must never go down.
        """
        info = self._api.fetch_word_info(word)
        if not info:
            return None
        current = info.get('confidence_level') or 0
        if current >= level:
            return current
        return level if self._api.update_confidence(word, level) else None

    def _on_result(self, word_data: Dict, word: str, level: int,
                   actual: Optional[int]) -> None:
        if actual is not None and word_data['word'] == word:
            word_data['syncedConfidence'] = level
            self._on_synced(word_data, actual)
        self._send_next()


def is_pending(word_data: Dict) -> bool:
    level = target_confidence(word_data.get('correctCount', 0))
    return level is not None and level > word_data.get('syncedConfidence', 0)
