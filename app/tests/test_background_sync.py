import unittest

from correct_sync import CorrectSync
from word_enricher import WordEnricher


class ManualTasks:
    """TaskRunner stand-in: the work runs when the test says so."""

    def __init__(self):
        self.pending = []

    def submit(self, work, on_done=None, on_error=None):
        self.pending.append((work, on_done))

    def run_one(self):
        work, on_done = self.pending.pop(0)
        on_done(work())

    def run_all(self):
        while self.pending:
            self.run_one()


def word(text='好', **fields):
    data = {'word': text, 'hasPinyin': True, 'hasTranslation': True,
            'pinyin': '', 'translation': '', 'tonePair': '',
            'correctCount': 0, 'pendingCorrect': 0}
    data.update(fields)
    return data


COMPLETE = {'pinyin': 'hǎo', 'translation': 'bom', 'tonePair': '3'}


class WordEnricherTest(unittest.TestCase):
    def setUp(self):
        self.tasks = ManualTasks()
        self.answers = {}
        self.asked = []
        self.timers = []
        self.fetched = []
        self.enricher = WordEnricher(
            self._fetch, self.tasks,
            schedule=lambda ms, fire: self.timers.append((ms, fire)),
            on_fetched=lambda w, info: self.fetched.append((w, info)),
        )

    def _fetch(self, text):
        self.asked.append(text)
        return self.answers.get(text)

    def test_only_words_missing_data_are_asked_for(self):
        self.answers['缺'] = {'pinyin': 'quē'}
        self.enricher.start([word('全', **COMPLETE), word('缺'),
                             word('藏', hasPinyin=False, hasTranslation=False)])
        self.tasks.run_all()
        self.assertEqual(self.asked, ['缺'])

    def test_words_are_fetched_one_at_a_time(self):
        self.enricher.start([word('一'), word('二')])
        self.assertEqual(len(self.tasks.pending), 1)

    def test_failure_retries_with_growing_delay(self):
        self.enricher.start([word('缺')])
        delays = []
        for _ in range(7):
            self.tasks.run_all()
            ms, fire = self.timers.pop()
            delays.append(ms)
            fire()
        self.assertEqual(delays, [2000, 4000, 8000, 16000, 30000, 30000, 30000])

    def test_answered_word_is_not_asked_again_even_if_incomplete(self):
        self.answers['缺'] = {'pinyin': 'quē'}
        self.enricher.start([word('缺')])
        self.tasks.run_all()
        self.assertEqual(self.timers, [])
        self.enricher.retry_now()
        self.tasks.run_all()
        self.assertEqual(self.asked, ['缺'])

    def test_late_result_of_the_previous_file_is_discarded(self):
        self.answers['旧'] = {'pinyin': 'jiù'}
        self.enricher.start([word('旧')])
        stale = self.tasks.pending.pop()
        self.enricher.start([])
        stale[1](stale[0]())
        self.assertEqual(self.fetched, [])

    def test_retry_now_disarms_the_pending_timer(self):
        self.enricher.start([word('缺')])
        self.tasks.run_all()
        _ms, fire = self.timers.pop()
        self.enricher.retry_now()
        self.tasks.run_all()
        asked = len(self.asked)
        fire()
        self.assertEqual(self.tasks.pending, [])
        self.assertEqual(len(self.asked), asked)


class FakeApi:
    """word-api stand-in that keeps one word's correct_count."""

    def __init__(self, count=0, level=1, online=True):
        self.count = count
        self.level = level
        self.online = online
        self.posts = []
        self.reads = 0

    def fetch_word_info(self, _word):
        self.reads += 1
        if not self.online:
            return None
        return {'correct_count': self.count, 'confidence_level': self.level}

    def register_correct(self, word, amount):
        if not self.online:
            return None
        self.posts.append((word, amount))
        self.count += amount
        self.level = max(self.level, 3 if self.count >= 20 else 2 if self.count >= 10 else 1)
        return {'correct_count': self.count, 'confidence_level': self.level}


class CorrectSyncTest(unittest.TestCase):
    def _sync(self, api):
        self.tasks = ManualTasks()
        self.synced = []
        return CorrectSync(api, self.tasks, on_synced=self.synced.append)

    def test_nothing_pending_sends_nothing(self):
        self._sync(FakeApi()).sync_pending([word(correctCount=5)])
        self.assertEqual(self.tasks.pending, [])

    def test_pending_answers_go_out_together_and_are_cleared(self):
        api = FakeApi(count=8)
        sync = self._sync(api)
        w = word(correctCount=10, pendingCorrect=2)
        sync.sync_pending([w])
        self.tasks.run_all()
        self.assertEqual(api.posts, [('好', 2)])
        self.assertEqual(w['pendingCorrect'], 0)
        self.assertEqual(w['correctCount'], 10)
        self.assertEqual(w['confidenceLevel'], 2)
        self.assertEqual(self.synced, [w])

    def test_takes_answers_given_elsewhere_from_the_server(self):
        api = FakeApi(count=15)
        sync = self._sync(api)
        w = word(correctCount=3, pendingCorrect=1)
        sync.sync_pending([w])
        self.tasks.run_all()
        self.assertEqual(w['correctCount'], 16)

    def test_failure_stays_pending_and_is_resent(self):
        api = FakeApi(online=False)
        sync = self._sync(api)
        w = word(correctCount=2, pendingCorrect=2)
        sync.sync_pending([w])
        self.tasks.run_all()
        self.assertEqual(w['pendingCorrect'], 2)
        self.assertEqual(self.synced, [])

        api.online = True
        sync.sync_pending([w])
        self.tasks.run_all()
        self.assertEqual(api.posts, [('好', 2)])
        self.assertEqual(w['pendingCorrect'], 0)

    def test_answer_given_while_in_flight_stays_pending(self):
        api = FakeApi()
        sync = self._sync(api)
        w = word(correctCount=1, pendingCorrect=1)
        sync.sync_pending([w])
        w['correctCount'], w['pendingCorrect'] = 2, 2
        sync.sync_pending([w])
        self.tasks.run_one()
        self.assertEqual(w['pendingCorrect'], 1)
        self.assertEqual(w['correctCount'], 2)
        self.tasks.run_all()
        self.assertEqual(api.posts, [('好', 1), ('好', 1)])
        self.assertEqual(w['pendingCorrect'], 0)

    def test_seed_sends_only_what_the_server_lacks(self):
        api = FakeApi(count=4)
        sync = self._sync(api)
        w = word(correctCount=13, seedCorrect=True)
        sync.sync_pending([w])
        self.tasks.run_all()
        self.assertEqual(api.posts, [('好', 9)])
        self.assertFalse(w['seedCorrect'])
        self.assertEqual(w['correctCount'], 13)
        self.assertEqual(w['confidenceLevel'], 2)

    def test_seed_plus_answers_given_before_it_went_out(self):
        api = FakeApi(count=4)
        sync = self._sync(api)
        w = word(correctCount=15, pendingCorrect=2, seedCorrect=True)
        sync.sync_pending([w])
        self.tasks.run_all()
        self.assertEqual(api.posts, [('好', 11)])
        self.assertEqual(w['correctCount'], 15)

    def test_seed_sends_nothing_when_the_server_is_ahead(self):
        api = FakeApi(count=30, level=3)
        sync = self._sync(api)
        w = word(correctCount=13, seedCorrect=True)
        sync.sync_pending([w])
        self.tasks.run_all()
        self.assertEqual(api.posts, [])
        self.assertFalse(w['seedCorrect'])
        self.assertEqual(w['correctCount'], 30)
        self.assertEqual(w['confidenceLevel'], 3)

    def test_seed_waits_when_the_server_cannot_be_read(self):
        api = FakeApi(online=False)
        sync = self._sync(api)
        w = word(correctCount=13, seedCorrect=True)
        sync.sync_pending([w])
        self.tasks.run_all()
        self.assertTrue(w['seedCorrect'])
        self.assertEqual(w['correctCount'], 13)


if __name__ == '__main__':
    unittest.main()
