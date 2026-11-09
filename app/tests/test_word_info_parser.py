import unittest

from word_info_parser import apply_committed_edit, apply_word_info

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

    def test_takes_the_server_confidence_level(self):
        word = _word()
        apply_word_info(word, dict(INFO, confidence_level=3))
        self.assertEqual(word['confidenceLevel'], 3)

    def test_missing_confidence_keeps_the_saved_level(self):
        word = _word(confidenceLevel=3)
        apply_word_info(word, INFO)
        self.assertEqual(word['confidenceLevel'], 3)

    def test_correct_count_is_the_server_total_plus_what_is_pending(self):
        word = _word(correctCount=3, pendingCorrect=2)
        apply_word_info(word, dict(INFO, correct_count=12))
        self.assertEqual(word['correctCount'], 14)

    def test_missing_correct_count_keeps_the_saved_one(self):
        word = _word(correctCount=7)
        apply_word_info(word, INFO)
        self.assertEqual(word['correctCount'], 7)

    def test_count_waiting_to_seed_the_server_is_kept(self):
        word = _word(correctCount=13, seedCorrect=True)
        apply_word_info(word, dict(INFO, correct_count=2))
        self.assertEqual(word['correctCount'], 13)


class ApplyCommittedEditTest(unittest.TestCase):
    def test_overrides_an_earlier_hand_edit(self):
        word = _word(pinyinEdited=True)
        apply_committed_edit(word, {'pinyin': 'zhè yang', 'tone_pair': 45})
        self.assertEqual(word['pinyin'], 'zhè yang')
        self.assertFalse(word['pinyinEdited'])
        self.assertEqual(word['tonePair'], '45')

    def test_leaves_fields_outside_the_commit_alone(self):
        word = _word(translationEdited=True)
        apply_committed_edit(word, {'pinyin': 'x'})
        self.assertEqual(word['translation'], 'old')
        self.assertTrue(word['translationEdited'])

    def test_confidence_alone_only_sets_the_level(self):
        word = _word()
        apply_committed_edit(word, {'confidence_level': 3})
        self.assertEqual(word, _word(confidenceLevel=3))


if __name__ == '__main__':
    unittest.main()
