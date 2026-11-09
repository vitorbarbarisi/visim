import unittest

from progress_loader import ProgressLoader
from tests.test_background_sync import ManualTasks


class ProgressLoaderTest(unittest.TestCase):
    def setUp(self):
        self.tasks = ManualTasks()
        self.answers = {}
        self.asked = []
        self.loaded = []

        def fetch(word):
            self.asked.append(word)
            return self.answers.get(word)

        self.loader = ProgressLoader(
            fetch, self.tasks,
            on_loaded=lambda w, info: self.loaded.append((w['word'], info)))

    def test_asks_every_word_and_hands_over_each_answer(self):
        self.answers = {'好': {'correct_count': 3}, '你': {'correct_count': 0}}
        self.loader.start([{'word': '好'}, {'word': '你'}])
        self.tasks.run_all()
        self.assertEqual(self.asked, ['好', '你'])
        self.assertEqual(self.loaded, [('好', {'correct_count': 3}),
                                       ('你', {'correct_count': 0})])

    def test_results_of_a_closed_file_are_dropped(self):
        self.answers = {'好': {'correct_count': 3}, '你': {'correct_count': 2}}
        self.loader.start([{'word': '好'}])
        self.loader.start([{'word': '你'}])
        self.tasks.run_all()
        self.assertEqual([w for w, _ in self.loaded], ['你'])

    def test_retry_asks_only_the_unanswered_words(self):
        self.answers = {'好': {'correct_count': 3}}
        self.loader.start([{'word': '好'}, {'word': '你'}])
        self.tasks.run_all()
        self.asked.clear()
        self.answers['你'] = {'correct_count': 1}
        self.loader.retry_now()
        self.tasks.run_all()
        self.assertEqual(self.asked, ['你'])
        self.assertEqual([w for w, _ in self.loaded], ['好', '你'])


if __name__ == '__main__':
    unittest.main()
