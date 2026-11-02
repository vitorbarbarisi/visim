"""Fill in the visible words of an open file with data from the word-api."""
from typing import Callable, Dict, List, Optional, Set


class WordEnricher:
    """Fetch what the open file's words are missing, one word at a time.

    Only words with something missing are asked for: every GET bumps the word's
    `calls` counter on the server. A failed lookup is retried with a growing
    delay for as long as the file stays open.
    """
    RETRY_DELAYS_MS = (2000, 4000, 8000, 16000, 30000)

    def __init__(self, fetch: Callable[[str], Optional[Dict]], tasks,
                 schedule: Callable[[int, Callable[[], None]], object],
                 on_fetched: Callable[[Dict, Dict], None]):
        self._fetch = fetch
        self._tasks = tasks
        self._schedule = schedule
        self._on_fetched = on_fetched
        self._words: List[Dict] = []
        self._load_token = 0  # bumped per file, to discard results of the last one
        self._timer_token = 0  # bumped to disarm a pending retry
        self._running = False
        self._retry_index = 0
        # Answered by the server: asking again would not fill what it lacks.
        self._answered: Set[int] = set()
        self._attempted: Set[int] = set()

    def start(self, words: List[Dict]) -> None:
        """Begin on a freshly loaded file, abandoning the previous one."""
        self._load_token += 1
        self._words = words
        self._answered = set()
        self._running = False
        self._restart_pass()

    def retry_now(self) -> None:
        """Skip the wait, e.g. when the server has just come back."""
        if not self._running:
            self._restart_pass()

    def _restart_pass(self) -> None:
        self._timer_token += 1
        self._retry_index = 0
        self._begin_pass()

    def _begin_pass(self) -> None:
        self._attempted = set()
        self._running = True
        self._fetch_next(self._load_token)

    def _pending(self) -> List[Dict]:
        return [w for w in self._words
                if id(w) not in self._answered and needs_data(w)]

    def _fetch_next(self, token: int) -> None:
        pending = self._pending()
        word_data = next((w for w in pending if id(w) not in self._attempted), None)
        if word_data is None:
            self._running = False
            if pending:
                self._schedule_retry(token)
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
        # An edited word got its own fetch for the new text.
        if info and word_data['word'] == word:
            self._answered.add(id(word_data))
            self._on_fetched(word_data, info)
        self._fetch_next(token)

    def _schedule_retry(self, token: int) -> None:
        delay = self.RETRY_DELAYS_MS[
            min(self._retry_index, len(self.RETRY_DELAYS_MS) - 1)]
        self._retry_index += 1
        self._timer_token += 1
        timer_token = self._timer_token

        def fire() -> None:
            if (token == self._load_token and timer_token == self._timer_token
                    and not self._running):
                self._begin_pass()

        self._schedule(delay, fire)


def needs_data(word_data: Dict) -> bool:
    """True when a word is showing pinyin or translation but lacks what it needs."""
    has_pinyin = word_data.get('hasPinyin')
    has_translation = word_data.get('hasTranslation')
    if not (has_pinyin or has_translation):
        return False
    return bool((has_pinyin and not word_data.get('pinyin'))
                or (has_translation and not word_data.get('translation'))
                or not word_data.get('tonePair'))
