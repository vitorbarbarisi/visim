import os
import tempfile
import unittest

from csv_repository import CsvWordRepository

LEGACY = (
    "word,size,position_x,position_y,has_pinyin,has_translation,pinyin,translation,tone_pair\n"
    "這樣,56,152,778,false,false,zhè yàng,assim,44\n"
)


class CsvRepositoryTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, 'words.csv')

    def _write(self, text):
        with open(self.path, 'w', encoding='utf-8') as file:
            file.write(text)

    def test_legacy_file_opens_fully_visible_with_no_progress(self):
        self._write(LEGACY)
        word = CsvWordRepository(self.path).load()[0]
        self.assertTrue(word['hasPinyin'])
        self.assertTrue(word['hasTranslation'])
        self.assertEqual(word['correctCount'], 0)
        self.assertEqual(word['pendingCorrect'], 0)
        self.assertFalse(word['seedCorrect'])

    def test_per_file_count_is_marked_to_seed_the_server(self):
        header = LEGACY.splitlines()[0] + ",correct_count,synced_confidence\n"
        self._write(header + "這樣,56,152,778,false,true,,,,13,2\n"
                             "好,56,152,778,false,true,,,,0,0\n")
        words = CsvWordRepository(self.path).load()
        self.assertEqual(words[0]['correctCount'], 13)
        self.assertTrue(words[0]['seedCorrect'])
        self.assertEqual(words[0]['pendingCorrect'], 0)
        self.assertFalse(words[1]['seedCorrect'])

    def test_progress_and_flags_survive_a_round_trip(self):
        self._write(LEGACY)
        repo = CsvWordRepository(self.path)
        words = repo.load()
        words[0].update(hasPinyin=False, correctCount=13, pendingCorrect=2,
                        seedCorrect=True, confidenceLevel=3)
        repo.save(words)

        word = repo.load()[0]
        self.assertFalse(word['hasPinyin'])
        self.assertTrue(word['hasTranslation'])
        self.assertEqual(word['correctCount'], 13)
        self.assertEqual(word['pendingCorrect'], 2)
        self.assertTrue(word['seedCorrect'])
        self.assertEqual(word['confidenceLevel'], 3)

    def test_saved_file_does_not_seed_again(self):
        self._write(LEGACY)
        repo = CsvWordRepository(self.path)
        words = repo.load()
        words[0].update(correctCount=13)
        repo.save(words)
        self.assertFalse(repo.load()[0]['seedCorrect'])

    def test_invalid_count_reads_as_zero(self):
        header = LEGACY.splitlines()[0] + ",correct_count,synced_confidence\n"
        self._write(header + "這樣,56,152,778,false,true,,,,abc,\n")
        word = CsvWordRepository(self.path).load()[0]
        self.assertEqual(word['correctCount'], 0)
        self.assertFalse(word['seedCorrect'])
        self.assertFalse(word['hasPinyin'])

    def test_save_accepts_a_word_without_progress_fields(self):
        repo = CsvWordRepository(self.path)
        repo.save([{'word': '好', 'size': 36, 'position': {'x': 1, 'y': 2},
                    'hasPinyin': True, 'hasTranslation': True}])
        self.assertEqual(repo.load()[0]['correctCount'], 0)

    def test_file_without_edit_columns_reads_as_not_edited(self):
        self._write(LEGACY)
        word = CsvWordRepository(self.path).load()[0]
        self.assertFalse(word['pinyinEdited'])
        self.assertFalse(word['translationEdited'])

    def test_edit_flags_survive_a_round_trip(self):
        self._write(LEGACY)
        repo = CsvWordRepository(self.path)
        words = repo.load()
        words[0].update(pinyin='zhe yang', pinyinEdited=True)
        repo.save(words)

        word = repo.load()[0]
        self.assertEqual(word['pinyin'], 'zhe yang')
        self.assertTrue(word['pinyinEdited'])
        self.assertFalse(word['translationEdited'])


if __name__ == '__main__':
    unittest.main()
