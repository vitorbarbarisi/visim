"""Modal listing a batch of edits for the user to confirm before it is sent."""
import tkinter as tk
from tkinter import ttk
from typing import List

from word_edits import FIELD_LABELS, WordEdit

_MAX_VISIBLE_ROWS = 12


def confirm_edits(parent: tk.Misc, edits: List[WordEdit]) -> bool:
    """Block until the user answers; True when they confirmed."""
    return _CommitEditsDialog(parent, edits).show()


class _CommitEditsDialog:
    def __init__(self, parent: tk.Misc, edits: List[WordEdit]):
        self._parent = parent
        self._confirmed = False
        count = len(edits)
        title = ("Confirmar 1 alteração" if count == 1
                 else f"Confirmar {count} alterações")

        self._top = tk.Toplevel(parent)
        self._top.title(title)
        self._top.transient(parent.winfo_toplevel())
        self._top.resizable(False, False)
        self._top.protocol("WM_DELETE_WINDOW", self._top.destroy)
        self._top.bind("<Escape>", lambda _e: self._top.destroy())
        self._top.bind("<Return>", lambda _e: self._confirm())

        body = ttk.Frame(self._top, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=title, font=("Arial", 12, "bold")).pack(anchor="w")
        ttk.Label(body, text="Serão gravadas no word-api.",
                  font=("Arial", 10)).pack(anchor="w", pady=(2, 8))
        self._build_table(body, edits)

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(10, 0))
        ttk.Button(buttons, text="Confirmar", default="active",
                   command=self._confirm).pack(side="right")
        ttk.Button(buttons, text="Cancelar",
                   command=self._top.destroy).pack(side="right", padx=(0, 6))

    def _build_table(self, parent: tk.Misc, edits: List[WordEdit]) -> None:
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True)
        columns = (("field", "Campo", 90), ("before", "Antes", 170),
                   ("after", "Depois", 170))
        tree = ttk.Treeview(frame, columns=[c[0] for c in columns],
                            show="tree headings", selectmode="none",
                            height=min(len(edits), _MAX_VISIBLE_ROWS))
        tree.heading("#0", text="Palavra")
        tree.column("#0", width=90, anchor="w")
        for name, text, width in columns:
            tree.heading(name, text=text)
            tree.column(name, width=width, anchor="w")
        for edit in edits:
            tree.insert("", "end", text=edit.word, values=(
                FIELD_LABELS[edit.field], edit.original, edit.value))
        tree.pack(side="left", fill="both", expand=True)
        if len(edits) > _MAX_VISIBLE_ROWS:
            scrollbar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
            tree.configure(yscrollcommand=scrollbar.set)
            scrollbar.pack(side="right", fill="y")

    def show(self) -> bool:
        self._center_on_parent()
        try:
            self._top.wait_visibility()
            self._top.grab_set()
        except tk.TclError:
            pass  # still answerable, only not modal
        self._top.focus_set()
        self._top.wait_window()
        return self._confirmed

    def _confirm(self) -> None:
        self._confirmed = True
        self._top.destroy()

    def _center_on_parent(self) -> None:
        self._top.update_idletasks()
        owner = self._parent.winfo_toplevel()
        x = owner.winfo_rootx() + (owner.winfo_width() - self._top.winfo_reqwidth()) // 2
        y = owner.winfo_rooty() + (owner.winfo_height() - self._top.winfo_reqheight()) // 2
        self._top.geometry(f"+{max(x, 0)}+{max(y, 0)}")
