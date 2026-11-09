import unittest

from word_progress import apply_server_progress, dots, register_correct, seed_amount


def word(count=0, has_pinyin=True, has_translation=True):
    return {'correctCount': count, 'hasPinyin': has_pinyin,
            'hasTranslation': has_translation}


class RegisterCorrectTest(unittest.TestCase):
    def test_first_answer_hides_pinyin_only(self):
        w = word()
        register_correct(w)
        self.assertEqual(w['correctCount'], 1)
        self.assertEqual(w['pendingCorrect'], 1)
        self.assertFalse(w['hasPinyin'])
        self.assertTrue(w['hasTranslation'])

    def test_manual_toggle_holds_between_milestones(self):
        w = word(count=3, has_pinyin=True)
        register_correct(w)
        self.assertTrue(w['hasPinyin'])

    def test_tenth_answer_reapplies_hidden_pinyin(self):
        w = word(count=9, has_pinyin=True)
        register_correct(w)
        self.assertFalse(w['hasPinyin'])
        self.assertTrue(w['hasTranslation'])

    def test_twentieth_answer_hides_both(self):
        w = word(count=19, has_pinyin=True)
        register_correct(w)
        self.assertFalse(w['hasPinyin'])
        self.assertFalse(w['hasTranslation'])

    def test_nothing_is_forced_past_twenty(self):
        w = word(count=20, has_pinyin=True, has_translation=True)
        register_correct(w)
        self.assertEqual(w['correctCount'], 21)
        self.assertTrue(w['hasPinyin'])
        self.assertTrue(w['hasTranslation'])


class ApplyServerProgressTest(unittest.TestCase):
    def test_takes_total_plus_pending_and_level(self):
        w = dict(word(count=3), pendingCorrect=1, confidenceLevel=1)
        self.assertTrue(apply_server_progress(w, 11, 2))
        self.assertEqual(w['correctCount'], 12)
        self.assertEqual(w['confidenceLevel'], 2)

    def test_reports_no_change(self):
        w = dict(word(count=5), confidenceLevel=1)
        self.assertFalse(apply_server_progress(w, 5, 1))
        self.assertFalse(apply_server_progress(w, None, None))


class SeedAmountTest(unittest.TestCase):
    def test_only_the_missing_part_and_never_negative(self):
        self.assertEqual(seed_amount(13, 4), 9)
        self.assertEqual(seed_amount(3, 4), 0)


class DotsTest(unittest.TestCase):
    def test_limits(self):
        for count, expected in ((0, (1, 0)), (1, (1, 1)), (9, (1, 9)), (10, (2, 0)),
                                (13, (2, 3)), (19, (2, 9)), (20, (2, 10)), (21, (2, 10))):
            self.assertEqual(dots(count), expected, count)


if __name__ == '__main__':
    unittest.main()
