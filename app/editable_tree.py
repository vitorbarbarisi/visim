"""Spreadsheet-style cell editing on top of a ttk.Treeview.

A Treeview has no per-cell font and no cell editor, so both are widgets placed
over the cell: an Entry while editing, and a bold Label for each edited value.
The cell underneath keeps the saved value, which is what makes discarding an
edit just a matter of removing its Label.
"""
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
from typing import Callable, Dict, List, Optional, Tuple

from scroll_utils import wheel_step
from word_edits import PendingEdits, normalize_edit

WORD_ROW_TAG = "word"  # rows holding a real word, not "Carregando…" and the like
_ERROR_BACKGROUND = "#fde0e0"
_ERROR_FOREGROUND = "#7a1010"
_CELL_PADDING = 4


class EditableTree:
    def __init__(self, tree: ttk.Treeview, fields_by_column: Dict[str, str],
                 edits: PendingEdits, can_edit: Callable[[], bool],
                 on_changed: Callable[[], None],
                 on_yview: Callable[[str, str], None]):
        self._tree = tree
        self._fields = fields_by_column
        self._edits = edits
        self._can_edit = can_edit
        self._on_changed = on_changed
        self._on_yview = on_yview
        self._columns: List[str] = [c for c in tree["columns"] if c in fields_by_column]

        self._labels: Dict[Tuple[str, str], tk.Label] = {}
        self._editor: Optional[tk.Entry] = None
        self._editing: Optional[Tuple[str, str]] = None
        self._layout_pending = False

        base = ttk.Style(tree).lookup("Treeview", "font") or "TkDefaultFont"
        self._font = tkfont.Font(root=tree, font=base)
        self._bold_font = tkfont.Font(root=tree, font=base)
        self._bold_font.configure(weight="bold")

        tree.configure(yscrollcommand=self._on_scrolled)
        tree.bind("<ButtonRelease-1>", self._on_click, add="+")
        tree.bind("<B1-Motion>", lambda _e: self._schedule_layout(), add="+")
        for sequence in ("<Configure>", "<Map>"):
            tree.bind(sequence, lambda _e: self._schedule_layout(), add="+")
        tree.bind("<<TreeviewSelect>>", lambda _e: self._paint_labels(), add="+")

    # --- Public ---

    def is_editable_cell(self, x: int, y: int) -> bool:
        return self._cell_at(x, y) is not None

    def refresh(self) -> None:
        """Make the bold labels match the pending edits."""
        wanted: Dict[Tuple[str, str], str] = {}
        for item in self._tree.get_children():
            if WORD_ROW_TAG not in self._tree.item(item, "tags"):
                continue
            word = self._word_of(item)
            for column in self._columns:
                edit = self._edits.get(word, self._fields[column])
                if edit:
                    wanted[(item, column)] = edit.value

        for cell in [c for c in self._labels if c not in wanted]:
            self._labels.pop(cell).destroy()
        for cell, value in wanted.items():
            self._label_for(cell).config(text=value)
        self._paint_labels()
        self._schedule_layout()

    def apply_saved(self, word: str, values: Dict[str, object]) -> None:
        """Show values that are now on the server as the cells' own content."""
        for item in self._tree.get_children():
            if (WORD_ROW_TAG not in self._tree.item(item, "tags")
                    or self._word_of(item) != word):
                continue
            for column in self._columns:
                field = self._fields[column]
                if field in values:
                    self._tree.set(item, column, values[field])

    def close_editor(self) -> None:
        """Leave the cell keeping what was typed, or dropping it if invalid."""
        if self._editor is None:
            return
        value = self._typed_value()
        if value is not None:
            self._store(value)
        self._tear_down_editor()
        if value is not None:
            self._on_changed()

    # --- Geometry ---

    def _on_scrolled(self, first: str, last: str) -> None:
        self._on_yview(first, last)
        self._schedule_layout()

    def _schedule_layout(self) -> None:
        if not self._layout_pending:
            self._layout_pending = True
            self._tree.after_idle(self._layout)

    def _layout(self) -> None:
        self._layout_pending = False
        try:
            for (item, column), label in self._labels.items():
                self._place_on_cell(label, item, column)
            if self._editor is not None and self._editing is not None:
                self._place_on_cell(self._editor, *self._editing)
        except tk.TclError:
            pass  # the tree went away while this waited for idle

    def _place_on_cell(self, widget: tk.Widget, item: str, column: str) -> None:
        box = self._tree.bbox(item, column)
        if box:
            x, y, width, height = box
            widget.place(x=x, y=y, width=width, height=height)
        else:  # scrolled out of view, or the tab is not showing
            widget.place_forget()

    # --- Bold labels ---

    def _label_for(self, cell: Tuple[str, str]) -> tk.Label:
        label = self._labels.get(cell)
        if label is None:
            item, column = cell
            anchor = str(self._tree.column(column, "anchor"))
            label = tk.Label(self._tree, font=self._bold_font, anchor=anchor,
                             padx=_CELL_PADDING, pady=0, bd=0, highlightthickness=0)
            label.bind("<ButtonRelease-1>",
                       lambda _e: self._open_from_label(item, column))
            for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                label.bind(sequence, self._on_label_wheel)
            self._labels[cell] = label
        return label

    def _paint_labels(self) -> None:
        selected = set(self._tree.selection())
        for (item, _column), label in self._labels.items():
            background, foreground = self._cell_colors(item in selected)
            label.config(background=background, foreground=foreground)

    def _cell_colors(self, selected: bool) -> Tuple[str, str]:
        style = ttk.Style(self._tree)
        state = ["selected"] if selected else []
        background = style.lookup("Treeview", "background", state)
        foreground = style.lookup("Treeview", "foreground", state)
        if selected:
            background = background or "systemSelectedTextBackgroundColor"
            foreground = foreground or "systemSelectedTextColor"
        return (background or style.lookup(".", "background") or "white",
                foreground or style.lookup(".", "foreground") or "black")

    def _open_from_label(self, item: str, column: str) -> None:
        self._tree.selection_set(item)
        self._open_editor(item, column)

    def _on_label_wheel(self, event) -> str:
        step = wheel_step(event)
        if step:
            self._tree.yview_scroll(step, "units")
        return "break"

    # --- Editor ---

    def _on_click(self, event) -> None:
        cell = self._cell_at(event.x, event.y)
        if cell is None:
            self._schedule_layout()  # may be the end of a column resize
            return
        self._open_editor(*cell)

    def _cell_at(self, x: int, y: int) -> Optional[Tuple[str, str]]:
        tree = self._tree
        if tree.identify_region(x, y) != "cell":
            return None
        item = tree.identify_row(y)
        column = tree.column(tree.identify_column(x), "id")
        if (column in self._fields and item
                and WORD_ROW_TAG in tree.item(item, "tags")):
            return item, column
        return None

    def _open_editor(self, item: str, column: str) -> None:
        self.close_editor()
        if not self._can_edit():
            return
        self._tree.see(item)
        self._tree.update_idletasks()

        editor = tk.Entry(self._tree, font=self._font, bd=1, relief="flat",
                          highlightthickness=1)
        self._normal_colors = (editor.cget("background"), editor.cget("foreground"))
        editor.insert(0, self._shown_value(item, column))
        editor.select_range(0, tk.END)
        editor.icursor(tk.END)
        editor.bind("<Return>", self._on_enter)
        editor.bind("<Escape>", self._on_escape)
        editor.bind("<KeyRelease>", self._on_typed)
        editor.bind("<FocusOut>", lambda _e: self.close_editor())
        editor.bind("<Tab>", lambda _e: self._move(forward=True))
        editor.bind("<Shift-Tab>", lambda _e: self._move(forward=False))

        self._editor = editor
        self._editing = (item, column)
        self._place_on_cell(editor, item, column)
        editor.lift()
        editor.focus_set()

    def _on_enter(self, _event) -> str:
        if self._leave_editor():
            self._tree.focus_set()
        return "break"

    def _on_escape(self, _event) -> str:
        self._tear_down_editor()
        self._tree.focus_set()
        return "break"

    def _on_typed(self, event) -> None:
        if event.keysym != "Return" and self._editor is not None:
            background, foreground = self._normal_colors
            self._editor.config(background=background, foreground=foreground)

    def _move(self, forward: bool) -> str:
        """Tab: to the next editable cell, and never to the canvas behind."""
        origin = self._editing
        if origin is not None and self._leave_editor():
            target = self._neighbour(*origin, forward)
            if target is None:
                self._tree.focus_set()
            else:
                self._open_editor(*target)
        return "break"

    def _neighbour(self, item: str, column: str,
                   forward: bool) -> Optional[Tuple[str, str]]:
        step = 1 if forward else -1
        position = self._columns.index(column) + step
        if 0 <= position < len(self._columns):
            return item, self._columns[position]
        row = self._tree.next(item) if forward else self._tree.prev(item)
        if not row or WORD_ROW_TAG not in self._tree.item(row, "tags"):
            return None
        return row, self._columns[0 if forward else -1]

    def _leave_editor(self) -> bool:
        """Keep what was typed and close; an invalid value stays open in red."""
        value = self._typed_value()
        if value is None:
            self._editor.config(background=_ERROR_BACKGROUND,
                                foreground=_ERROR_FOREGROUND)
            return False
        self._store(value)
        self._tear_down_editor()
        self._on_changed()
        return True

    def _typed_value(self) -> Optional[str]:
        item, column = self._editing
        text = self._editor.get()
        if text.strip() == self._shown_value(item, column):
            return text.strip()  # untouched is fine, even a cell that came blank
        return normalize_edit(self._fields[column], text)

    def _store(self, value: str) -> None:
        item, column = self._editing
        self._edits.set(self._word_of(item), self._fields[column],
                        str(self._tree.set(item, column)), value)

    def _tear_down_editor(self) -> None:
        # Cleared first: destroying the Entry fires its FocusOut.
        editor, self._editor, self._editing = self._editor, None, None
        if editor is not None:
            editor.destroy()

    def _shown_value(self, item: str, column: str) -> str:
        edit = self._edits.get(self._word_of(item), self._fields[column])
        return edit.value if edit else str(self._tree.set(item, column))

    def _word_of(self, item: str) -> str:
        return str(self._tree.item(item, "text"))
