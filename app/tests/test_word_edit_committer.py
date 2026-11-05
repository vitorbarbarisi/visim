import unittest

from word_edit_committer import WordEditCommitter, build_payloads
from word_edits import CONFIDENCE, PINYIN, TRANSLATION, WordEdit


def edit(word, field, value):
    return WordEdit(word, field, 'old', value)


class InlineTasks:
    def submit(self, work, on_done=None, on_error=None):
        try:
            result = work()
        except Exception as exc:  # noqa: BLE001
            on_error(exc)
        else:
            on_done(result)


class FakeApi:
    def __init__(self, failing=(), raising=False):
        self.failing = failing
        self.raising = raising
        self.calls = []

    def update_word(self, word, fields):
        if self.raising:
            raise RuntimeError('boom')
        self.calls.append((word, fields))
        return None if word in self.failing else {'word': word, **fields}


class BuildPayloadsTest(unittest.TestCase):
    def test_groups_fields_per_word(self):
        payloads = build_payloads([edit('学习', TRANSLATION, 'a'),
                                   edit('学校', TRANSLATION, 'b'),
                                   edit('学习', CONFIDENCE, '2')])
        self.assertEqual(payloads, {'学习': {'translation': 'a', 'confidence_level': 2},
                                    '学校': {'translation': 'b'}})

    def test_new_pinyin_asks_the_server_to_recompute_the_tone(self):
        payloads = build_payloads([edit('学习', PINYIN, 'xué xí')])
        self.assertEqual(payloads['学习'], {'pinyin': 'xué xí', 'tone_pair': None})

    def test_other_fields_leave_the_tone_alone(self):
        payloads = build_payloads([edit('学习', CONFIDENCE, '1')])
        self.assertNotIn('tone_pair', payloads['学习'])


class CommitTest(unittest.TestCase):
    def _commit(self, api, edits):
        results = []
        WordEditCommitter(api, InlineTasks()).commit(edits, results.append)
        return results[0]

    def test_one_call_per_word(self):
        api = FakeApi()
        self._commit(api, [edit('学习', TRANSLATION, 'a'),
                           edit('学习', PINYIN, 'b')])
        self.assertEqual(len(api.calls), 1)

    def test_a_failed_word_does_not_stop_the_others(self):
        result = self._commit(FakeApi(failing=('学习',)),
                              [edit('学习', TRANSLATION, 'a'),
                               edit('学校', TRANSLATION, 'b')])
        self.assertEqual(result.failed, ['学习'])
        self.assertEqual(list(result.saved), ['学校'])

    def test_an_unexpected_error_reports_every_word_as_failed(self):
        result = self._commit(FakeApi(raising=True),
                              [edit('学习', TRANSLATION, 'a')])
        self.assertEqual(result.failed, ['学习'])
        self.assertEqual(result.saved, {})


if __name__ == '__main__':
    unittest.main()
