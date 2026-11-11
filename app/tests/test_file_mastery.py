import unittest

from file_mastery import all_mastered, is_mastered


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


if __name__ == "__main__":
    unittest.main()
