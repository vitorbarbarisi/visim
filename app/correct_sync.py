"""Send correct answers counted offline-first to the word-api."""
from typing import Callable, Dict, List, Optional, Set

from word_info_parser import apply_progress, extract_correct_count
from word_progress import seed_amount


class CorrectSync:
    """Push pending correct answers one word at a time.

    What is pending lives in the word itself (pendingCorrect, and seedCorrect
    for a count carried over from a file saved before the server kept it),
    both saved in the CSV, so answers that failed to send go out again on the
    next call, even after a restart.
    """

    def __init__(self, api, tasks, on_synced: Callable[[Dict], None]):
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
        pending = word_data.get('pendingCorrect', 0)
        seed = word_data.get('seedCorrect', False)
        # The answers counted before this file reached the server.
        seed_base = word_data.get('correctCount', 0) - pending
        self._tasks.submit(
            lambda: self._send(word, pending, seed_base if seed else None),
            lambda info: self._on_result(word_data, word, pending, seed, info),
            lambda _error: self._send_next(),
        )

    def _send(self, word: str, pending: int,
              seed_base: Optional[int]) -> Optional[Dict]:
        """The word as the server has it afterwards, or None if that failed."""
        amount = pending
        if seed_base is not None:
            info = self._api.fetch_word_info(word)
            if not info:
                return None
            amount += seed_amount(seed_base, extract_correct_count(info) or 0)
            if amount == 0:
                return info  # the server already holds at least this file's count
        return self._api.register_correct(word, amount)

    def _on_result(self, word_data: Dict, word: str, pending: int, seed: bool,
                   info: Optional[Dict]) -> None:
        if info and word_data['word'] == word:
            # Answers given while this was in flight stay pending.
            word_data['pendingCorrect'] = word_data.get('pendingCorrect', 0) - pending
            if seed:
                word_data['seedCorrect'] = False
            apply_progress(word_data, info)
            self._on_synced(word_data)
        self._send_next()


def is_pending(word_data: Dict) -> bool:
    return (word_data.get('pendingCorrect', 0) > 0
            or bool(word_data.get('seedCorrect')))
