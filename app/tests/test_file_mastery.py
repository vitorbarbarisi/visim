import unittest

from file_mastery import (FileStatus, all_mastered, answers_to_next_level,
                          file_status, is_mastered, next_lagging)


class FileMasteryTest(unittest.TestCase):
    def test_word_from_level_three_up_is_mastered(self):
        self.assertTrue(is_mastered({'confidenceLevel': 3}))
        self.assertTrue(is_mastered({'confidenceLevel': 4}))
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

    def test_level_four_counts_as_mastered_not_pending(self):
        self.assertEqual(self._status(3, 4), FileStatus.MASTERED)
        self.assertEqual(self._status(2, 4), FileStatus.LEARNED)
        self.assertIsNone(next_lagging([{'confidenceLevel': 4}], None))

    def test_status_is_learned_with_no_word_below_two(self):
        self.assertEqual(self._status(2, 3), FileStatus.LEARNED)
        self.assertEqual(self._status(2, 2), FileStatus.LEARNED)

    def test_status_is_in_progress_with_a_word_at_one_or_unknown(self):
        self.assertEqual(self._status(1, 3), FileStatus.IN_PROGRESS)
        self.assertEqual(self._status(0, 2), FileStatus.IN_PROGRESS)
        self.assertEqual(file_status([{}]), FileStatus.IN_PROGRESS)

    def test_status_of_an_empty_file(self):
        self.assertEqual(self._status(), FileStatus.EMPTY)

    def test_answers_to_next_level_is_for_the_furthest_pending_word(self):
        words = [{'confidenceLevel': 1, 'correctCount': 3},
                 {'confidenceLevel': 1, 'correctCount': 8},
                 {'correctCount': 0}]
        self.assertEqual(answers_to_next_level(words), 10)

    def test_pending_words_aim_at_level_two_even_beside_level_two_words(self):
        words = [{'confidenceLevel': 1, 'correctCount': 6},
                 {'confidenceLevel': 2, 'correctCount': 10},
                 {'confidenceLevel': 3, 'correctCount': 20}]
        self.assertEqual(answers_to_next_level(words), 4)

    def test_with_none_pending_level_two_words_aim_at_level_three(self):
        words = [{'confidenceLevel': 2, 'correctCount': 12},
                 {'confidenceLevel': 2, 'correctCount': 17},
                 {'confidenceLevel': 3, 'correctCount': 20}]
        self.assertEqual(answers_to_next_level(words), 8)

    def test_answers_to_next_level_never_goes_negative(self):
        self.assertEqual(answers_to_next_level([{'confidenceLevel': 1, 'correctCount': 12}]), 0)
        self.assertEqual(answers_to_next_level([{'confidenceLevel': 2, 'correctCount': 23}]), 0)

    def test_answers_to_next_level_with_nothing_lagging(self):
        self.assertEqual(answers_to_next_level([{'confidenceLevel': 3}]), 0)
        self.assertEqual(answers_to_next_level([]), 0)

    def test_next_lagging_goes_past_the_selected_word_and_wraps(self):
        words = [{'confidenceLevel': 1}, {'confidenceLevel': 2},
                 {'confidenceLevel': 0}, {'confidenceLevel': 3}]
        self.assertEqual(next_lagging(words, 0), 2)
        self.assertEqual(next_lagging(words, 2), 0)
        self.assertEqual(next_lagging(words, 3), 0)

    def test_next_lagging_moves_among_level_two_words_when_none_is_pending(self):
        words = [{'confidenceLevel': 2}, {'confidenceLevel': 3},
                 {'confidenceLevel': 2}, {'confidenceLevel': 3}]
        self.assertEqual(next_lagging(words, 0), 2)
        self.assertEqual(next_lagging(words, 2), 0)
        self.assertEqual(next_lagging(words, 1), 2)

    def test_next_lagging_without_a_selection_starts_at_the_top(self):
        self.assertEqual(next_lagging([{'confidenceLevel': 3}, {}], None), 1)

    def test_next_lagging_stays_on_the_only_lagging_word(self):
        self.assertEqual(next_lagging([{'confidenceLevel': 1}, {'confidenceLevel': 2}], 0), 0)
        self.assertEqual(next_lagging([{'confidenceLevel': 2}, {'confidenceLevel': 3}], 0), 0)

    def test_next_lagging_with_nothing_lagging(self):
        self.assertIsNone(next_lagging([{'confidenceLevel': 3}], 0))
        self.assertIsNone(next_lagging([], None))

if __name__ == "__main__":
    unittest.main()
