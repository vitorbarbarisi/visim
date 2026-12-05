#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Word Canvas — main orchestrator wiring panels, renderer, and services."""
import copy
import os
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Dict, List, NamedTuple, Optional

import api_host
from api_client import WordApiClient
from app_identity import set_app_name
from audio_service import AudioService
from canvas_renderer import CanvasRenderer
from character_tabs_panel import CharacterTabsPanel
from connection_monitor import CONNECTED, DISCONNECTED, ConnectionMonitor
from correct_sync import CorrectSync
from csv_directory import CsvDirectoryNavigator
from csv_repository import CsvWordRepository
from deepseek_client import DeepSeekClient
from edit_history import EditHistory
from env_loader import read_secret, read_ssl_verify
from feedback_window import FeedbackWindow
from file_mastery import answers_to_next_level, file_status, next_lagging
import focus_ring
from menu_builder import MenuBuilder
from new_csv_builder import build_word_rows, resolve_new_csv_path
from new_file_dialog import NewFileDialog
from progress_loader import ProgressLoader
from scroll_utils import parse_scrollregion, view_bounds
from sentence_feedback_panel import SentenceFeedbackPanel
from server_field import ServerField
from task_runner import TaskRunner
from top_bar import TopBar
from user_config import UserConfig
from viewport_scroller import ViewportScroller
from webview_launcher import WebviewLauncher
from word_edit_committer import WordEditCommitter, build_payloads
from word_edits import PendingEdits, WordEdit
from word_enricher import WordEnricher
from word_info_panel import WordInfoPanel
from word_info_parser import (apply_committed_edit, apply_progress, apply_word_info,
                              extract_tone_pair)
from word_progress import register_correct


APP_NAME = "Visim"


class EditableField(NamedTuple):
    """A word's text field the user can correct, and the flags that go with it."""
    value: str
    visible: str
    edited: str


PINYIN_FIELD = EditableField('pinyin', 'hasPinyin', 'pinyinEdited')
TRANSLATION_FIELD = EditableField('translation', 'hasTranslation', 'translationEdited')


class WordCanvasApp:
    DEFAULT_CSV_REL = os.path.join("files", "words.csv")

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(APP_NAME)
        # Kept on self: Tk does not own the PhotoImage, so letting it be
        # garbage collected drops the icon. Path is absolute because the app is
        # not always launched from app/.
        try:
            icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                     "visim_icon.png")
            self._icon_image = tk.PhotoImage(file=icon_path)
            self.root.iconphoto(True, self._icon_image)
        except tk.TclError as e:
            print(f"Ícone não carregado: {e}")
        self.root.geometry("1200x600")

        self.config = UserConfig()
        default_csv = os.path.join(
            os.path.dirname(os.path.dirname(__file__)), self.DEFAULT_CSV_REL
        )
        self.current_csv_path = self.config.last_csv_path or default_csv
        self._update_title()

        self.words_data: List[Dict] = []
        self.selected_word_id: Optional[int] = None
        # Where Tab currently stands: a word index, focus_ring.PREV/NEXT, or
        # None. Tracked explicitly rather than read back from focus_get(),
        # because selecting a word hands the focus to the Palavra quiz entry —
        # so the focused widget does not describe the ring.
        self._focus_stop = None
        self.drag_data: Dict = {"x": 0, "y": 0, "item": None, "moved": False}
        self.history = EditHistory()

        self.api = WordApiClient()
        self.deepseek = DeepSeekClient(
            api_key=read_secret("DEEPSEEK_API_KEY"),
            # Offline-test seam: point the client at a local stub server.
            base_url=os.environ.get("DEEPSEEK_BASE_URL") or None,
            verify=read_ssl_verify(),
        )
        self.audio = AudioService()
        self.webview = WebviewLauncher()
        self.tasks = TaskRunner(self.root)
        self.files = CsvDirectoryNavigator()
        self.enricher = WordEnricher(self.api.fetch_word_info, self.tasks,
                                     schedule=self.root.after,
                                     on_fetched=self._on_word_fetched)
        self.correct_sync = CorrectSync(self.api, self.tasks,
                                        on_synced=self._on_correct_synced)
        self.progress_loader = ProgressLoader(
            self.api.fetch_word_info, self.tasks,
            on_loaded=self._on_progress_loaded)

        self._server_valid = True
        # Whatever the panels show was fetched from a server that was down or
        # is no longer the one in the field; the next "connected" reloads it.
        # Not set at startup, where the first selection already hits the
        # configured server.
        self._reload_on_connect = False
        self.connection = ConnectionMonitor(
            ping=lambda: self._server_valid and self.api.ping(),
            on_change=lambda state: self.tasks.post(self._on_connection_change, state),
        )

        self._build_ui()
        self._apply_server(self.config.api_host)
        self.connection.start()
        self._load_words(self.current_csv_path)
        self.renderer.draw_all(self.words_data)
        self.top_bar.set_file(self.current_csv_path)
        self._refresh_file_mastery()
        self._start_background_sync()
        # after_idle: selecting a word inserts the side panels into the paned
        # window, which must not race the very first layout pass.
        self.root.after_idle(self._select_first_word)

    # --- UI ---

    def _build_ui(self) -> None:
        self.root.columnconfigure(0, weight=1)
        # Row 1 (the paned window) is the only row that grows; the two bars
        # keep weight=0 and take exactly their requested height.
        self.root.rowconfigure(1, weight=1)

        self.menu = MenuBuilder(
            self.root, self.config,
            on_open_csv=self._open_csv,
            on_new_csv=self._new_csv,
        )

        self.top_bar = TopBar(self.root, on_prev=self._go_previous_file,
                              on_next=self._go_next_file,
                              build_trailing=self._build_server_field,
                              on_status_click=self._select_next_lagging)
        self.top_bar.frame.grid(row=0, column=0, sticky=(tk.W, tk.E),
                                padx=5, pady=(5, 0))

        self.main_paned = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        self.main_paned.grid(row=1, column=0,
                             sticky=(tk.W, tk.E, tk.N, tk.S),
                             padx=5, pady=5)

        self.word_panel = WordInfoPanel(
            self.main_paned, self.api, self.config, self.tasks, self.audio,
            PendingEdits(), WordEditCommitter(self.api, self.tasks),
            on_related_double_click=self.add_word_to_canvas,
            on_word_correct=self._on_word_correct,
            on_words_updated=self._on_words_updated,
        )

        canvas_frame = ttk.Frame(self.main_paned)
        canvas_frame.columnconfigure(0, weight=1)
        canvas_frame.rowconfigure(0, weight=1)

        self.canvas = tk.Canvas(canvas_frame, bg="#f0f0f0",
                                scrollregion=(0, 0, 2000, 2000))
        self.canvas.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        vsb = ttk.Scrollbar(canvas_frame, orient=tk.VERTICAL,
                            command=self.canvas.yview)
        vsb.grid(row=0, column=1, sticky=(tk.N, tk.S))
        self.canvas.configure(yscrollcommand=vsb.set)
        hsb = ttk.Scrollbar(canvas_frame, orient=tk.HORIZONTAL,
                            command=self.canvas.xview)
        hsb.grid(row=1, column=0, sticky=(tk.W, tk.E))
        self.canvas.configure(xscrollcommand=hsb.set)
        self.main_paned.add(canvas_frame, weight=2)

        self.web_panel = CharacterTabsPanel(
            self.main_paned, self.api, self.webview, self.config, self.tasks,
            on_chinese_click=self.add_word_to_canvas,
        )
        self.web_panel.set_left_visible_ref(lambda: self.word_panel.visible)

        # Full-window-width bar under all three panes. Row 1 keeps its default
        # weight=0 and the sticky omits N/S, so the bar takes exactly its
        # requested height and row 0 (the paned window) absorbs the rest.
        # The feedback itself lands in a separate window, so the bar stays a
        # single input row; an inserted sentence lands on the canvas like any
        # other word.
        self.feedback_window = FeedbackWindow(self.root)
        self.sentence_panel = SentenceFeedbackPanel(
            self.root, self.deepseek, self.tasks, self.feedback_window,
            on_insert=self.add_word_to_canvas,
        )
        self.sentence_panel.frame.grid(row=2, column=0, sticky=(tk.W, tk.E),
                                       padx=5, pady=(0, 5))

        self.renderer = CanvasRenderer(self.canvas)
        self.scroller = ViewportScroller(self.canvas, self.renderer.word_bbox)

        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.bind(seq, self._on_mousewheel)
        self.canvas.bind("<Button-1>", self._on_canvas_click)
        self.canvas.bind("<B1-Motion>", self._on_canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_canvas_release)
        # Right-click context menu. Button-2 is the right button on macOS Tk;
        # Button-3 is right on X11/Windows — bind both to be safe.
        for seq in ("<Button-2>", "<Button-3>"):
            self.canvas.bind(seq, self._on_canvas_right_click)
        # Tab is bound by name rather than through a catch-all <KeyPress>: it
        # is the only bare key the canvas still claims.
        for seq in ("<Tab>", "<ISO_Left_Tab>"):
            self.root.bind(seq, self._on_tab_key)
        self._bind_word_shortcuts()
        # Not a word shortcut: right after a delete nothing is selected, which
        # is exactly when undo is wanted. Control too, since that is the key
        # people reach for outside macOS.
        for seq in ("<Command-z>", "<Control-z>"):
            self.root.bind(seq, self._on_undo_key)
        for seq in ("<Command-c>", "<Control-c>"):
            self.root.bind(seq, self._on_copy_key)
        self.root.focus_set()
        self.root.bind("<Configure>", self._on_resize)

    def _build_server_field(self, parent) -> tk.Widget:
        self.server_field = ServerField(parent, self.config.api_host,
                                        on_apply=self._on_server_typed)
        return self.server_field.frame

    # --- word-api connection ---

    def _on_server_typed(self, text: str) -> None:
        self.config.set_api_host(text)
        self._reload_on_connect = True
        self._apply_server(text)

    def _apply_server(self, text: str) -> None:
        """Point the client at the typed server and re-test the connection.
        An unparseable address goes straight to red without a ping."""
        base = api_host.parse_host(text)
        self._server_valid = base is not None
        if base is not None:
            self.api.set_base_url(base)
            print(f"word-api: {base}")
        # With no valid address the ping fails at once, so the dot goes red
        # through the same path as an unreachable server.
        self.connection.restart()

    def _on_connection_change(self, state: str) -> None:
        self.server_field.set_state(state)
        if state == DISCONNECTED:
            self._reload_on_connect = True
        elif state == CONNECTED:
            self.enricher.retry_now()
            self.progress_loader.retry_now()
            self.correct_sync.sync_pending(self.words_data)
            if self._reload_on_connect:
                self._reload_on_connect = False
                self._reload_selected_word()

    def _reload_selected_word(self) -> None:
        """Fetch the open word again, staying on the character tab the user
        was reading."""
        if self.selected_word_id is None:
            return
        self._select_word(self.selected_word_id,
                          focus_character=self.web_panel.selected_character())

    def _update_title(self) -> None:
        try:
            base = os.path.basename(self.current_csv_path) if self.current_csv_path else ""
            self.root.title(f"{APP_NAME} — {base}" if base else APP_NAME)
        except Exception:
            self.root.title(APP_NAME)

    # --- CSV handling ---

    def _open_csv(self, path: str) -> None:
        self.current_csv_path = os.path.abspath(path)
        print(f"Abrindo CSV: {self.current_csv_path}")
        self.config.add_recent(path)
        self.config.set_last_csv_path(self.current_csv_path)
        self._update_title()
        self.menu.populate_recent()
        self.top_bar.set_file(self.current_csv_path)
        # A pending edit points at an item of the file that is going away.
        self.sentence_panel.cancel_edit()
        # Every undo writes to the open file, so none may outlive it.
        self.history.clear()
        self._load_words(self.current_csv_path)
        self.renderer.draw_all(self.words_data)
        # The quiz states are keyed by index into words_data, so they belong to
        # the file that is going away, not to whatever word now sits at index 0.
        self.word_panel.reset_word_states()
        self._refresh_file_mastery()
        self._start_background_sync()
        self._select_first_word()

    def _new_csv(self) -> None:
        result = NewFileDialog(self.root).ask()
        if result is None:
            return

        repo_root = os.path.dirname(os.path.dirname(__file__))
        target_path = resolve_new_csv_path(repo_root, result.file_name)

        if os.path.exists(target_path):
            confirm = messagebox.askyesno(
                "Sobrescrever",
                f"O arquivo '{os.path.basename(target_path)}' já existe. Sobrescrever?",
            )
            if not confirm:
                return

        rows = build_word_rows(result.words, columns=result.columns)
        try:
            CsvWordRepository(target_path).save(rows)
        except Exception as e:
            messagebox.showerror("Erro ao salvar",
                                 f"Não foi possível criar o arquivo: {e}")
            return

        self._open_csv(target_path)

    def _go_previous_file(self) -> None:
        self._open_neighbour_file(self.files.previous(self.current_csv_path))

    def _go_next_file(self) -> None:
        self._open_neighbour_file(self.files.next(self.current_csv_path))

    def _open_neighbour_file(self, path: Optional[str]) -> None:
        # None means there is nowhere to go (empty folder, or the folder holds
        # only this file): stay put rather than reloading what is already open.
        if path:
            self._open_csv(path)

    def _start_background_sync(self) -> None:
        self.enricher.start(self.words_data)
        self.progress_loader.start(self.words_data)
        self.correct_sync.sync_pending(self.words_data)

    def _load_words(self, path: str) -> None:
        self.current_csv_path = os.path.abspath(path)
        try:
            self.words_data = CsvWordRepository(self.current_csv_path).load()
            print(f"Loaded {len(self.words_data)} words from CSV: {self.current_csv_path}")
        except FileNotFoundError:
            messagebox.showerror("Error", f"CSV file not found: {self.current_csv_path}")
            self.words_data = []
        except Exception as e:
            messagebox.showerror("Error", f"Error loading CSV: {str(e)}")
            print(f"Detailed error: {e}")
            self.words_data = []

    def _save_words(self) -> None:
        try:
            print(f"Salvando CSV em: {self.current_csv_path}")
            CsvWordRepository(self.current_csv_path).save(self.words_data)
        except Exception as e:
            print(f"Error saving CSV: {str(e)}")
        # Every change to a word ends in a save, so this is the one place
        # that keeps the header's icon in step with the file.
        self._refresh_file_mastery()

    def _refresh_file_mastery(self) -> None:
        self.top_bar.set_status(file_status(self.words_data),
                                answers_to_next_level(self.words_data))

    # --- Canvas events ---

    def _on_mousewheel(self, event) -> None:
        # X11 reports wheel as Button-4/5; Windows uses ±120 multiples; macOS
        # reports small deltas (±1..3) that int(delta/120) truncated to zero,
        # which made wheel/trackpad scrolling a no-op on Mac.
        num = getattr(event, 'num', None)
        if num == 4:
            step = -1
        elif num == 5:
            step = 1
        elif abs(event.delta) >= 120:
            step = -int(event.delta / 120)
        elif event.delta:
            step = -1 if event.delta > 0 else 1
        else:
            return
        self.canvas.yview_scroll(step, "units")

    def _on_canvas_click(self, event) -> None:
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        word_id = self.renderer.find_word_at(x, y)
        if word_id is not None:
            char_index = self.renderer.find_character_at(word_id, x, y)
            self._select_word(word_id, focus_character=char_index)
            self.drag_data = {"x": x, "y": y, "item": word_id, "moved": False}
        else:
            self._clear_selection()

    def _on_canvas_drag(self, event) -> None:
        if self.drag_data["item"] is None:
            return
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        dx = x - self.drag_data["x"]
        dy = y - self.drag_data["y"]
        if dx == 0 and dy == 0:
            return
        word_id = self.drag_data["item"]
        # Once per drag, on the first real movement: the whole drag is one undo
        # and a plain click on a word is none.
        if not self.drag_data["moved"]:
            self._record_word_change(word_id, 'position')
            self.drag_data["moved"] = True
        self.renderer.move_word(word_id, dx, dy)
        self.words_data[word_id]['position']['x'] += dx
        self.words_data[word_id]['position']['y'] += dy
        self.renderer.update_scroll_region()
        self.drag_data["x"] = x
        self.drag_data["y"] = y

    def _on_canvas_release(self, event) -> None:
        if self.drag_data["item"] is not None:
            self._save_words()
        self.drag_data["item"] = None

    def _on_canvas_right_click(self, event) -> None:
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        word_id = self.renderer.find_word_at(x, y)
        if word_id is None:
            return
        # Select the word first so the toggles act on it (and the panels
        # reflect it), mirroring a left-click.
        char_index = self.renderer.find_character_at(word_id, x, y)
        self._select_word(word_id, focus_character=char_index)

        word_data = self.words_data[word_id]
        # The check state is embedded directly in each item's label rather than
        # using add_checkbutton/variable: macOS renders native menus and its
        # checkbutton indicators are unreliable (they can render the wrong
        # entry's state). A leading "✓ " vs padding is deterministic everywhere.
        def _label(text: str, on: bool) -> str:
            return f"✓ {text}" if on else f"    {text}"

        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(
            label=_label("Pinyin", bool(word_data.get('hasPinyin'))),
            command=lambda: self._toggle_pinyin(word_id),
        )
        menu.add_command(
            label=_label("Tradução", bool(word_data.get('hasTranslation'))),
            command=lambda: self._toggle_translation(word_id),
        )
        menu.add_separator()
        menu.add_command(label=_label("Editar", False),
                         command=lambda: self._edit_word(word_id))
        menu.add_command(label=_label("Editar Pinyin", False),
                         command=lambda: self._edit_word_field(word_id, PINYIN_FIELD))
        menu.add_command(label=_label("Editar Tradução", False),
                         command=lambda: self._edit_word_field(word_id, TRANSLATION_FIELD))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _typing_in_text_widget(self) -> bool:
        """True when keyboard focus is inside an editable Entry/Text widget
        (Palavra quiz, search box, sentence bar, …). The root-level Tab binding
        still fires while the user types there, so it has to stand down and let
        the field do its own focus traversal.

        Only Tab consults this now: every word shortcut moved to Cmd+key, which
        reaches the word without the focused field ever seeing the keystroke.

        A read-only (disabled) Text does NOT count: Tk's Text class binding
        takes focus on click even when disabled, so treating those as "typing"
        would silently kill Tab navigation the moment the user clicks a
        feedback/details pane to read or select it.
        """
        try:
            focus = self.root.focus_get()
        except (tk.TclError, KeyError):
            return False
        if isinstance(focus, tk.Text):
            try:
                return str(focus.cget("state")) != "disabled"
            except tk.TclError:
                return True  # conservative if the widget is going away
        return isinstance(focus, tk.Entry)

    def _on_tab_key(self, event) -> Optional[str]:
        if self._typing_in_text_widget() and not self.word_panel.owns_quiz_focus():
            # Returning None (not "break") lets the widget's own class binding
            # do focus traversal, so Tab leaves the search box or the sentence
            # bar instead of cycling the canvas selection behind it.
            #
            # The Palavra quiz entry is the exception: selecting a word focuses
            # it, so honouring the guard there made every second Tab a Tk focus
            # traversal and the ring advanced once per two presses. In that
            # field Tab means "next word", not "next widget".
            return None
        is_shift = (event.keysym == 'ISO_Left_Tab') or bool(event.state & 0x1)
        self._advance_focus(forward=not is_shift)
        # Deliberately outside _advance_focus, whose whole body sits in a bare
        # `except Exception: pass` that would swallow a scroll bug in silence.
        # Living here also keeps the scroll exclusive to keyboard navigation —
        # a clicked word is already under the cursor.
        if self.selected_word_id is not None:
            self.scroller.ensure_visible_soon(self.selected_word_id)
        return "break"

    SIZE_STEP = 2

    def _bind_word_shortcuts(self) -> None:
        """Cmd+key shortcuts acting on the selected word, from anywhere.

        These have to be dedicated bindings rather than branches inside the
        key handler. Selecting a word focuses the Palavra quiz entry, and the
        typing guard switches every bare-key shortcut off while a text field
        has the focus — which left p/t/+/-/Delete unreachable for as long as
        anything was selected, i.e. exactly when they are wanted.

        Cmd+key is what makes it work: measured on macOS Tk, Cmd+p leaves a
        focused Entry's text untouched and still reaches this root binding,
        while a bare p inserts itself into the field. Both keysyms are bound
        wherever the shift state splits them ('=' vs '+') or the hardware does
        ('BackSpace' on a laptop, 'Delete' with fn).
        """
        grow = lambda word_id: self._change_size(word_id, self.SIZE_STEP)
        shrink = lambda word_id: self._change_size(word_id, -self.SIZE_STEP)
        for sequences, action in (
            (("<Command-p>",), self._toggle_pinyin),
            (("<Command-t>",), self._toggle_translation),
            (("<Command-s>",), self._play_audio),
            (("<Command-e>",), self._edit_word),
            (("<Command-equal>", "<Command-plus>"), grow),
            (("<Command-minus>",), shrink),
            (("<Command-BackSpace>", "<Command-Delete>"), self._delete_word),
        ):
            handler = self._word_shortcut(action)
            for sequence in sequences:
                self.root.bind(sequence, handler)

    def _word_shortcut(self, action):
        """Wrap a word action as a key handler that no-ops without a selection.

        Returning None rather than "break" when nothing is selected leaves the
        key to whatever would normally handle it — Cmd+Delete still clears a
        line in a text field the user happens to be in.
        """
        def handler(_event) -> Optional[str]:
            word_id = self.selected_word_id
            if word_id is None or not (0 <= int(word_id) < len(self.words_data)):
                return None
            action(word_id)
            return "break"
        return handler

    def _on_undo_key(self, _event) -> Optional[str]:
        if self._has_draft_in_field():
            return None
        # Mouse still down: the drag would carry on with an index the undo may
        # just have invalidated.
        self.drag_data["item"] = None
        # Same rule as a delete: never leave an edit open on what may have changed.
        self.sentence_panel.cancel_edit()
        self.history.undo()
        if self.selected_word_id is not None:
            self.scroller.ensure_visible_soon(self.selected_word_id)
        return "break"

    def _has_draft_in_field(self) -> bool:
        """True when the focused field holds text the user is still working on,
        so Cmd+Z must not change the canvas behind it.

        An empty field does not count: Enter leaves the focus in the emptied
        sentence bar, and undoing that insertion is the obvious next key. The
        Palavra quiz entry never counts: selecting a word focuses it, so it has
        the focus nearly all the time.
        """
        if (not self._typing_in_text_widget()
                or self.word_panel.owns_quiz_focus()):
            return False
        focus = self.root.focus_get()
        return not isinstance(focus, tk.Entry) or bool(focus.get())

    def _on_copy_key(self, event) -> Optional[str]:
        # This root binding runs after the field's own class binding, so copying
        # the word here would overwrite the text the field just copied.
        if self._focus_has_marked_text():
            return None
        return self._word_shortcut(self._copy_word)(event)

    def _focus_has_marked_text(self) -> bool:
        """True when the focused field has marked text for Cmd+C to copy.

        Disabled Text panes count too: their text can still be marked and copied.
        """
        try:
            focus = self.root.focus_get()
        except (tk.TclError, KeyError):
            return False
        if isinstance(focus, tk.Text):
            return bool(focus.tag_ranges("sel"))
        return isinstance(focus, tk.Entry) and focus.selection_present()

    def _copy_word(self, word_id: int) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(self.words_data[word_id]['word'])

    def _play_audio(self, word_id: int) -> None:
        self.audio.play(self.words_data[word_id]['word'])

    def _on_resize(self, event) -> None:
        if event.widget == self.root:
            self.root.after_idle(self.renderer.update_scroll_region)

    # --- Selection ---

    def _select_word(self, word_id: int, focus_character: Optional[int] = None) -> None:
        if word_id not in self.renderer.word_objects:
            return
        if not (0 <= int(word_id) < len(self.words_data)):
            return
        self.renderer.select(word_id)
        self.selected_word_id = word_id
        self._focus_stop = word_id
        try:
            word_data = self.words_data[word_id]
            self.word_panel.show(word_data, focus_character=focus_character, word_id=word_id)
            self.web_panel.show(word_data, focus_character=focus_character)
        except Exception:
            pass

    def _clear_selection(self) -> None:
        self.renderer.clear_selection()
        self.selected_word_id = None
        self.word_panel.release_current_word()
        self._focus_stop = None

    def _select_first_word(self) -> None:
        """Land on the first word of the freshly drawn file, so a new file is
        immediately readable and tabbable without a click."""
        self._focus_stop = None
        if not self.words_data or not self.renderer.word_objects:
            self._clear_selection()
            return
        self._focus_word(0)
        if self.selected_word_id is not None:
            self.scroller.ensure_visible_soon(self.selected_word_id)

    def _select_next_lagging(self) -> None:
        """Header icon click: on to the next word of the file's lowest level."""
        word_id = next_lagging(self.words_data, self.selected_word_id)
        if word_id is None:
            return
        self._focus_word(word_id)
        if self.selected_word_id is not None:
            self.scroller.ensure_visible_soon(self.selected_word_id)

    def _advance_focus(self, forward: bool = True) -> None:
        """Move one stop along [Anterior] + words + [Próximo], wrapping."""
        try:
            available = sorted(
                int(k) for k in self.renderer.word_objects.keys()
                if 0 <= int(k) < len(self.words_data)
            ) if self.words_data else []
            stop = focus_ring.advance(available, self._focus_stop, forward)
            if stop == focus_ring.PREV:
                self._focus_file_button(self.top_bar.focus_prev, focus_ring.PREV)
            elif stop == focus_ring.NEXT:
                self._focus_file_button(self.top_bar.focus_next, focus_ring.NEXT)
            elif stop is not None:
                self._focus_word(stop)
        except Exception:
            pass

    def _focus_word(self, word_id: int) -> None:
        # Take the focus back first: coming from a file button, a word whose
        # quiz is already answered focuses nothing of its own, and Enter would
        # still fire the button the user has visibly left.
        self.root.focus_set()
        self._select_word(word_id)

    def _focus_file_button(self, focus_button, stop: str) -> None:
        # Drop the canvas selection: the ring has left the canvas, and leaving a
        # word selected would keep p/t/+/-/Delete pointed at it.
        self._clear_selection()
        focus_button()
        self._focus_stop = stop

    # --- Word manipulation ---

    def add_word_to_canvas(self, word: str, size: int = 36) -> None:
        x, y = self._compute_insertion_position(size)
        new_word = {
            'word': word, 'size': size,
            'position': {'x': x, 'y': y},
            'hasPinyin': False, 'hasTranslation': False,
            'pinyin': '', 'translation': '', 'tonePair': '',
            'correctCount': 0, 'pendingCorrect': 0, 'seedCorrect': False,
            'pinyinEdited': False, 'translationEdited': False,
        }
        new_id = len(self.words_data)
        previous = self.selected_word_id
        self.history.record(lambda: self._undo_add(new_id, previous))
        self.words_data.append(new_word)
        self.renderer.draw_one(new_id, new_word)
        self._save_words()
        try:
            self._select_word(new_id)
        except Exception:
            pass

    def _compute_insertion_position(self, size: int) -> tuple:
        try:
            if (self.selected_word_id is not None
                    and self.selected_word_id in self.renderer.word_objects
                    and 0 <= int(self.selected_word_id) < len(self.words_data)):
                base = self.words_data[self.selected_word_id]
                base_x = base['position']['x']
                base_y = base['position']['y']
                x = int(base_x + max(40, base['size'] + 20))
                y = int(base_y)
                return x, y

            region = parse_scrollregion(self.canvas.cget("scrollregion"))
            vl, vt, vr, vb = view_bounds(region, self.canvas.xview(),
                                         self.canvas.yview())
            return int((vl + vr) / 2), int((vt + vb) / 2)
        except Exception:
            return 100, 100

    def _change_size(self, word_id: int, delta: int) -> None:
        word_data = self.words_data[word_id]
        new_size = max(8, min(120, word_data['size'] + delta))
        if new_size == word_data['size']:
            return
        self._record_word_change(word_id, 'size')
        word_data['size'] = new_size
        self.renderer.redraw_word(word_id, word_data)
        self._save_words()

    def _toggle_pinyin(self, word_id: int) -> None:
        word_data = self.words_data[word_id]
        self._record_word_change(word_id, 'hasPinyin')
        word_data['hasPinyin'] = not word_data['hasPinyin']
        if word_data['hasPinyin']:
            self._fetch_word_data(word_id)
        else:
            self.renderer.redraw_word(word_id, word_data)
            self._save_words()

    def _toggle_translation(self, word_id: int) -> None:
        word_data = self.words_data[word_id]
        self._record_word_change(word_id, 'hasTranslation')
        word_data['hasTranslation'] = not word_data['hasTranslation']
        if word_data['hasTranslation']:
            self._fetch_word_data(word_id)
        else:
            self.renderer.redraw_word(word_id, word_data)
            self._save_words()

    def _delete_word(self, word_id: int) -> None:
        if word_id not in self.renderer.word_objects:
            return
        if not (0 <= int(word_id) < len(self.words_data)):
            return
        word_data = self.words_data[word_id]
        quiz_state = self.word_panel.quiz_state(word_id)
        self.history.record(
            lambda: self._undo_delete(word_id, word_data, quiz_state))
        self._remove_word(word_id)

    def _remove_word(self, word_id: int) -> None:
        del self.words_data[word_id]
        self.selected_word_id = None
        self._focus_stop = None
        # Simplest safe rule: any delete drops a pending edit, rather than
        # risk saving into an item that is no longer there.
        self.sentence_panel.cancel_edit()
        # words after the deleted index shift down by one; the panel's
        # per-word quiz state is keyed by index and must shift with them.
        self.word_panel.on_word_deleted(word_id)
        self.renderer.draw_all(self.words_data)
        self._save_words()

    def _edit_word(self, word_id: int) -> None:
        """Load the item's text into the bottom bar; Enter there saves it back.

        The callback holds the item's dict, not its index: indexes shift when
        something is deleted while the edit is open.
        """
        word_data = self.words_data[word_id]
        self.sentence_panel.start_edit(
            word_data['word'],
            lambda text: self._replace_word_text(word_data, text),
        )

    def _replace_word_text(self, word_data: Dict, text: str) -> None:
        word_id = self._index_of(word_data)
        if word_id is None or word_data['word'] == text:
            return
        quiz_state = self.word_panel.quiz_state(word_id)
        self._record_word_change(
            word_id, 'word', 'pinyin', 'translation', 'tonePair',
            'hasPinyin', 'hasTranslation', 'correctCount', 'pendingCorrect', 'seedCorrect',
            'pinyinEdited', 'translationEdited',
            before_select=lambda: self.word_panel.restore_quiz_state(word_id, quiz_state),
        )
        word_data['word'] = text
        # Pinyin, translation and tones described the old text.
        word_data['pinyin'] = ''
        word_data['translation'] = ''
        word_data['tonePair'] = ''
        # So was the progress: this is a new word to learn, shown in full.
        word_data['hasPinyin'] = True
        word_data['hasTranslation'] = True
        # Answers not yet sent belonged to the old text, so they go too; the
        # new word's own count comes with the fetch below.
        word_data['correctCount'] = 0
        word_data['pendingCorrect'] = 0
        word_data['seedCorrect'] = False
        # Hand edits described the old text too: the server speaks for the new one.
        word_data['pinyinEdited'] = False
        word_data['translationEdited'] = False
        self.renderer.redraw_word(word_id, word_data)
        self._save_words()
        self.word_panel.on_word_edited(word_id)
        self._select_word(word_id)
        self._fetch_word_data(word_id)

    def _edit_word_field(self, word_id: int, field: EditableField) -> None:
        """Load one of the item's fields into the bottom bar; Enter saves it back.

        Like _edit_word, the callback holds the dict rather than the index.
        """
        word_data = self.words_data[word_id]
        self.sentence_panel.start_edit(
            word_data[field.value],
            lambda text: self._replace_word_field(word_data, field, text),
        )

    def _replace_word_field(self, word_data: Dict, field: EditableField,
                            text: str) -> None:
        """Save a hand edit here and on the word-api. The word itself is the
        same, so its progress and quiz state stand."""
        word_id = self._index_of(word_data)
        if word_id is None or word_data[field.value] == text:
            return
        word = word_data['word']
        previous = word_data[field.value]

        def push_previous() -> None:
            if previous:
                self._push_word_field(word_data, word, field, previous)

        self._record_word_change(word_id, field.value, field.visible, field.edited,
                                 'tonePair', before_select=push_previous)
        word_data[field.value] = text
        word_data[field.edited] = True
        word_data[field.visible] = True  # a hidden edit would look like nothing happened
        self.renderer.redraw_word(word_id, word_data)
        self._save_words()
        self._push_word_field(word_data, word, field, text)

    def _push_word_field(self, word_data: Dict, word: str,
                         field: EditableField, value: str) -> None:
        """Send a field to the word-api, then refresh the panel if it shows this
        word. Only then: a GET racing the PATCH could bring back the old value."""
        body = build_payloads([WordEdit(word, field.value, '', value)])[word]

        def done(updated: Optional[Dict]) -> None:
            word_id = self._index_of(word_data)
            if updated is None or word_id is None:
                return
            if word_data['word'] == word and word_data[field.value] == value:
                self._apply_new_tones(word_id, word_data, body, updated)
            if word_id == self.selected_word_id:
                self._reload_selected_word()

        self.tasks.submit(lambda: self.api.update_word(word, body), done)

    def _apply_new_tones(self, word_id: int, word_data: Dict, sent: Dict,
                         updated: Dict) -> None:
        """Recolor the word with the tones the server derived from a new pinyin."""
        tone_pair = extract_tone_pair(updated)
        if 'tone_pair' not in sent or not tone_pair or tone_pair == word_data['tonePair']:
            return
        word_data['tonePair'] = tone_pair
        self.renderer.redraw_word(word_id, word_data)
        self._save_words()

    # --- Undo ---

    def _record_word_change(self, word_id: int, *fields: str,
                            before_select=None) -> None:
        """Remember the given fields of a word about to change.

        Only those fields go back, on the same dict: a pinyin fetch landing in
        the word between the change and its undo must survive, and in-flight
        callbacks holding the dict must keep pointing at the live word.
        """
        word_data = self.words_data[word_id]
        before = copy.deepcopy({field: word_data[field] for field in fields})

        def undo() -> None:
            word_data.update(before)
            self.renderer.redraw_word(word_id, word_data)
            self._save_words()
            if before_select is not None:
                before_select()
            self._focus_word(word_id)

        self.history.record(undo)

    def _undo_delete(self, word_id: int, word_data: Dict,
                     quiz_state: Optional[dict]) -> None:
        self.words_data.insert(word_id, word_data)
        self.word_panel.on_word_inserted(word_id, quiz_state)
        self.renderer.draw_all(self.words_data)
        self._save_words()
        self._focus_word(word_id)

    def _undo_add(self, word_id: int, previous_selection: Optional[int]) -> None:
        self._remove_word(word_id)
        if previous_selection is not None:
            self._focus_word(previous_selection)

    def _fetch_word_data(self, word_id: int) -> None:
        word_data = self.words_data[word_id]
        word = word_data['word']

        def done(info):
            if word_data['word'] == word:  # not rewritten while the fetch was in flight
                self._on_word_fetched(word_data, info)

        self.tasks.submit(lambda: self.api.fetch_word_info(word), done)

    def _on_word_fetched(self, word_data: Dict, info: Optional[Dict]) -> None:
        word_id = self._index_of(word_data)
        if word_id is None:
            return  # deleted, or its file was closed, while the fetch was in flight
        apply_word_info(word_data, info)
        self.renderer.redraw_word(word_id, word_data)
        self._save_words()

    def _on_words_updated(self, changes: Dict[str, Dict]) -> None:
        """Edits committed from the related-words table reach the same words here."""
        touched = False
        for word_id, word_data in enumerate(self.words_data):
            changed = changes.get(word_data['word'])
            if changed:
                apply_committed_edit(word_data, changed)
                self.renderer.redraw_word(word_id, word_data)
                touched = True
        if touched:
            self._save_words()

    def _index_of(self, word_data: Dict) -> Optional[int]:
        return next((i for i, w in enumerate(self.words_data)
                     if w is word_data), None)

    # --- Training progress ---

    def _on_word_correct(self, word_id: int) -> None:
        word_data = self.words_data[word_id]
        register_correct(word_data)
        self.renderer.redraw_word(word_id, word_data)
        self._save_words()
        self.correct_sync.sync_pending(self.words_data)

    def _on_correct_synced(self, word_data: Dict) -> None:
        word_id = self._index_of(word_data)
        if word_id is None:
            return  # its file was closed; the next open sends what is left
        self.renderer.redraw_word(word_id, word_data)
        self._save_words()
        self.word_panel.set_confidence(word_id, word_data.get('confidenceLevel', 0))

    def _on_progress_loaded(self, word_data: Dict, info: Dict) -> None:
        word_id = self._index_of(word_data)
        if word_id is None:
            return  # deleted, or its file was closed, while the fetch was in flight
        if apply_progress(word_data, info):
            self.renderer.redraw_word(word_id, word_data)
            self._save_words()


def main():
    # Before Tk(): the Dock reads the app name when the process registers.
    set_app_name(APP_NAME)
    root = tk.Tk()
    WordCanvasApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
