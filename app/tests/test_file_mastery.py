import unittest

from file_mastery import (FileStatus, all_mastered, answers_to_learned, file_status,
                          is_mastered, next_pending)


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

    def test_answers_to_learned_is_for_the_furthest_pending_word(self):
        words = [{'confidenceLevel': 1, 'correctCount': 3},
                 {'confidenceLevel': 1, 'correctCount': 8},
                 {'correctCount': 0}]
        self.assertEqual(answers_to_learned(words), 10)

    def test_answers_to_learned_ignores_words_at_two_or_three(self):
        words = [{'confidenceLevel': 1, 'correctCount': 6},
                 {'confidenceLevel': 2, 'correctCount': 0},
                 {'confidenceLevel': 3, 'correctCount': 0}]
        self.assertEqual(answers_to_learned(words), 4)

    def test_answers_to_learned_never_goes_negative(self):
        self.assertEqual(answers_to_learned([{'confidenceLevel': 1, 'correctCount': 12}]), 0)
        self.assertEqual(answers_to_learned([{'confidenceLevel': 2}]), 0)
        self.assertEqual(answers_to_learned([]), 0)

    def test_next_pending_goes_past_the_selected_word_and_wraps(self):
        words = [{'confidenceLevel': 1}, {'confidenceLevel': 2},
                 {'confidenceLevel': 0}, {'confidenceLevel': 3}]
        self.assertEqual(next_pending(words, 0), 2)
        self.assertEqual(next_pending(words, 2), 0)
        self.assertEqual(next_pending(words, 3), 0)

    def test_next_pending_without_a_selection_starts_at_the_top(self):
        self.assertEqual(next_pending([{'confidenceLevel': 3}, {}], None), 1)

    def test_next_pending_stays_on_the_only_pending_word(self):
        self.assertEqual(next_pending([{'confidenceLevel': 1}, {'confidenceLevel': 2}], 0), 0)

    def test_next_pending_with_none_left(self):
        self.assertIsNone(next_pending([{'confidenceLevel': 2}], 0))
        self.assertIsNone(next_pending([], None))


if __name__ == "__main__":
    unittest.main()
