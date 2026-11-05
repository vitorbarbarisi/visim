"""Left side panel: word details + related-words tabs per character."""
import tkinter as tk
from tkinter import ttk
from typing import Callable, Dict, Optional

from chinese_utils import is_chinese_char
from editable_tree import WORD_ROW_TAG
from related_words_editing import RelatedWordsEditing
from word_edits import CONFIDENCE, PINYIN, TRANSLATION


class WordInfoPanel:
    def __init__(self, paned: ttk.PanedWindow, api_client, config, tasks, audio,
                 pending_edits, edit_committer,
                 on_related_double_click: Callable[[str], None],
                 on_word_correct: Callable[[int], None],
                 on_words_updated: Callable[[Dict[str, Dict]], None]):
        self.paned = paned
        self.api = api_client
        self.config = config
        self.tasks = tasks
        self.audio = audio
        self.on_related_double_click = on_related_double_click
        self.on_word_correct = on_word_correct
        self.on_words_updated = on_words_updated
        self._pending_edits = pending_edits
        self._edit_committer = edit_committer

        self.frame = ttk.Frame(paned, relief="solid", borderwidth=1)
        self.visible = False
        self.last_sash_position: Optional[int] = None
        self._search_results: list = []
        self._request_seq = 0  # bumped per load/search to discard stale async results
        self._focus_character: Optional[int] = None  # which character tab to open by default
        self._current_word_id: Optional[int] = None  # canvas word_id backing the current view, if any
        # In-memory per-canvas-word quiz state, so revisiting a word restores
        # exactly what the user left: {word_id: {'confirmed', 'typed_text', 'error'}}
        self._word_states: Dict[int, dict] = {}

        self._build()

    def _build(self) -> None:
        header = ttk.Frame(self.frame)
        header.pack(fill="x", padx=5, pady=5)

        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(header, textvariable=self.search_var,
                                      font=("Arial", 11, "bold"))
        self.search_entry.pack(side="left", fill="x", expand=True)
        self.search_entry.bind("<Return>", lambda _e: self._search())
        self.search_entry.insert(0, "Buscar palavra…")
        self.search_entry.bind("<FocusIn>", self._on_entry_focus_in)
        self.search_entry.bind("<FocusOut>", self._on_entry_focus_out)

        ttk.Button(header, text="⌕", width=3, command=self._search).pack(side="left", padx=(4, 0))
        ttk.Button(header, text="×", width=3, command=self.hide).pack(side="right")

        content = ttk.Frame(self.frame)
        content.pack(fill="both", expand=True, padx=5, pady=(0, 5))

        info = ttk.LabelFrame(content, text="Detalhes", padding=10)
        info.pack(fill="x", pady=(0, 10))

        style = ttk.Style()
        style.configure("WordError.TEntry", fieldbackground="#fde0e0")

        self.labels: Dict[str, ttk.Label] = {}
        self._word_error = False
        self._quiz_answered = False
        self._pinyin_visible = False
        self._pinyin_value = ""
        self._current_word: Optional[str] = None  # the correct answer for the Palavra quiz

        # --- Palavra: blank quiz entry that becomes a static label once the
        # user types the exact word. Entry/button and the display label share
        # the same row and are toggled via pack()/pack_forget(). ---
        word_row = ttk.Frame(info)
        word_row.pack(fill="x", pady=3)
        ttk.Label(word_row, text="Palavra:", font=("Arial", 10, "bold")).pack(side="left", anchor="n")
        self.word_edit_var = tk.StringVar()
        self.word_entry = ttk.Entry(word_row, textvariable=self.word_edit_var,
                                    font=("Arial", 10))
        self.word_entry.bind("<Return>", lambda _e: self._on_word_confirm())
        self.word_entry.bind("<KeyRelease>", self._on_word_entry_changed)
        self.word_confirm_btn = ttk.Button(word_row, text="⚡", width=3,
                                           command=self._on_word_confirm)
        # Sits between the entry and the confirm button. takefocus=False so
        # clicking it never pulls the keyboard out of the quiz entry.
        self.audio_toggle_btn = ttk.Button(word_row, width=3, takefocus=False,
                                           command=self._toggle_autoplay_audio)
        self.word_display_label = ttk.Label(word_row, text="", font=("Arial", 10))

        # --- Pinyin: hidden by default, revealed via eye-toggle button ---
        pinyin_row = ttk.Frame(info)
        pinyin_row.pack(fill="x", pady=3)
        ttk.Label(pinyin_row, text="Pinyin:", font=("Arial", 10, "bold")).pack(side="left", anchor="n")
        pinyin_value = ttk.Label(pinyin_row, text="", font=("Arial", 10))
        pinyin_value.pack(side="left", padx=(10, 4))
        self.labels["pinyin"] = pinyin_value
        self.pinyin_toggle_btn = ttk.Button(pinyin_row, text="👁", width=3,
                                            command=self._toggle_pinyin_visibility)
        self.pinyin_toggle_btn.pack(side="left")

        for key, label_text in (
            ("calls", "Calls:"),
            ("confidence", "Confidence Level:"),
            ("translations", "Traduções:"),
        ):
            row = ttk.Frame(info)
            row.pack(fill="x", pady=3)
            ttk.Label(row, text=label_text, font=("Arial", 10, "bold")).pack(side="left", anchor="n")
            if key == "translations":
                value = ttk.Label(row, text="", font=("Arial", 10),
                                  justify="left", anchor="nw", wraplength=200)
                value.pack(side="left", padx=(10, 0), fill="x", expand=True)
                value.bind("<Configure>",
                           lambda e: e.widget.config(wraplength=max(50, e.width - 4)))
            else:
                value = ttk.Label(row, text="", font=("Arial", 10))
                value.pack(side="left", padx=(10, 0))
            self.labels[key] = value

        related = ttk.LabelFrame(content, text="Palavras Relacionadas", padding=10)
        related.pack(fill="both", expand=True)
        self.related_editing = RelatedWordsEditing(
            related, self._pending_edits, self._edit_committer,
            on_saved=self._on_related_saved,
        )
        # Packed before the notebook so a short panel squeezes the table, not it.
        self.related_editing.bar.frame.pack(side="bottom", fill="x", pady=(8, 0))
        self.notebook = ttk.Notebook(related)
        self.notebook.pack(fill="both", expand=True)
        self.notebook.bind("<<NotebookTabChanged>>",
                           lambda _e: self.related_editing.close_editors())
        self.trees: Dict[str, ttk.Treeview] = {}
        self._details_list_translations = False

        self._show_placeholder()

    # ------------------------------------------------------------------ #
    #  Search entry placeholder helpers                                    #
    # ------------------------------------------------------------------ #

    def _on_entry_focus_in(self, _event) -> None:
        if self.search_var.get() == "Buscar palavra…":
            self.search_entry.delete(0, "end")

    def _on_entry_focus_out(self, _event) -> None:
        if not self.search_var.get().strip():
            self.search_entry.insert(0, "Buscar palavra…")

    # ------------------------------------------------------------------ #
    #  Palavra field: inline edit + validation                            #
    # ------------------------------------------------------------------ #

    def _on_word_confirm(self) -> None:
        if self._current_word is None or self._quiz_answered:
            return
        typed = self.word_edit_var.get().strip()
        if not typed:
            return
        if typed == self._current_word:
            self._show_word_confirmed()
        else:
            self._mark_word_error()
            self._persist_word_state(typed_text=typed, error=True, confirmed=False)

    def _on_word_entry_changed(self, _event=None) -> None:
        if self._quiz_answered:
            return
        if self._word_error:
            self._clear_word_error()
        self._persist_word_state(
            typed_text=self.word_edit_var.get(), error=False, confirmed=False,
        )

    def _mark_word_error(self) -> None:
        self._word_error = True
        self.word_confirm_btn.config(text="✕")
        self.word_entry.configure(style="WordError.TEntry")

    def _clear_word_error(self) -> None:
        self._word_error = False
        self.word_confirm_btn.config(text="⚡")
        self.word_entry.configure(style="TEntry")

    def _persist_word_state(self, **updates) -> None:
        """Remember the quiz state for the canvas word currently shown, so
        navigating away and back restores exactly what the user left."""
        if self._current_word_id is None:
            return
        state = self._word_states.setdefault(
            self._current_word_id,
            {'confirmed': False, 'typed_text': '', 'error': False, 'pinyin_visible': False},
        )
        state.update(updates)

    def _enter_word_edit_mode(self, restore_state: Optional[dict] = None) -> None:
        """Show the editable Palavra entry (the quiz state), blank by default
        or restored to whatever the user had left it at for this word."""
        self._quiz_answered = False
        self.word_display_label.pack_forget()
        # Both buttons are forgotten before being repacked: pack() appends, and
        # re-packing an already-managed widget keeps its old slot — so forgetting
        # only the megaphone would land it after the confirm button instead of
        # between the entry and it.
        self.audio_toggle_btn.pack_forget()
        self.word_confirm_btn.pack_forget()
        self.word_entry.pack(side="left", padx=(10, 4), fill="x", expand=True)
        self.audio_toggle_btn.pack(side="left", padx=(0, 4))
        self.word_confirm_btn.pack(side="left")
        self._refresh_audio_toggle_btn()

        # Lock pinyin behind the correct answer so it can't be used to cheat.
        self._pinyin_visible = False
        self._refresh_pinyin_label()
        self.pinyin_toggle_btn.config(state="disabled")

        typed = restore_state.get('typed_text', '') if restore_state else ''
        self.word_edit_var.set(typed)
        if restore_state and restore_state.get('error'):
            self._mark_word_error()
        else:
            self._clear_word_error()
        self.word_entry.focus_set()
        self.word_entry.icursor(tk.END)

    def _render_confirmed_label(self, pinyin_visible: bool) -> None:
        """Show the static Palavra label with the given pinyin visibility."""
        self._word_error = False
        self._quiz_answered = True
        # A hidden entry keeps the focus and its key events otherwise: another
        # Enter would count a second answer.
        if self.owns_quiz_focus():
            self.frame.winfo_toplevel().focus_set()
        self.word_entry.pack_forget()
        self.word_confirm_btn.pack_forget()
        self.audio_toggle_btn.pack_forget()
        self.word_display_label.config(text=self._current_word)
        self.word_display_label.pack(side="left", padx=(10, 0))
        self.audio_toggle_btn.pack(side="left", padx=(10, 0))
        self._refresh_audio_toggle_btn()

        self._pinyin_visible = pinyin_visible
        self._refresh_pinyin_label()
        self.pinyin_toggle_btn.config(state="normal")

    def _show_word_confirmed(self) -> None:
        """Called the instant the typed guess matches — the reward moment:
        reveal pinyin regardless of any earlier preference for this word."""
        self._render_confirmed_label(pinyin_visible=True)
        self._persist_word_state(
            confirmed=True, typed_text=self._current_word, error=False,
            pinyin_visible=True,
        )
        if self._current_word_id is not None:
            self.on_word_correct(self._current_word_id)
        # Only here, never in _render_confirmed_label: that one also runs when
        # revisiting an already-answered word, which is not a new correct answer.
        if self.config.autoplay_audio and self._current_word:
            self.audio.play(self._current_word)

    def reset_word_states(self) -> None:
        """Forget every per-word quiz state.

        The states are keyed by index into words_data, so loading a different
        CSV would silently hand word 0's "already answered" state to a word the
        user has never seen.
        """
        self._word_states = {}
        self._current_word_id = None

    def release_current_word(self) -> None:
        """Nothing is selected any more, so coming back to this word is a new
        attempt at it."""
        self._current_word_id = None

    def set_confidence(self, word_id: int, level: int) -> None:
        if word_id == self._current_word_id:
            self.labels["confidence"].config(text=str(level))

    def owns_quiz_focus(self) -> bool:
        """True when the keyboard focus sits in the Palavra quiz entry.

        Selecting a word focuses that entry, so Tab there must keep walking the
        canvas instead of being treated as typing — see WordCanvasApp's Tab
        handling.
        """
        try:
            return self.frame.focus_get() is self.word_entry
        except (tk.TclError, KeyError):
            return False

    def on_word_edited(self, word_id: int) -> None:
        """Forget the quiz state of a word whose text was rewritten: having
        answered the old text says nothing about the new one."""
        self._word_states.pop(word_id, None)

    def on_word_deleted(self, word_id: int) -> None:
        """Re-key the per-word quiz states after a canvas word is removed.

        words_data is index-keyed, so deleting index N shifts every later
        word down by one; without this re-keying, a deleted word's state
        (confirmed/pinyin/typed text) would silently attach to its successor.
        """
        rekeyed: Dict[int, dict] = {}
        for wid, state in self._word_states.items():
            if wid == word_id:
                continue
            rekeyed[wid - 1 if wid > word_id else wid] = state
        self._word_states = rekeyed

        if self._current_word_id is not None:
            if self._current_word_id == word_id:
                self._current_word_id = None
            elif self._current_word_id > word_id:
                self._current_word_id -= 1

    def on_word_inserted(self, word_id: int, state: Optional[dict]) -> None:
        """Undo of on_word_deleted: open the slot at word_id again and put the
        word's quiz state back in it."""
        rekeyed: Dict[int, dict] = {
            wid + 1 if wid >= word_id else wid: value
            for wid, value in self._word_states.items()
        }
        if state is not None:
            rekeyed[word_id] = state
        self._word_states = rekeyed

        if self._current_word_id is not None and self._current_word_id >= word_id:
            self._current_word_id += 1

    def quiz_state(self, word_id: int) -> Optional[dict]:
        """A copy of the word's quiz state, for restoring it after an undo."""
        state = self._word_states.get(word_id)
        return dict(state) if state is not None else None

    def restore_quiz_state(self, word_id: int, state: Optional[dict]) -> None:
        if state is None:
            self._word_states.pop(word_id, None)
        else:
            self._word_states[word_id] = state

    # ------------------------------------------------------------------ #
    #  Audio on a correct answer: megaphone toggle                        #
    # ------------------------------------------------------------------ #

    def _toggle_autoplay_audio(self) -> None:
        """Flip the preference in UserConfig rather than a local attribute, so
        it holds across words, files and sessions."""
        self.config.set_autoplay_audio(not self.config.autoplay_audio)
        self._refresh_audio_toggle_btn()

    def _refresh_audio_toggle_btn(self) -> None:
        self.audio_toggle_btn.config(
            text="🔊" if self.config.autoplay_audio else "🔇")

    # ------------------------------------------------------------------ #
    #  Pinyin field: hidden by default, eye-toggle reveals it              #
    # ------------------------------------------------------------------ #

    def _toggle_pinyin_visibility(self) -> None:
        self._pinyin_visible = not self._pinyin_visible
        self._refresh_pinyin_label()
        self._persist_word_state(pinyin_visible=self._pinyin_visible)

    def _refresh_pinyin_label(self) -> None:
        if self._pinyin_visible:
            self.labels["pinyin"].config(text=self._pinyin_value or "N/A")
            self.pinyin_toggle_btn.config(text="🙈")
        else:
            masked = "•" * 8 if self._pinyin_value else ""
            self.labels["pinyin"].config(text=masked)
            self.pinyin_toggle_btn.config(text="👁")

    # ------------------------------------------------------------------ #
    #  Public API                                                          #
    # ------------------------------------------------------------------ #

    def show(self, word_data: Dict, focus_character: Optional[int] = None,
             word_id: Optional[int] = None) -> None:
        if not self.visible:
            self.paned.insert(0, self.frame, weight=3)
            self.visible = True
            self.frame.after_idle(self._apply_left_sash)
            # add="+" so this panel's handlers don't clobber the right panel's.
            self.paned.bind("<ButtonRelease-1>", self._on_sash_released, add="+")
            self.paned.bind("<Configure>", self._on_paned_configure, add="+")

        word = word_data['word']
        self.search_var.set(word)
        self._load_word(word, focus_character=focus_character, word_id=word_id)

    def hide(self) -> None:
        if not self.visible:
            return
        self._save_sash_fraction()
        self.paned.remove(self.frame)
        self.visible = False

    # ------------------------------------------------------------------ #
    #  Internal                                                            #
    # ------------------------------------------------------------------ #

    def _search(self) -> None:
        term = self.search_var.get().strip()
        if not term or term == "Buscar palavra…":
            return
        if not self.visible:
            self.paned.insert(0, self.frame, weight=3)
            self.visible = True
            self.frame.after_idle(self._apply_left_sash)
            self.paned.bind("<ButtonRelease-1>", self._on_sash_released, add="+")
            self.paned.bind("<Configure>", self._on_paned_configure, add="+")

        if any(is_chinese_char(ch) for ch in term):
            self._load_word(term)
        else:
            self._show_search_results(term)

    def _load_word(self, word: str, focus_character: Optional[int] = None,
                   word_id: Optional[int] = None) -> None:
        self._request_seq += 1
        token = self._request_seq
        self._focus_character = focus_character

        self._current_word = word
        # Coming back from another word is a new attempt. The same word loading
        # again (a reconnect, a click to drag it) still stands answered.
        if word_id != self._current_word_id:
            state = self._word_states.get(word_id)
            if state and state.get('confirmed'):
                del self._word_states[word_id]
        self._current_word_id = word_id
        state = self._word_states.get(word_id) if word_id is not None else None
        if state and state.get('confirmed'):
            self._render_confirmed_label(pinyin_visible=state.get('pinyin_visible', True))
        else:
            self._enter_word_edit_mode(restore_state=state)

        self._pinyin_value = "…"
        self._refresh_pinyin_label()
        for key in ("calls", "confidence", "translations"):
            self.labels[key].config(text="…")
        self._reset_tabs(loading_text="Carregando…")

        self.tasks.submit(
            lambda: self.api.fetch_word_info(word),
            lambda info: self._apply_word_info(token, word, info),
        )

    def _apply_word_info(self, token: int, word: str, info) -> None:
        if token != self._request_seq:
            return  # a newer load/search superseded this one

        if info:
            # The API may return a normalized form of the word; keep the quiz
            # target in sync with whatever ended up being displayed.
            self._current_word = info.get('word', word)

            pinyin = info.get('pinyin', '') or ''
            if isinstance(pinyin, list):
                pinyin = ' '.join(pinyin)
            self._pinyin_value = pinyin
            self._refresh_pinyin_label()

            self.labels["calls"].config(text=str(info.get('calls', 'N/A')))
            self.labels["confidence"].config(text=str(info.get('confidence_level', 'N/A')))
            translations = info.get('translations') or []
            self._details_list_translations = bool(translations)
            if not translations:
                primary = info.get('translation', '')
                translations = [primary] if primary else []
            self.labels["translations"].config(
                text='; '.join(translations) if translations else 'N/A'
            )
        else:
            self._pinyin_value = ''
            self._refresh_pinyin_label()
            self.labels["calls"].config(text="N/A")
            self.labels["confidence"].config(text="N/A")
            self.labels["translations"].config(text='N/A')

        for tab_id in self.notebook.tabs():
            self.notebook.forget(tab_id)
        self._forget_trees()

        for ch in list(word):
            if is_chinese_char(ch):
                self._add_char_tab(ch, token)

        # Select the focused character tab if specified
        if self._focus_character is not None and self._focus_character < len(self.notebook.tabs()):
            self.notebook.select(self._focus_character)

    def _reset_tabs(self, loading_text: Optional[str] = None) -> None:
        for tab_id in self.notebook.tabs():
            self.notebook.forget(tab_id)
        self._forget_trees()
        if loading_text:
            placeholder = ttk.Frame(self.notebook)
            self.notebook.add(placeholder, text="…")
            ttk.Label(placeholder, text=loading_text).pack(pady=20)

    def _forget_trees(self) -> None:
        self.related_editing.forget_trees()
        self.trees.clear()

    def _on_related_saved(self, changes: Dict[str, Dict]) -> None:
        """Show committed values in Detalhes without a GET, which would bump the
        word's calls counter."""
        changed = changes.get(self._current_word)
        if changed:
            if PINYIN in changed:
                self._pinyin_value = changed[PINYIN]
                self._refresh_pinyin_label()
            if CONFIDENCE in changed:
                self.labels["confidence"].config(text=str(changed[CONFIDENCE]))
            # A translations list comes from a table this edit doesn't touch.
            if TRANSLATION in changed and not self._details_list_translations:
                self.labels["translations"].config(text=changed[TRANSLATION])
        self.on_words_updated(changes)

    def _show_search_results(self, term: str) -> None:
        self._request_seq += 1
        token = self._request_seq

        for label in self.labels.values():
            label.config(text="")
        self._pinyin_value = ''
        self._refresh_pinyin_label()
        self._current_word = None
        self._current_word_id = None
        self._enter_word_edit_mode()

        for tab_id in self.notebook.tabs():
            self.notebook.forget(tab_id)
        self._forget_trees()
        self._search_results = []

        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="Resultados")

        filter_row = ttk.Frame(tab)
        filter_row.pack(fill="x", padx=5, pady=(5, 0))

        ttk.Label(filter_row, text="Confidence:", font=("Arial", 10)).pack(side="left")
        self.confidence_filter = ttk.Combobox(
            filter_row, state="readonly", width=6, values=["Todos"],
        )
        self.confidence_filter.set("Todos")
        self.confidence_filter.pack(side="left", padx=(4, 12))
        self.confidence_filter.bind("<<ComboboxSelected>>",
                                    lambda _e: self._populate_results_tree())

        ttk.Label(filter_row, text="Tom:", font=("Arial", 10)).pack(side="left")
        self.tone_filter = ttk.Combobox(
            filter_row, state="readonly", width=6, values=["Todos"],
        )
        self.tone_filter.set("Todos")
        self.tone_filter.pack(side="left", padx=(4, 0))
        self.tone_filter.bind("<<ComboboxSelected>>",
                              lambda _e: self._populate_results_tree())

        table_frame = ttk.Frame(tab)
        table_frame.pack(fill="both", expand=True, padx=5, pady=5)

        tree = ttk.Treeview(
            table_frame,
            columns=("pinyin", "translation", "calls", "confidence", "tone"),
            show="tree headings", height=15,
        )
        tree.heading("#0", text="Palavra")
        tree.heading("pinyin", text="Pinyin")
        tree.heading("translation", text="Tradução")
        tree.heading("calls", text="Calls")
        tree.heading("confidence", text="Confidence")
        tree.heading("tone", text="Tom")
        tree.column("#0", width=80, anchor="w")
        tree.column("pinyin", width=100, anchor="w")
        tree.column("translation", width=150, anchor="w")
        tree.column("calls", width=60, anchor="center")
        tree.column("confidence", width=80, anchor="center")
        tree.column("tone", width=60, anchor="center")

        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        tree.bind("<Double-Button-1>", self._on_result_double_click)
        self.trees["__results__"] = tree
        tree.insert("", "end", text="Carregando…", values=("", "", "", "", ""))

        self.tasks.submit(
            lambda: self.api.search(term),
            lambda results: self._apply_search_results(token, results),
        )

    def _apply_search_results(self, token: int, results) -> None:
        if token != self._request_seq:
            return
        results = results or []
        results.sort(key=lambda x: x.get('calls', 0), reverse=True)
        self._search_results = results

        confidences = sorted({str(r.get('confidence_level', ''))
                              for r in results if r.get('confidence_level') not in (None, '')})
        tones = sorted({str(r.get('tone_pair', ''))
                       for r in results if r.get('tone_pair') not in (None, '')})
        try:
            self.confidence_filter.config(values=["Todos"] + confidences)
            self.tone_filter.config(values=["Todos"] + tones)
        except tk.TclError:
            return

        self._populate_results_tree()

    def _populate_results_tree(self) -> None:
        tree = self.trees.get("__results__")
        if tree is None:
            return
        tree.delete(*tree.get_children())

        conf = self.confidence_filter.get()
        tone = self.tone_filter.get()

        rows = [
            item for item in self._search_results
            if (conf == "Todos" or str(item.get('confidence_level', '')) == conf)
            and (tone == "Todos" or str(item.get('tone_pair', '')) == tone)
        ]

        if rows:
            for item in rows:
                tree.insert("", "end",
                            text=item.get('word', ''),
                            values=(
                                item.get('pinyin', ''),
                                item.get('translation', ''),
                                item.get('calls', ''),
                                item.get('confidence_level', ''),
                                item.get('tone_pair', ''),
                            ))
        else:
            tree.insert("", "end",
                        text="Nenhum resultado",
                        values=("", "", "", "", ""))

    def _on_result_double_click(self, event) -> None:
        tree = event.widget
        sel = tree.selection()
        if not sel:
            return
        word = tree.item(sel[0])['text']
        if word and word != "Nenhum resultado":
            self.search_var.set(word)
            self._load_word(word)

    def _show_placeholder(self) -> None:
        for label in self.labels.values():
            label.config(text="")
        self._pinyin_value = ''
        self._refresh_pinyin_label()
        self._current_word = None
        self._current_word_id = None
        self._enter_word_edit_mode()
        for tab_id in self.notebook.tabs():
            self.notebook.forget(tab_id)
        placeholder = ttk.Frame(self.notebook)
        self.notebook.add(placeholder, text="Selecione")
        ttk.Label(placeholder,
                  text="Clique em uma palavra para ver palavras relacionadas"
                  ).pack(pady=20)

    def _on_sash_released(self, _event) -> None:
        self._save_sash_fraction()

    def _on_paned_configure(self, _event) -> None:
        # Reapply the sash from the stored fraction against the paned's CURRENT
        # width. This keeps proportions stable across window resizes and fixes
        # the initial layout when winfo_width() was still stale at first show.
        if self.visible:
            self._apply_left_sash()

    def _save_sash_fraction(self) -> None:
        try:
            pos = self.paned.sashpos(0)
            w = self.paned.winfo_width()
            if w > 100 and pos > 0:
                self.last_sash_position = pos
                self.config.set_sash("left", pos / w)
        except (tk.TclError, AttributeError):
            pass

    def _apply_left_sash(self) -> None:
        try:
            w = self.paned.winfo_width()
            if w > 100:
                fraction = self.config.sash_left if self.config.sash_left else 0.50
                self.paned.sashpos(0, int(w * fraction))
        except (tk.TclError, AttributeError):
            pass

    def _add_char_tab(self, character: str, token: int) -> None:
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=character)

        table_frame = ttk.Frame(tab)
        table_frame.pack(fill="both", expand=True, padx=5, pady=5)

        tree = ttk.Treeview(
            table_frame,
            columns=("pinyin", "translation", "calls", "confidence"),
            show="tree headings", height=15,
        )
        tree.heading("#0", text="Palavra")
        tree.heading("pinyin", text="Pinyin")
        tree.heading("translation", text="Tradução")
        tree.heading("calls", text="Calls")
        tree.heading("confidence", text="Confidence")
        tree.column("#0", width=80, anchor="w")
        tree.column("pinyin", width=100, anchor="w")
        tree.column("translation", width=150, anchor="w")
        tree.column("calls", width=60, anchor="center")
        tree.column("confidence", width=80, anchor="center")

        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=tree.yview)
        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        tree.bind("<Double-Button-1>", self._on_related_double_click)
        self.related_editing.attach(tree, on_yview=scrollbar.set)
        self.trees[character] = tree
        tree.insert("", "end", text="Carregando…", values=("", "", "", ""))

        self.tasks.submit(
            lambda: self.api.search(character),
            lambda results: self._fill_char_tree(token, tree, results),
        )

    def _fill_char_tree(self, token: int, tree, results) -> None:
        if token != self._request_seq:
            return
        try:
            tree.delete(*tree.get_children())
        except tk.TclError:
            return  # tab was destroyed
        if results:
            results.sort(key=lambda x: x.get('calls', 0), reverse=True)
            for item in results:
                tree.insert("", "end",
                            text=item.get('word', ''),
                            tags=(WORD_ROW_TAG,),
                            values=(
                                item.get('pinyin', ''),
                                item.get('translation', ''),
                                item.get('calls', ''),
                                item.get('confidence_level', ''),
                            ))
        else:
            tree.insert("", "end",
                        text="Nenhuma palavra relacionada",
                        values=("", "", "", ""))
        self.related_editing.refresh()

    def _on_related_double_click(self, event) -> None:
        tree = event.widget
        # A click on these columns edits the cell instead.
        if self.related_editing.is_editable_cell(tree, event.x, event.y):
            return
        sel = tree.selection()
        if not sel:
            return
        word = tree.item(sel[0])['text']
        if word:
            self.on_related_double_click(word)
