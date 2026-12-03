"""The small icon after the file name that shows how far the file has come."""
import tkinter as tk

from file_mastery import LEARNED_COLOR, MASTERED_COLOR, FileStatus

SIZE = 16
CIRCLE = (3, 3, 13, 13)
IN_PROGRESS_COLOR = "#888780"


class StatusIcon:
    """Draws one FileStatus; `background` makes the canvas blend into its bar."""

    def __init__(self, parent, background: str):
        self.widget = tk.Canvas(parent, width=SIZE, height=SIZE, borderwidth=0,
                                highlightthickness=0, background=background)
        self._painters = {
            FileStatus.IN_PROGRESS: self._draw_dashed_circle,
            FileStatus.LEARNED: self._draw_full_circle,
            FileStatus.MASTERED: self._draw_check,
        }

    def show(self, status: FileStatus) -> None:
        self.widget.delete("all")
        painter = self._painters.get(status)
        if painter is not None:
            painter()

    def _draw_dashed_circle(self) -> None:
        self.widget.create_oval(*CIRCLE, outline=IN_PROGRESS_COLOR, fill="",
                                width=1.5, dash=(3, 2))

    def _draw_full_circle(self) -> None:
        self.widget.create_oval(*CIRCLE, outline="", fill=LEARNED_COLOR)

    def _draw_check(self) -> None:
        self.widget.create_text(SIZE / 2, SIZE / 2, text="✓",
                                font=("Arial", 13, "bold"), fill=MASTERED_COLOR)
