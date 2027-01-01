import unittest

from word_edits import CONFIDENCE, PINYIN, TRANSLATION, PendingEdits, normalize_edit


class NormalizeEditTest(unittest.TestCase):
    def test_confidence_accepts_only_the_api_range(self):
        for text in ('1', '2', '3', '4', ' 2 '):
            self.assertEqual(normalize_edit(CONFIDENCE, text), text.strip())
        for text in ('0', '5', 'abc', '', '2.5'):
            self.assertIsNone(normalize_edit(CONFIDENCE, text), text)

    def test_text_fields_must_not_be_blank(self):
        self.assertEqual(normalize_edit(PINYIN, ' xué xí '), 'xué xí')
        self.assertIsNone(normalize_edit(PINYIN, ''))
        self.assertIsNone(normalize_edit(TRANSLATION, '   '))


class PendingEditsTest(unittest.TestCase):
    def test_records_an_edit(self):
        edits = PendingEdits()
        edits.set('学习', TRANSLATION, 'estudar', 'aprender')
        edit = edits.get('学习', TRANSLATION)
        self.assertEqual((edit.original, edit.value), ('estudar', 'aprender'))
        self.assertEqual(len(edits), 1)

    def test_same_value_is_not_an_edit(self):
        edits = PendingEdits()
        edits.set('学习', TRANSLATION, 'estudar', 'estudar')
        self.assertEqual(len(edits), 0)

    def test_first_original_stands_across_edits(self):
        edits = PendingEdits()
        edits.set('学习', TRANSLATION, 'estudar', 'a')
        edits.set('学习', TRANSLATION, 'a', 'b')
        self.assertEqual(edits.get('学习', TRANSLATION).original, 'estudar')

    def test_typing_the_original_back_undoes_the_edit(self):
        edits = PendingEdits()
        edits.set('学习', TRANSLATION, 'estudar', 'a')
        edits.set('学习', TRANSLATION, 'a', 'estudar')
        self.assertIsNone(edits.get('学习', TRANSLATION))

    def test_remove_word_keeps_other_words(self):
        edits = PendingEdits()
        edits.set('学习', TRANSLATION, 'x', 'y')
        edits.set('学习', PINYIN, 'x', 'y')
        edits.set('学校', PINYIN, 'x', 'y')
        edits.remove_word('学习')
        self.assertEqual([e.word for e in edits.all()], ['学校'])


if __name__ == '__main__':
    unittest.main()
