"""Footer of the related-words table: pending count, discard and commit."""
import tkinter as tk
from tkinter import ttk
from typing import Callable


class RelatedEditsBar:
    def __init__(self, parent: tk.Misc, on_commit: Callable[[], None],
                 on_discard: Callable[[], None]):
        self.frame = ttk.Frame(parent)
        self._status = ttk.Label(self.frame, font=("Arial", 10))
        self._status.pack(side="left", fill="x", expand=True)
        self._commit = ttk.Button(self.frame, text="Commit", command=on_commit)
        self._commit.pack(side="right")
        self._discard = ttk.Button(self.frame, text="Descartar", command=on_discard)
        self._discard.pack(side="right", padx=(0, 6))
        self.show_pending(0)

    def show_pending(self, count: int) -> None:
        self._status.config(text=_describe(count))
        state = "normal" if count else "disabled"
        self._commit.config(state=state)
        self._discard.config(state=state)

    def show_saving(self) -> None:
        self._status.config(text="Gravando…")
        self._commit.config(state="disabled")
        self._discard.config(state="disabled")


def _describe(count: int) -> str:
    if count == 0:
        return "Nenhuma alteração pendente"
    if count == 1:
        return "1 alteração pendente"
    return f"{count} alterações pendentes"
