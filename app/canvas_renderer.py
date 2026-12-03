"""Tkinter Canvas renderer for words, pinyin, translation and tone coloring."""
import tkinter as tk
from tkinter import font as tkfont
from typing import Dict, List, Optional, Tuple

from chinese_utils import TONE_COLORS
from file_mastery import LEARNED_COLOR, MASTERED_COLOR, is_mastered
from word_progress import DOTS_PER_ROUND, dots

ROUND_COLORS = {1: "#1D9E75", 2: LEARNED_COLOR}
BADGE_COLOR = MASTERED_COLOR
EMPTY_DOT_COLOR = "#c8c8c8"


class CanvasRenderer:
    def __init__(self, canvas: tk.Canvas):
        self.canvas = canvas
        self.word_objects: Dict[int, Dict] = {}
        self.selected_word_id: Optional[int] = None

    # --- Public API ---

    def draw_all(self, words_data: List[Dict]) -> None:
        self.canvas.delete("all")
        self.word_objects = {}
        self.selected_word_id = None
        for i, word_data in enumerate(words_data):
            self._draw_word(i, word_data)
        self.update_scroll_region()

    def draw_one(self, word_id: int, word_data: Dict) -> None:
        self._draw_word(word_id, word_data)
        self.update_scroll_region()

    def redraw_word(self, word_id: int, word_data: Dict) -> None:
        word_obj = self.word_objects.get(word_id)
        if word_obj is None:
            self._draw_word(word_id, word_data)
            self.update_scroll_region()
            return

        was_selected = (self.selected_word_id == word_id)
        self._delete_word_visuals(word_obj)
        text_ids, outline_ids, character_positions = self._draw_word_with_tones(
            word_id,
            word_data['position']['x'],
            word_data['position']['y'],
            word_data['word'],
            word_data['size'],
            word_data.get('tonePair', ''),
        )
        word_obj.update({
            'text_id': text_ids[0] if text_ids else None,
            'text_ids': text_ids,
            'outline_ids': outline_ids,
            'character_positions': character_positions,
            'pinyin_text_id': None,
            'pinyin_text_ids': [],
            'pinyin_outline_ids': [],
            'translation_text_id': None,
            'translation_outline_ids': [],
            'progress_ids': [],
            'badge_ids': [],
            'selection_rect_id': None,
            'data': word_data,
        })

        x = word_data['position']['x']
        y = word_data['position']['y']
        size = word_data['size']
        if word_data.get('hasPinyin') and word_data.get('pinyin'):
            self._draw_pinyin(word_id, x, y - size - 5, word_data['pinyin'], int(size * 0.5))
        if word_data.get('hasTranslation') and word_data.get('translation'):
            self._draw_translation(word_id, x, y + size + 10,
                                   word_data['translation'], int(size * 0.5))

        self._draw_badge(word_id, word_obj)
        if was_selected:
            self.select(word_id)
        self.update_scroll_region()

    def delete_word(self, word_id: int) -> None:
        word_obj = self.word_objects.pop(word_id, None)
        if word_obj:
            self._delete_word_visuals(word_obj)
        if self.selected_word_id == word_id:
            self.selected_word_id = None

    def move_word(self, word_id: int, dx: float, dy: float) -> None:
        for tag in (
            f"word_{word_id}",
            f"word_{word_id}_outline",
            f"word_{word_id}_selection",
            f"word_{word_id}_pinyin",
            f"word_{word_id}_pinyin_outline",
            f"word_{word_id}_translation",
            f"word_{word_id}_translation_outline",
            f"word_{word_id}_progress",
            f"word_{word_id}_badge",
        ):
            self.canvas.move(tag, dx, dy)
        # Keep per-character hit-test coordinates in sync with the visuals;
        # otherwise find_character_at() works against stale positions after
        # a drag and focuses the wrong character tab.
        word_obj = self.word_objects.get(word_id)
        if word_obj:
            for cp in word_obj.get('character_positions', []) or []:
                cp['x'] += dx
                cp['y'] += dy

    def select(self, word_id: int) -> None:
        self.clear_selection()
        word_obj = self.word_objects.get(word_id)
        if not word_obj:
            return
        # Before the bbox, so the selection ring wraps the dots too.
        self._draw_progress(word_id, word_obj)
        bbox = self.word_bbox(word_id)
        if not bbox:
            return
        min_x, min_y, max_x, max_y = bbox
        rect_id = self.canvas.create_rectangle(
            min_x - 5, min_y - 5, max_x + 5, max_y + 5,
            outline="blue", width=2, fill="",
            dash=(5, 5),
            tags=f"word_{word_id}_selection",
        )
        for key in ('text_id', 'pinyin_text_id', 'translation_text_id'):
            tid = word_obj.get(key)
            if tid:
                try:
                    self.canvas.tag_lower(rect_id, tid)
                except tk.TclError:
                    pass
        word_obj['selection_rect_id'] = rect_id
        self.selected_word_id = word_id

    def clear_selection(self) -> None:
        if self.selected_word_id is None:
            return
        word_obj = self.word_objects.get(self.selected_word_id)
        if word_obj and word_obj.get('selection_rect_id'):
            try:
                self.canvas.delete(word_obj['selection_rect_id'])
            except Exception:
                pass
            word_obj['selection_rect_id'] = None
        if word_obj:
            self._delete_progress(word_obj)
        self.selected_word_id = None

    def find_character_at(self, word_id: int, canvas_x: float,
                          canvas_y: float) -> Optional[int]:
        """Find which character index was clicked within a word.
        Returns the character index (0-based) or None if not found."""
        word_obj = self.word_objects.get(word_id)
        if not word_obj:
            return None
        char_positions = word_obj.get('character_positions', [])
        if not char_positions:
            return 0

        # Vertical tolerance scales with the rendered font size so large
        # words remain hittable across their full glyph height.
        size = int(word_obj.get('data', {}).get('size') or 36)
        y_tolerance = max(20, size)

        for char_info in char_positions:
            if (abs(canvas_x - char_info['x']) <= char_info['width'] / 2 + 10
                    and abs(canvas_y - char_info['y']) <= y_tolerance):
                return char_info['index']
        # If no exact match, return the closest by horizontal distance
        closest = min(char_positions, key=lambda c: abs(canvas_x - c['x']))
        return closest['index']

    def find_word_at(self, canvas_x: float, canvas_y: float) -> Optional[int]:
        items = self.canvas.find_overlapping(
            canvas_x - 1, canvas_y - 1, canvas_x + 1, canvas_y + 1
        )
        # find_overlapping returns items bottom-to-top; walk top-to-bottom so
        # the topmost word wins when words overlap. Every visual carries a
        # "word_{id}[_suffix]" tag, so the id can be parsed straight from it.
        for item in reversed(items):
            for tag in self.canvas.gettags(item):
                if not tag.startswith("word_"):
                    continue
                parts = tag.split("_")
                if len(parts) >= 2 and parts[1].isdigit():
                    word_id = int(parts[1])
                    if word_id in self.word_objects:
                        return word_id
        return None

    def word_bbox(self, word_id: int) -> Optional[Tuple[int, int, int, int]]:
        """Canvas-coordinate bbox of everything drawn for a word: glyphs, every
        pinyin syllable, translation, and the dots while it is selected.

        Excludes the shadow copies and the selection ring, so a caller that
        cares about the ring has to pad for it. Reading `canvas.bbox()` off the
        word's tags instead would silently pull both of those back in.
        """
        word_obj = self.word_objects.get(word_id)
        if not word_obj:
            return None
        return self._compute_full_bbox(word_obj)

    def update_scroll_region(self) -> None:
        bbox = self.canvas.bbox("all")
        if bbox:
            padding = 50
            self.canvas.configure(scrollregion=(
                bbox[0] - padding, bbox[1] - padding,
                bbox[2] + padding, bbox[3] + padding,
            ))
        else:
            self.canvas.configure(scrollregion=(0, 0, 2000, 2000))

    # --- Private helpers ---

    def _draw_word(self, word_id: int, word_data: Dict) -> None:
        x = word_data['position']['x']
        y = word_data['position']['y']
        word = word_data['word']
        size = word_data['size']
        tone_pair = word_data.get('tonePair', '')

        text_ids, outline_ids, character_positions = self._draw_word_with_tones(
            word_id, x, y, word, size, tone_pair
        )
        self.word_objects[word_id] = {
            'text_id': text_ids[0] if text_ids else None,
            'text_ids': text_ids,
            'outline_ids': outline_ids,
            'character_positions': character_positions,
            'pinyin_text_id': None,
            'pinyin_text_ids': [],
            'pinyin_outline_ids': [],
            'translation_text_id': None,
            'translation_outline_ids': [],
            'progress_ids': [],
            'badge_ids': [],
            'selection_rect_id': None,
            'data': word_data,
        }
        if word_data.get('hasPinyin') and word_data.get('pinyin'):
            self._draw_pinyin(word_id, x, y - size - 5,
                              word_data['pinyin'], int(size * 0.5))
        if word_data.get('hasTranslation') and word_data.get('translation'):
            self._draw_translation(word_id, x, y + size + 10,
                                   word_data['translation'], int(size * 0.5))
        self._draw_badge(word_id, self.word_objects[word_id])

    def _draw_badge(self, word_id: int, word_obj: Dict) -> None:
        """A small check at the top-right of the glyphs of a mastered word."""
        word_obj['badge_ids'] = []
        word_data = word_obj['data']
        if not is_mastered(word_data):
            return
        boxes = [b for b in (self.canvas.bbox(t) for t in word_obj.get('text_ids') or []) if b]
        if not boxes:
            return
        right = max(b[2] for b in boxes)
        top = min(b[1] for b in boxes)
        font = ("Arial", max(10, int(word_data['size'] * 0.3)), "bold")
        tag = f"word_{word_id}_badge"
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                word_obj['badge_ids'].append(self.canvas.create_text(
                    right + dx, top + dy, text="✓", font=font,
                    fill="black", anchor="sw", tags=tag,
                ))
        word_obj['badge_ids'].append(self.canvas.create_text(
            right, top, text="✓", font=font,
            fill=BADGE_COLOR, anchor="sw", tags=tag,
        ))

    def _draw_progress(self, word_id: int, word_obj: Dict) -> None:
        """The row of correct-answer dots under the selected word.

        Sits at a fixed height so it holds still when the translation goes away,
        moving down only to clear a translation taller than one line.
        """
        self._delete_progress(word_obj)
        word_data = word_obj['data']
        size = word_data['size']
        x = word_data['position']['x']
        y = word_data['position']['y'] + size + 10 + int(size * 0.5)
        translation_id = word_obj.get('translation_text_id')
        translation_box = self.canvas.bbox(translation_id) if translation_id else None
        if translation_box:
            y = max(y, translation_box[3] + 2)

        round_number, filled = dots(word_data.get('correctCount', 0))
        diameter = max(6, size // 8)
        step = diameter + max(2, diameter // 2)
        left = x - (step * (DOTS_PER_ROUND - 1) + diameter) / 2
        for index in range(DOTS_PER_ROUND):
            color = ROUND_COLORS[round_number] if index < filled else EMPTY_DOT_COLOR
            dot_left = left + index * step
            word_obj['progress_ids'].append(self.canvas.create_oval(
                dot_left, y, dot_left + diameter, y + diameter,
                fill=color, outline="", tags=f"word_{word_id}_progress",
            ))

    def _delete_progress(self, word_obj: Dict) -> None:
        for tid in word_obj.get('progress_ids') or []:
            self.canvas.delete(tid)
        word_obj['progress_ids'] = []

    def _delete_word_visuals(self, word_obj: Dict) -> None:
        ids: List[int] = []
        if word_obj.get('text_id'):
            ids.append(word_obj['text_id'])
        ids.extend(word_obj.get('text_ids', []) or [])
        ids.extend(word_obj.get('outline_ids', []) or [])
        if word_obj.get('selection_rect_id'):
            ids.append(word_obj['selection_rect_id'])
        if word_obj.get('pinyin_text_id'):
            ids.append(word_obj['pinyin_text_id'])
        ids.extend(word_obj.get('pinyin_text_ids', []) or [])
        ids.extend(word_obj.get('pinyin_outline_ids', []) or [])
        if word_obj.get('translation_text_id'):
            ids.append(word_obj['translation_text_id'])
        ids.extend(word_obj.get('translation_outline_ids', []) or [])
        ids.extend(word_obj.get('progress_ids', []) or [])
        ids.extend(word_obj.get('badge_ids', []) or [])

        for tid in ids:
            try:
                self.canvas.delete(tid)
            except Exception:
                pass

    def _compute_full_bbox(self, word_obj: Dict
                           ) -> Optional[Tuple[int, int, int, int]]:
        bbox: Optional[List[int]] = None
        main_ids: List[int] = []
        if word_obj.get('text_id'):
            main_ids.append(word_obj['text_id'])
        main_ids.extend(word_obj.get('text_ids', []) or [])
        for tid in main_ids:
            tb = self.canvas.bbox(tid)
            if tb:
                if bbox is None:
                    bbox = list(tb)
                else:
                    bbox[0] = min(bbox[0], tb[0])
                    bbox[1] = min(bbox[1], tb[1])
                    bbox[2] = max(bbox[2], tb[2])
                    bbox[3] = max(bbox[3], tb[3])
        if not bbox:
            return None
        # Expand over ALL pinyin syllables (not just the first) plus the
        # translation, so the selection rectangle wraps everything drawn.
        extra_ids: List[int] = list(word_obj.get('pinyin_text_ids') or [])
        if word_obj.get('translation_text_id'):
            extra_ids.append(word_obj['translation_text_id'])
        extra_ids.extend(word_obj.get('progress_ids') or [])
        for tid in extra_ids:
            tb = self.canvas.bbox(tid)
            if tb:
                bbox[0] = min(bbox[0], tb[0])
                bbox[1] = min(bbox[1], tb[1])
                bbox[2] = max(bbox[2], tb[2])
                bbox[3] = max(bbox[3], tb[3])
        return tuple(bbox)  # type: ignore[return-value]

    def _draw_word_with_tones(self, word_id: int, x: int, y: int,
                              word: str, size: int, tone_pair: str
                              ) -> Tuple[List[int], List[int], List[Dict]]:
        if not tone_pair or not word:
            return self._draw_text_centered(word_id, x, y, word, size, "white")

        tones = [ch for ch in tone_pair if ch in '12345']
        chars = list(word)

        canvas_font = tkfont.Font(family="Arial", size=size, weight="bold")
        total_width = canvas_font.measure(word)
        if total_width <= 0:
            return self._draw_text_centered(word_id, x, y, word, size, "white")

        left_edge = x - total_width / 2
        text_ids: List[int] = []
        outline_ids: List[int] = []
        character_positions: List[Dict] = []
        for idx, ch in enumerate(chars):
            prefix_width = canvas_font.measure(word[:idx])
            char_width = canvas_font.measure(ch)
            char_center_x = left_edge + prefix_width + (char_width / 2)
            tone = tones[idx] if idx < len(tones) else None
            color = TONE_COLORS.get(tone, 'white') if tone else 'white'

            character_positions.append({
                'index': idx,
                'char': ch,
                'x': char_center_x,
                'y': y,
                'width': char_width,
            })

            for dx in (-2, -1, 0, 1, 2):
                for dy in (-2, -1, 0, 1, 2):
                    if dx == 0 and dy == 0:
                        continue
                    outline_ids.append(self.canvas.create_text(
                        int(char_center_x + dx), int(y + dy),
                        text=ch, font=("Arial", size, "bold"),
                        fill="black", tags=f"word_{word_id}_outline",
                    ))
            text_ids.append(self.canvas.create_text(
                int(char_center_x), y,
                text=ch, font=("Arial", size, "bold"),
                fill=color, tags=f"word_{word_id}",
            ))
        return text_ids, outline_ids, character_positions

    def _draw_text_centered(self, word_id: int, x: int, y: int,
                            word: str, size: int, color: str
                            ) -> Tuple[List[int], List[int], List[Dict]]:
        outline_ids: List[int] = []
        for dx in (-2, -1, 0, 1, 2):
            for dy in (-2, -1, 0, 1, 2):
                if dx == 0 and dy == 0:
                    continue
                outline_ids.append(self.canvas.create_text(
                    x + dx, y + dy, text=word,
                    font=("Arial", size, "bold"),
                    fill="black", tags=f"word_{word_id}_outline",
                ))
        text_id = self.canvas.create_text(
            x, y, text=word,
            font=("Arial", size, "bold"),
            fill=color, tags=f"word_{word_id}",
        )
        canvas_font = tkfont.Font(family="Arial", size=size, weight="bold")
        total_width = canvas_font.measure(word)
        left_edge = x - total_width / 2
        character_positions: List[Dict] = []
        for idx, ch in enumerate(word):
            prefix_width = canvas_font.measure(word[:idx])
            char_width = canvas_font.measure(ch)
            char_center_x = left_edge + prefix_width + (char_width / 2)
            character_positions.append({
                'index': idx,
                'char': ch,
                'x': char_center_x,
                'y': y,
                'width': char_width,
            })
        return [text_id], outline_ids, character_positions

    def _draw_pinyin(self, word_id: int, x: int, y: int,
                     pinyin: str, size: int) -> None:
        try:
            self.canvas.delete(f"word_{word_id}_pinyin")
            self.canvas.delete(f"word_{word_id}_pinyin_outline")
        except Exception:
            pass

        word_obj = self.word_objects.get(word_id, {})
        word_data = word_obj.get('data') or {}
        tone_pair = word_data.get('tonePair') or ''
        word_text = word_data.get('word') or ''

        syllables = [s for s in (pinyin or '').split() if s]
        tones = [ch for ch in tone_pair if ch in '12345']
        chars = list(word_text)

        if chars and syllables:
            main_size = int(word_data.get('size') or 0)
            try:
                canvas_font = tkfont.Font(family="Arial", size=main_size, weight="bold")
                total_width = canvas_font.measure(word_text)
            except Exception:
                total_width = 0

            if total_width > 0:
                left_edge = x - total_width / 2
                char_centers: List[int] = []
                for idx, ch in enumerate(chars):
                    prefix_width = canvas_font.measure(word_text[:idx])
                    char_width = canvas_font.measure(ch)
                    char_centers.append(int(left_edge + prefix_width + char_width / 2))

                count = min(len(chars), len(syllables))

                drawn_colors: List[str] = []
                for tid in word_obj.get('text_ids') or []:
                    try:
                        drawn_colors.append(self.canvas.itemcget(tid, 'fill'))
                    except Exception:
                        drawn_colors.append('white')

                try:
                    base_font = tkfont.Font(family="Arial", size=size, weight="bold")
                    char_w = [canvas_font.measure(ch) for ch in chars[:count]]
                    syll_w = [base_font.measure(s) for s in syllables[:count]]
                    scales = [(char_w[i] * 0.9) / max(1, syll_w[i]) for i in range(count)]
                    scale = min(scales) if scales else 1.0
                    scale = max(0.6, min(1.0, scale))
                    adj_size = max(8, int(size * scale))
                except Exception:
                    adj_size = size

                pinyin_text_ids: List[int] = []
                pinyin_outline_ids: List[int] = []
                for i in range(count):
                    syll = syllables[i]
                    if i < len(drawn_colors) and drawn_colors[i]:
                        color = drawn_colors[i]
                    else:
                        tone = tones[i] if i < len(tones) else None
                        color = TONE_COLORS.get(tone, 'white') if tone else 'white'
                    cx = char_centers[i] if i < len(char_centers) else x

                    for dx in (-2, -1, 0, 1, 2):
                        for dy in (-2, -1, 0, 1, 2):
                            if dx == 0 and dy == 0:
                                continue
                            pinyin_outline_ids.append(self.canvas.create_text(
                                int(cx + dx), int(y + dy), text=syll,
                                font=("Arial", adj_size, "bold"),
                                fill="black",
                                tags=f"word_{word_id}_pinyin_outline",
                            ))
                    pinyin_text_ids.append(self.canvas.create_text(
                        int(cx), y, text=syll,
                        font=("Arial", adj_size, "bold"),
                        fill=color, tags=f"word_{word_id}_pinyin",
                    ))
                word_obj['pinyin_text_id'] = pinyin_text_ids[0] if pinyin_text_ids else None
                word_obj['pinyin_text_ids'] = pinyin_text_ids
                word_obj['pinyin_outline_ids'] = pinyin_outline_ids
                return

        # Fallback: single white pinyin centered
        pinyin_outline_ids = []
        for dx in (-2, -1, 0, 1, 2):
            for dy in (-2, -1, 0, 1, 2):
                if dx == 0 and dy == 0:
                    continue
                pinyin_outline_ids.append(self.canvas.create_text(
                    x + dx, y + dy, text=pinyin,
                    font=("Arial", max(8, int(size * 0.9)), "bold"),
                    fill="black", tags=f"word_{word_id}_pinyin_outline",
                ))
        text_id = self.canvas.create_text(
            x, y, text=pinyin,
            font=("Arial", max(8, int(size * 0.9)), "bold"),
            fill="white", tags=f"word_{word_id}_pinyin",
        )
        word_obj['pinyin_text_id'] = text_id
        word_obj['pinyin_text_ids'] = [text_id]
        word_obj['pinyin_outline_ids'] = pinyin_outline_ids

    def _draw_translation(self, word_id: int, x: int, y: int,
                          translation: str, size: int) -> None:
        outline_ids: List[int] = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                outline_ids.append(self.canvas.create_text(
                    x + dx, y + dy, text=translation,
                    font=("Arial", size, "normal"),
                    fill="black", tags=f"word_{word_id}_translation_outline",
                ))
        text_id = self.canvas.create_text(
            x, y, text=translation,
            font=("Arial", size, "normal"),
            fill="#ffff99", tags=f"word_{word_id}_translation",
        )
        word_obj = self.word_objects.get(word_id)
        if word_obj is not None:
            word_obj['translation_text_id'] = text_id
            word_obj['translation_outline_ids'] = outline_ids
