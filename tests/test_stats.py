# Tests for stats.py. Run from the project root: python -m unittest
import json
import tempfile
import unittest
from pathlib import Path

from dcode import stats


def request(session='s1', task=1, model='claude-opus-5-5', prompt=1000, completion=100,
            cached=0, seconds=1.0, **extra):
    return {'type': 'request', 'session': session, 'task': task, 'model': model,
            'prompt_tokens': prompt, 'completion_tokens': completion, 'cached_tokens': cached,
            'seconds': seconds, 'retries': 0, 'truncated': False, 'refused': False, **extra}


def task_end(session='s1', task=1, status='completed', seconds=10.0, responses=1):
    return {'type': 'task_end', 'session': session, 'task': task, 'status': status,
            'seconds': seconds, 'responses': responses}


class CostTests(unittest.TestCase):
    def test_cached_tokens_are_billed_at_the_cache_price(self):
        # opus 5.5: 200 uncached at $4/M, 800 cached at $0.20/M, 100 output at $20/M
        cost = stats.request_cost(request(prompt=1000, cached=800, completion=100))
        self.assertAlmostEqual(cost, (200 * 4 + 800 * 0.20 + 100 * 20) / 1_000_000)

    def test_missing_cache_price_is_ten_percent_of_input(self):
        self.assertAlmostEqual(stats.price('claude-haiku-5-5')[2], 0.01)

    def test_free_models_cost_nothing(self):
        self.assertEqual(stats.request_cost(request(model='some/model:free')), 0)

    def test_unknown_models_have_no_cost(self):
        self.assertIsNone(stats.request_cost(request(model='some/paid-model')))


class PercentileTests(unittest.TestCase):
    def test_nearest_rank(self):
        values = list(range(1, 101))
        self.assertEqual(stats.percentile(values, 50), 50)
        self.assertEqual(stats.percentile(values, 95), 95)
        self.assertEqual(stats.percentile([7], 95), 7)
        self.assertEqual(stats.percentile([3, 1, 2], 50), 2)

    def test_no_values(self):
        self.assertIsNone(stats.percentile([], 50))


class SummariseTests(unittest.TestCase):
    def test_counts_tokens_tasks_tools_and_ratings(self):
        events = [
            request(cached=600, retries=2),
            request(seconds=4.0, truncated=True),
            {'type': 'tool', 'session': 's1', 'task': 1, 'name': 'bash', 'error': True},
            {'type': 'tool', 'session': 's1', 'task': 1, 'name': 'bash', 'error': False},
            task_end(seconds=20.0, responses=2),
            task_end(task=2, status='failed', seconds=2.0, responses=0),
            {'type': 'rating', 'session': 's1', 'task': 1, 'value': 'bad'},
            {'type': 'rating', 'session': 's1', 'task': 1, 'value': 'good'},  # changed their mind
        ]
        s = stats.summarise(events)
        self.assertEqual((s['requests'], s['prompt_tokens'], s['cached_tokens']), (2, 2000, 600))
        self.assertAlmostEqual(s['cache_rate'], 0.3)
        self.assertEqual((s['tasks'], s['completed'], s['failed']), (2, 1, 1))
        self.assertEqual((s['good'], s['bad']), (1, 0))
        self.assertEqual((s['tool_calls'], s['tool_errors']), (2, 1))
        self.assertEqual((s['retries'], s['truncated'], s['refused']), (2, 1, 0))
        self.assertEqual(s['p95_response_seconds'], 4.0)
        self.assertEqual(s['median_task_seconds'], 2.0)
        self.assertEqual(s['unpriced_requests'], 0)

    def test_requests_without_a_price_are_counted(self):
        s = stats.summarise([request(model='some/paid-model'), request()])
        self.assertEqual(s['unpriced_requests'], 1)
        self.assertGreater(s['cost'], 0)


class GroupTests(unittest.TestCase):
    def test_by_session(self):
        groups = stats.group_events([request(session='a'), request(session='b'), task_end(session='a')])
        self.assertEqual({k: len(v) for k, v in groups.items()}, {'a': 2, 'b': 1})

    def test_by_model_puts_task_events_with_their_requests_model(self):
        events = [request(model='m1'), task_end(), request(session='s2', model='m2'),
                  task_end(session='s2')]
        groups = stats.group_events(events, by='model')
        self.assertEqual({k: [e['type'] for e in v] for k, v in groups.items()},
                         {'m1': ['request', 'task_end'], 'm2': ['request', 'task_end']})


class LoadTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def write(self, name, *lines):
        (self.dir / name).write_text('\n'.join(lines) + '\n', encoding='utf-8')

    def test_reads_every_session_and_skips_broken_lines(self):
        self.write('2026-01-01_10-00-00.jsonl', json.dumps(request(session='a')), '{"type": "requ')
        self.write('2026-01-02_10-00-00.jsonl', json.dumps(request(session='b')))
        self.write('2026-01-02_10-00-00.md', '# not an event file')
        self.assertEqual([e['session'] for e in stats.load_events(self.dir)], ['a', 'b'])

    def test_last_keeps_only_the_newest_sessions(self):
        for day in (1, 2, 3):
            self.write(f'2026-01-0{day}_10-00-00.jsonl', json.dumps(request(session=str(day))))
        self.assertEqual([e['session'] for e in stats.load_events(self.dir, last=2)], ['2', '3'])


if __name__ == '__main__':
    unittest.main()
