"""Header widget: the word-api server's IP and a dot showing the connection.

Knows nothing about HTTP or config — it shows a state it is told about and
reports what the user typed through `on_apply`, applied on Enter or when the
field loses focus (same as subrim's "Servidor" field).
"""
import tkinter as tk
from tkinter import ttk
from typing import Callable

from connection_monitor import CONNECTED, CONNECTING, DISCONNECTED

LABEL = "Servidor"
ENTRY_WIDTH = 16
STATE_COLORS = {
    CONNECTED: "#27AE60",
    CONNECTING: "#E67E22",
    DISCONNECTED: "#E74C3C",
}


class ServerField:
    def __init__(self, parent, initial: str, on_apply: Callable[[str], None]):
        self.frame = ttk.Frame(parent)
        self._on_apply = on_apply
        self._applied = initial
        self.var = tk.StringVar(value=initial)
        self._build()

    def _build(self) -> None:
        ttk.Label(self.frame, text=LABEL, foreground="#777").pack(side=tk.LEFT)
        self.entry = ttk.Entry(self.frame, textvariable=self.var,
                               width=ENTRY_WIDTH)
        self.entry.pack(side=tk.LEFT, padx=(6, 4))
        for seq in ("<Return>", "<KP_Enter>"):
            self.entry.bind(seq, self._apply_and_leave)
        self.entry.bind("<FocusOut>", self._apply)
        self.icon = ttk.Label(self.frame, text="●", font=("", 14),
                              foreground=STATE_COLORS[CONNECTING])
        self.icon.pack(side=tk.LEFT)

    def _apply(self, _event=None) -> None:
        text = self.var.get().strip()
        if text == self._applied:
            return
        self._applied = text
        self._on_apply(text)

    def _apply_and_leave(self, _event=None) -> str:
        self._apply()
        # Hand the keyboard back to the app so Tab and the word shortcuts work
        # again right after confirming the address.
        self.frame.winfo_toplevel().focus_set()
        return "break"

    def set_state(self, state: str) -> None:
        try:
            self.icon.configure(foreground=STATE_COLORS.get(
                state, STATE_COLORS[DISCONNECTED]))
        except tk.TclError:
            pass  # widget torn down mid-teardown
