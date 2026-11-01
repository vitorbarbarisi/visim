"""Undo stack for canvas edits.

Holds zero-argument callables and knows nothing about words: whoever makes a
change records how to reverse it. Undos run newest first, so each one finds
the document exactly as its change left it — which is what lets an undo keep
using the index the word had at the time.
"""
from collections import deque
from typing import Callable


class EditHistory:
    MAX_ENTRIES = 100

    def __init__(self):
        self._undos = deque(maxlen=self.MAX_ENTRIES)

    def record(self, undo: Callable[[], None]) -> None:
        self._undos.append(undo)

    def undo(self) -> bool:
        """Reverse the latest change. False when there is nothing to reverse."""
        if not self._undos:
            return False
        self._undos.pop()()
        return True

    def clear(self) -> None:
        self._undos.clear()
