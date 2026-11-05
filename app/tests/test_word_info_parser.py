import unittest

from word_info_parser import apply_word_info

INFO = {'pinyin': 'zhè yàng', 'translation': 'assim', 'tone_pair': 44}


def _word(**overrides):
    word = {'word': '這樣', 'pinyin': 'old', 'translation': 'old', 'tonePair': ''}
    word.update(overrides)
    return word


class ApplyWordInfoTest(unittest.TestCase):
    def test_fields_not_edited_take_the_server_value(self):
        word = _word()
        apply_word_info(word, INFO)
        self.assertEqual(word['pinyin'], 'zhè yàng')
        self.assertEqual(word['translation'], 'assim')
        self.assertEqual(word['tonePair'], '44')

    def test_edited_pinyin_is_kept_and_the_rest_still_updates(self):
        word = _word(pinyinEdited=True)
        apply_word_info(word, INFO)
        self.assertEqual(word['pinyin'], 'old')
        self.assertEqual(word['translation'], 'assim')
        self.assertEqual(word['tonePair'], '44')

    def test_edited_translation_is_kept_and_the_rest_still_updates(self):
        word = _word(translationEdited=True)
        apply_word_info(word, INFO)
        self.assertEqual(word['translation'], 'old')
        self.assertEqual(word['pinyin'], 'zhè yàng')


if __name__ == '__main__':
    unittest.main()
