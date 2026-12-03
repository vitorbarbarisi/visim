import unittest

from file_mastery import FileStatus, all_mastered, file_status, is_mastered


class FileMasteryTest(unittest.TestCase):
    def test_word_at_level_three_is_mastered(self):
        self.assertTrue(is_mastered({'confidenceLevel': 3}))
        self.assertFalse(is_mastered({'confidenceLevel': 2}))
        self.assertFalse(is_mastered({}))

    def test_file_is_mastered_when_every_word_is(self):
        self.assertTrue(all_mastered([{'confidenceLevel': 3}, {'confidenceLevel': 3}]))

    def test_one_word_below_three_breaks_it(self):
        self.assertFalse(all_mastered([{'confidenceLevel': 3}, {'confidenceLevel': 1}]))

    def test_empty_file_is_not_mastered(self):
        self.assertFalse(all_mastered([]))

    def _status(self, *levels):
        return file_status([{'confidenceLevel': level} for level in levels])

    def test_status_is_mastered_when_every_word_is_at_three(self):
        self.assertEqual(self._status(3, 3), FileStatus.MASTERED)

    def test_status_is_learned_with_no_word_below_two(self):
        self.assertEqual(self._status(2, 3), FileStatus.LEARNED)
        self.assertEqual(self._status(2, 2), FileStatus.LEARNED)

    def test_status_is_in_progress_with_a_word_at_one_or_unknown(self):
        self.assertEqual(self._status(1, 3), FileStatus.IN_PROGRESS)
        self.assertEqual(self._status(0, 2), FileStatus.IN_PROGRESS)
        self.assertEqual(file_status([{}]), FileStatus.IN_PROGRESS)

    def test_status_of_an_empty_file(self):
        self.assertEqual(self._status(), FileStatus.EMPTY)


if __name__ == "__main__":
    unittest.main()
