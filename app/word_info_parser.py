"""Read canvas fields out of a word-api response."""
from typing import Dict, List, Optional

from word_progress import apply_server_progress


def apply_word_info(word_data: Dict, info: Optional[Dict]) -> None:
    """Copy whatever the response has into the word, keeping the rest.

    A field the user edited by hand is kept too: the server may not have that
    edit (it was offline, or this response left before the edit reached it).
    """
    word = word_data['word']
    pinyin_value = extract_pinyin(info)
    translation_value = extract_translation(info)
    tone_pair_value = extract_tone_pair(info)

    if not pinyin_value:
        print(f"word-api sem pinyin para: {word}")
    elif not word_data.get('pinyinEdited'):
        word_data['pinyin'] = pinyin_value
    if not translation_value:
        print(f"word-api sem tradução para: {word}")
    elif not word_data.get('translationEdited'):
        word_data['translation'] = translation_value
    if tone_pair_value:
        word_data['tonePair'] = tone_pair_value
    apply_progress(word_data, info)


def apply_progress(word_data: Dict, info: Optional[Dict]) -> bool:
    """Take the response's correct_count and confidence_level; True if changed."""
    return apply_server_progress(word_data, extract_correct_count(info),
                                 extract_confidence(info))


def extract_correct_count(info: Optional[Dict]) -> Optional[int]:
    """The word's correct_count on the server, or None when it has none."""
    try:
        return max(0, int((info or {}).get('correct_count')))
    except (TypeError, ValueError):
        return None


def extract_confidence(info: Optional[Dict]) -> Optional[int]:
    """The word's confidence_level on the server, or None when it has none."""
    try:
        return int((info or {}).get('confidence_level'))
    except (TypeError, ValueError):
        return None


def apply_committed_edit(word_data: Dict, changed: Dict) -> None:
    """Take fields the user just committed to the server.

    Unlike apply_word_info this overrides an earlier hand edit: the new value is
    the newer one, and with the server holding it there is nothing left to keep.
    """
    if 'pinyin' in changed:
        word_data['pinyin'] = changed['pinyin']
        word_data['pinyinEdited'] = False
    if 'translation' in changed:
        word_data['translation'] = changed['translation']
        word_data['translationEdited'] = False
    tone_pair_value = extract_tone_pair(changed)
    if tone_pair_value:
        word_data['tonePair'] = tone_pair_value
    level = extract_confidence(changed)
    if level is not None:
        word_data['confidenceLevel'] = level


def extract_pinyin(info: Optional[Dict]) -> Optional[str]:
    if not isinstance(info, dict):
        return None
    if 'pinyin' in info:
        raw = info.get('pinyin')
        if isinstance(raw, list):
            return ' '.join(str(x) for x in raw if x)
        if raw is not None:
            return str(raw).strip()
    if 'pinyin_with_tone_marks' in info:
        return str(info.get('pinyin_with_tone_marks') or '').strip()
    if 'pinyin_tone_marks' in info:
        return str(info.get('pinyin_tone_marks') or '').strip()
    return None


def extract_translation(info: Optional[Dict]) -> Optional[str]:
    if not isinstance(info, dict):
        return None
    raw = (info.get('translation')
           or info.get('translations')
           or info.get('english')
           or info.get('meaning'))
    if raw is None:
        return None
    if isinstance(raw, list):
        seen: List[str] = []
        for item in raw:
            s = str(item).strip()
            if s and s not in seen:
                seen.append(s)
        return '; '.join(seen)
    return str(raw).strip()


def extract_tone_pair(info: Optional[Dict]) -> Optional[str]:
    if not isinstance(info, dict):
        return None
    raw = (info.get('tone_pairs') or info.get('tone_pair')
           or info.get('tonePairs') or info.get('tonepair'))
    if raw is None:
        return None
    filtered = ''.join(ch for ch in str(raw).strip() if ch in '12345')
    return filtered[:4] if filtered else ''
