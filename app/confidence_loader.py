"""Read the server's confidence level of every word in the open file."""
from typing import Callable, Dict, List, Optional, Set

from word_info_parser import extract_confidence


class ConfidenceLoader:
    """Ask the word-api for each word's level, one word at a time.

    The reads go out with count=false, so they leave the server's `calls`
    counter alone. Only a level that differs from the one already saved in the
    word is reported. A word whose lookup failed is asked again on retry_now().
    """

    def __init__(self, fetch: Callable[[str], Optional[Dict]], tasks,
                 on_loaded: Callable[[Dict, int], None]):
        self._fetch = fetch
        self._tasks = tasks
        self._on_loaded = on_loaded
        self._words: List[Dict] = []
        self._load_token = 0  # bumped per file, to discard results of the last one
        self._answered: Set[int] = set()
        self._attempted: Set[int] = set()
        self._running = False

    def start(self, words: List[Dict]) -> None:
        """Begin on a freshly loaded file, abandoning the previous one."""
        self._load_token += 1
        self._words = words
        self._answered = set()
        self._running = False
        self._begin_pass()

    def retry_now(self) -> None:
        """Ask again for the words that went unanswered, e.g. after a reconnect."""
        if not self._running:
            self._begin_pass()

    def _begin_pass(self) -> None:
        self._attempted = set()
        self._running = True
        self._fetch_next(self._load_token)

    def _fetch_next(self, token: int) -> None:
        word_data = next((w for w in self._words
                          if id(w) not in self._answered
                          and id(w) not in self._attempted), None)
        if word_data is None:
            self._running = False
            return

        self._attempted.add(id(word_data))
        word = word_data['word']
        self._tasks.submit(
            lambda: self._fetch(word),
            lambda info: self._on_result(token, word_data, word, info),
            lambda _error: self._on_result(token, word_data, word, None),
        )

    def _on_result(self, token: int, word_data: Dict, word: str,
                   info: Optional[Dict]) -> None:
        if token != self._load_token:
            return
        if info and word_data['word'] == word:
            self._answered.add(id(word_data))
            level = extract_confidence(info)
            if level is not None and level != word_data.get('confidenceLevel', 0):
                self._on_loaded(word_data, level)
        self._fetch_next(token)
