"""Send a batch of word edits to the word-api."""
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List

from word_edits import CONFIDENCE, PINYIN, WordEdit


@dataclass
class CommitResult:
    saved: Dict[str, Dict] = field(default_factory=dict)  # word -> API response
    failed: List[str] = field(default_factory=list)


def build_payloads(edits: Iterable[WordEdit]) -> Dict[str, Dict]:
    """One PATCH body per word.

    A null tone_pair goes along with a new pinyin on purpose: the server derives
    the tone from the pinyin, but only stores tone_pair when the body names it.
    Without this the word would keep the tones of its old pinyin.
    """
    payloads: Dict[str, Dict] = {}
    for edit in edits:
        body = payloads.setdefault(edit.word, {})
        body[edit.field] = (int(edit.value) if edit.field == CONFIDENCE
                            else edit.value)
        if edit.field == PINYIN:
            body['tone_pair'] = None
    return payloads


class WordEditCommitter:
    """There is no batch endpoint, so a commit is not atomic: each word lands or
    fails on its own, and the result tells which."""

    def __init__(self, api, tasks):
        self._api = api
        self._tasks = tasks

    def commit(self, edits: Iterable[WordEdit],
               on_done: Callable[[CommitResult], None]) -> None:
        payloads = build_payloads(edits)
        self._tasks.submit(
            lambda: self._send(payloads),
            on_done,
            lambda _error: on_done(CommitResult(failed=list(payloads))),
        )

    def _send(self, payloads: Dict[str, Dict]) -> CommitResult:
        result = CommitResult()
        for word, body in payloads.items():
            response = self._api.update_word(word, body)
            if response is None:
                result.failed.append(word)
            else:
                result.saved[word] = response
        return result
