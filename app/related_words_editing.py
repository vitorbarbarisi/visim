"""Batch editing of the related-words tables: edit cells, then commit together."""
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable, Dict, List

from commit_edits_dialog import confirm_edits
from editable_tree import EditableTree
from related_edits_bar import RelatedEditsBar
from word_edit_committer import CommitResult
from word_edits import CONFIDENCE, PINYIN, TRANSLATION, PendingEdits

FIELDS_BY_COLUMN = {
    "pinyin": PINYIN,
    "translation": TRANSLATION,
    "confidence": CONFIDENCE,
}
TONE_PAIR = 'tone_pair'


class RelatedWordsEditing:
    """Owns the flow; tables come and go with each word, the edits stay."""

    def __init__(self, parent: tk.Misc, edits: PendingEdits, committer,
                 on_saved: Callable[[Dict[str, Dict]], None]):
        self._parent = parent
        self._edits = edits
        self._committer = committer
        self._on_saved = on_saved
        self._saving = False
        self._trees: Dict[ttk.Treeview, EditableTree] = {}
        self.bar = RelatedEditsBar(parent, on_commit=self._commit,
                                   on_discard=self._discard)
        self.bar.show_pending(len(edits))

    def attach(self, tree: ttk.Treeview,
               on_yview: Callable[[str, str], None]) -> None:
        self._trees[tree] = EditableTree(
            tree, FIELDS_BY_COLUMN, self._edits,
            can_edit=lambda: not self._saving,
            on_changed=self.refresh,
            on_yview=on_yview,
        )

    def forget_trees(self) -> None:
        self.close_editors()
        self._trees.clear()

    def close_editors(self) -> None:
        for editable in list(self._trees.values()):
            editable.close_editor()

    def is_editable_cell(self, tree: ttk.Treeview, x: int, y: int) -> bool:
        editable = self._trees.get(tree)
        return editable is not None and editable.is_editable_cell(x, y)

    def refresh(self) -> None:
        for editable in self._trees.values():
            editable.refresh()
        if not self._saving:
            self.bar.show_pending(len(self._edits))

    def _discard(self) -> None:
        self.close_editors()
        self._edits.clear()
        self.refresh()

    def _commit(self) -> None:
        self.close_editors()
        batch = self._edits.all()
        if not batch or not confirm_edits(self._parent, batch):
            return
        self._saving = True
        self.bar.show_saving()
        self._committer.commit(batch, self._on_committed)

    def _on_committed(self, result: CommitResult) -> None:
        self._saving = False
        changes = {word: self._take_saved(word, response)
                   for word, response in result.saved.items()}
        self.refresh()
        if changes:
            self._on_saved(changes)
        if result.failed:
            self._report_failure(result.failed)

    def _take_saved(self, word: str, response: Dict) -> Dict:
        """What the commit changed on this word, moved out of the pending edits.

        The server's answer wins over what was typed, and only the edited fields
        are reported: the others may hold newer local data.
        """
        changed: Dict = {edit.field: response.get(edit.field, edit.value)
                         for edit in self._edits.of_word(word)}
        if PINYIN in changed and TONE_PAIR in response:
            changed[TONE_PAIR] = response[TONE_PAIR]
        self._edits.remove_word(word)
        for editable in self._trees.values():
            editable.apply_saved(word, changed)
        return changed

    def _report_failure(self, words: List[str]) -> None:
        messagebox.showerror(
            "Erro ao gravar",
            "Não foi possível gravar: " + ", ".join(words)
            + ".\n\nEssas alterações continuam pendentes.",
            parent=self._parent,
        )
