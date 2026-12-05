"""The small icon after the file name that shows how far the file has come."""
import tkinter as tk
from tkinter import font as tkfont
from typing import Callable, Optional

from file_mastery import LEARNED_COLOR, MASTERED_COLOR, FileStatus

SIZE = 16
CIRCLE = (3, 3, 13, 13)
IN_PROGRESS_COLOR = "#888780"
# The count of answers left takes its icon's colour; a step darker than the
# dashed outline, as at this size the same grey washes out.
REMAINING_COLORS = {
    FileStatus.IN_PROGRESS: "#5F5E5A",
    FileStatus.LEARNED: LEARNED_COLOR,
}
REMAINING_FONT = ("Arial", 9)
REMAINING_GAP = 2


class StatusIcon:
    """Draws one FileStatus; `background` makes the canvas blend into its bar.

    Until the file is mastered the icon also shows how many answers are left,
    and the whole of it is clickable through `on_click`.
    """

    def __init__(self, parent, background: str,
                 on_click: Optional[Callable[[], None]] = None):
        self.widget = tk.Canvas(parent, width=SIZE, height=SIZE, borderwidth=0,
                                highlightthickness=0, background=background)
        self._on_click = on_click
        self._clickable = False
        self.widget.bind("<Button-1>", self._handle_click)
        self._painters = {
            FileStatus.IN_PROGRESS: self._draw_dashed_circle,
            FileStatus.LEARNED: self._draw_full_circle,
            FileStatus.MASTERED: self._draw_check,
        }

    def show(self, status: FileStatus, remaining: int = 0) -> None:
        self.widget.delete("all")
        self.widget.configure(width=SIZE)
        painter = self._painters.get(status)
        if painter is not None:
            painter()
        color = REMAINING_COLORS.get(status)
        if color is not None and remaining > 0:
            self._draw_remaining(remaining, color)
        self._clickable = color is not None and self._on_click is not None
        self.widget.configure(cursor="hand2" if self._clickable else "")

    def _handle_click(self, _event) -> None:
        if self._clickable:
            self._on_click()

    def _draw_remaining(self, remaining: int, color: str) -> None:
        text = str(remaining)
        width = tkfont.Font(font=REMAINING_FONT).measure(text)
        self.widget.create_text(SIZE + REMAINING_GAP - 3, SIZE / 2, text=text,
                                font=REMAINING_FONT, fill=color,
                                anchor="w")
        self.widget.configure(width=SIZE + REMAINING_GAP - 3 + width)

    def _draw_dashed_circle(self) -> None:
        self.widget.create_oval(*CIRCLE, outline=IN_PROGRESS_COLOR, fill="",
                                width=1.5, dash=(3, 2))

    def _draw_full_circle(self) -> None:
        self.widget.create_oval(*CIRCLE, outline="", fill=LEARNED_COLOR)

    def _draw_check(self) -> None:
        self.widget.create_text(SIZE / 2, SIZE / 2, text="✓",
                                font=("Arial", 13, "bold"), fill=MASTERED_COLOR)
