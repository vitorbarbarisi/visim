import unittest

from confidence_sync import ConfidenceSync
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
            'correctCount': 0, 'syncedConfidence': 0}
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
    def __init__(self, current=1, accept=True):
        self.current = current
        self.accept = accept
        self.patches = []

    def fetch_word_info(self, _word):
        return None if self.current is None else {'confidence_level': self.current}

    def update_confidence(self, word, level):
        self.patches.append((word, level))
        return self.accept


class ConfidenceSyncTest(unittest.TestCase):
    def _sync(self, api):
        self.tasks = ManualTasks()
        self.synced = []
        return ConfidenceSync(api, self.tasks,
                              on_synced=lambda w, level: self.synced.append(level))

    def test_nothing_pending_below_ten(self):
        api = FakeApi()
        self._sync(api).sync_pending([word(correctCount=9)])
        self.assertEqual(self.tasks.pending, [])

    def test_sends_earned_level_once(self):
        api = FakeApi()
        sync = self._sync(api)
        w = word(correctCount=10)
        sync.sync_pending([w])
        self.tasks.run_all()
        sync.sync_pending([w])
        self.tasks.run_all()
        self.assertEqual(api.patches, [('好', 2)])
        self.assertEqual(w['syncedConfidence'], 2)
        self.assertEqual(self.synced, [2])

    def test_never_lowers_a_higher_level(self):
        api = FakeApi(current=3)
        sync = self._sync(api)
        w = word(correctCount=10)
        sync.sync_pending([w])
        self.tasks.run_all()
        self.assertEqual(api.patches, [])
        self.assertEqual(w['syncedConfidence'], 2)
        self.assertEqual(self.synced, [3])

    def test_failure_stays_pending_and_is_resent(self):
        api = FakeApi(accept=False)
        sync = self._sync(api)
        w = word(correctCount=20)
        sync.sync_pending([w])
        self.tasks.run_all()
        self.assertEqual(w['syncedConfidence'], 0)

        api.accept = True
        sync.sync_pending([w])
        self.tasks.run_all()
        self.assertEqual(w['syncedConfidence'], 3)
        self.assertEqual(api.patches, [('好', 3), ('好', 3)])

    def test_new_milestone_goes_out_after_the_one_in_flight(self):
        api = FakeApi()
        sync = self._sync(api)
        w = word(correctCount=10)
        sync.sync_pending([w])
        w['correctCount'] = 20
        sync.sync_pending([w])
        self.tasks.run_all()
        self.assertEqual(w['syncedConfidence'], 3)


if __name__ == '__main__':
    unittest.main()
