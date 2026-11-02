"""Read canvas fields out of a word-api response."""
from typing import Dict, List, Optional


def apply_word_info(word_data: Dict, info: Optional[Dict]) -> None:
    """Copy whatever the response has into the word, keeping the rest."""
    word = word_data['word']
    pinyin_value = extract_pinyin(info)
    translation_value = extract_translation(info)
    tone_pair_value = extract_tone_pair(info)

    if pinyin_value:
        word_data['pinyin'] = pinyin_value
    else:
        print(f"word-api sem pinyin para: {word}")
    if translation_value:
        word_data['translation'] = translation_value
    else:
        print(f"word-api sem tradução para: {word}")
    if tone_pair_value:
        word_data['tonePair'] = tone_pair_value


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
