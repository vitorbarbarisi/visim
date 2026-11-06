import unittest

from confidence_loader import ConfidenceLoader
from tests.test_background_sync import ManualTasks


class ConfidenceLoaderTest(unittest.TestCase):
    def setUp(self):
        self.tasks = ManualTasks()
        self.answers = {}
        self.asked = []
        self.loaded = []

        def fetch(word):
            self.asked.append(word)
            return self.answers.get(word)

        self.loader = ConfidenceLoader(
            fetch, self.tasks,
            on_loaded=lambda w, level: self.loaded.append((w['word'], level)))

    def test_asks_every_word_and_reports_the_levels_that_changed(self):
        self.answers = {'好': {'confidence_level': 3}, '你': {'confidence_level': 1}}
        words = [{'word': '好'}, {'word': '你', 'confidenceLevel': 1}]
        self.loader.start(words)
        self.tasks.run_all()
        self.assertEqual(self.asked, ['好', '你'])
        self.assertEqual(self.loaded, [('好', 3)])

    def test_results_of_a_closed_file_are_dropped(self):
        self.answers = {'好': {'confidence_level': 3}, '你': {'confidence_level': 2}}
        self.loader.start([{'word': '好'}])
        self.loader.start([{'word': '你'}])
        self.tasks.run_all()
        self.assertEqual(self.loaded, [('你', 2)])

    def test_retry_asks_only_the_unanswered_words(self):
        self.answers = {'好': {'confidence_level': 3}}
        self.loader.start([{'word': '好'}, {'word': '你'}])
        self.tasks.run_all()
        self.asked.clear()
        self.answers['你'] = {'confidence_level': 3}
        self.loader.retry_now()
        self.tasks.run_all()
        self.assertEqual(self.asked, ['你'])
        self.assertEqual(self.loaded, [('好', 3), ('你', 3)])


if __name__ == '__main__':
    unittest.main()
