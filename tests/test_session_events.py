# Tests for the .jsonl event log (chatlog.py) and how agent.py feeds it.
# Run from the project root: python -m unittest
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dcode import chatlog
from tests.test_agent_timing import FakeClock, FakeProvider, agent, reply, tool_call

USAGE = {'prompt_tokens': 1000, 'completion_tokens': 50, 'cached_tokens': 800, 'reasoning_tokens': None}


class ChatLogEventTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.clock = FakeClock()
        for patch in (
            mock.patch.object(chatlog, 'CHAT_DIR', self.dir),
            mock.patch.object(chatlog, 'time', self.clock),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.log = chatlog.ChatLog()

    def events(self):
        path = self.log.path.with_suffix('.jsonl')
        return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]

    def test_events_go_next_to_the_markdown_file(self):
        self.log.user('hi')
        self.assertTrue(self.log.path.with_suffix('.jsonl').exists())
        event = self.events()[0]
        self.assertEqual(event['type'], 'task_start')
        self.assertEqual(event['session'], self.log.path.stem)
        self.assertEqual(event['task'], 1)
        self.assertEqual(event['prompt_chars'], 2)

    def test_request_event_has_usage_and_outcome(self):
        self.log.user('hi')
        self.log.request('anthropic', 'claude-opus-5-5', USAGE, 2.5, retries=2, tool_calls=1)
        event = self.events()[-1]
        self.assertEqual(event['type'], 'request')
        self.assertEqual((event['provider'], event['model']), ('anthropic', 'claude-opus-5-5'))
        self.assertEqual((event['prompt_tokens'], event['completion_tokens'], event['cached_tokens']),
                         (1000, 50, 800))
        self.assertEqual((event['seconds'], event['retries'], event['tool_calls']), (2.5, 2, 1))
        self.assertEqual((event['truncated'], event['refused']), (False, False))

    def test_missing_token_counts_are_logged_as_zero(self):
        self.log.user('hi')
        self.log.request('openrouter', 'm', {'prompt_tokens': 10, 'completion_tokens': 2,
                                             'cached_tokens': None}, 1.0)
        self.assertEqual(self.events()[-1]['cached_tokens'], 0)

    def test_task_end_totals_tokens_and_tool_errors(self):
        self.log.user('go')
        self.log.request('p', 'm', USAGE, 1.0)
        self.log.request('p', 'm', USAGE, 1.0)
        self.log.tool('bash', {'command': 'dir'})
        self.log.tool_result('bash', 0.5, True, 'Error: boom')
        self.clock.now += 3
        self.log.task_end()
        end = self.events()[-1]
        self.assertEqual(end['type'], 'task_end')
        self.assertEqual((end['status'], end['seconds'], end['responses']), ('completed', 3.0, 0))
        self.assertEqual((end['tool_calls'], end['tool_errors']), (1, 1))
        self.assertEqual((end['prompt_tokens'], end['cached_tokens']), (2000, 1600))
        self.assertNotIn('error', end)

    def test_tool_event(self):
        self.log.user('go')
        self.log.tool_result('read_file', 0.25, False, 'abc')
        event = self.events()[-1]
        self.assertEqual((event['name'], event['seconds'], event['error'], event['output_chars']),
                         ('read_file', 0.25, False, 3))

    def test_failed_task_records_the_error(self):
        self.log.user('go')
        self.log.task_end('failed', error='RateLimitError')
        self.assertEqual(self.events()[-1]['error'], 'RateLimitError')

    def test_tasks_are_numbered_per_session(self):
        self.log.user('one')
        self.log.task_end()
        self.log.user('two')
        self.log.task_end()
        self.assertEqual([e['task'] for e in self.events() if e['type'] == 'task_end'], [1, 2])
        self.log.new_session()
        self.clock.now += 1
        with mock.patch.object(chatlog, '_now', return_value='2030-01-01 00:00:00'):
            self.log.user('fresh')  # a new file, so the timestamp in the name must differ
        self.assertEqual(self.events()[0]['task'], 1)

    def test_rating_applies_to_the_last_finished_task(self):
        self.log.user('one')
        self.log.task_end()
        self.assertTrue(self.log.rate('good', 'nice fix'))
        rating = self.events()[-1]
        self.assertEqual((rating['type'], rating['task'], rating['value'], rating['note']),
                         ('rating', 1, 'good', 'nice fix'))
        self.assertIn('*Rated good: nice fix*', self.log.path.read_text(encoding='utf-8'))

    def test_nothing_to_rate_before_a_task_ends(self):
        self.assertFalse(self.log.rate('good'))
        self.log.user('one')
        self.assertFalse(self.log.rate('good'))
        self.assertNotIn('rating', [e['type'] for e in self.events()])

    def test_markdown_log_is_unchanged_by_events(self):
        self.log.user('hi')
        self.log.request('p', 'm', USAGE, 1.0)
        self.log.tool_result('bash', 0.1, False, 'ok')
        self.assertEqual(self.log.path.read_text(encoding='utf-8').count('\n## '), 1)

    def test_event_errors_never_reach_the_agent(self):
        blocker = self.dir / 'a-file'
        blocker.write_text('')
        with mock.patch.object(chatlog, 'CHAT_DIR', blocker / 'chat-history'):
            self.log.user('hi')
            self.log.request('p', 'm', USAGE, 1.0)
            self.log.tool_result('bash', 0.1, False, 'ok')
            self.log.task_end()
        self.assertIsNone(self.log.path)


class RetryingProvider(FakeProvider):
    # calls on_retry before answering, like with_retries does after a 429
    def __init__(self, clock, retries):
        super().__init__(clock)
        self.retries = retries

    def call(self, messages, reminder, on_retry=None):
        for attempt in range(self.retries):
            on_retry(RuntimeError('429'), 1, attempt + 1, 5)
        return super().call(messages, reminder, on_retry)


class AgentEventTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.clock = FakeClock()
        self.provider = RetryingProvider(self.clock, retries=0)
        self.ui = mock.MagicMock()
        self.log = chatlog.ChatLog()

        def slow_echo(text):
            self.clock.now += 1.0
            return text

        def broken(**_):
            raise ValueError('nope')

        for patch in (
            mock.patch.object(chatlog, 'CHAT_DIR', Path(tmp.name)),
            mock.patch.object(chatlog, 'time', self.clock),
            mock.patch.object(agent, 'time', self.clock),
            mock.patch.object(agent, 'chatlog', self.log),
            mock.patch.object(agent, 'provider', self.provider),
            mock.patch.object(agent, 'ui', self.ui),
            mock.patch.object(agent, 'reminder', lambda: {'content': ''}),
            mock.patch.dict(agent.TOOLS, {'echo': slow_echo, 'broken': broken}),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def events(self, kind=None):
        path = self.log.path.with_suffix('.jsonl')
        events = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
        return [e for e in events if kind is None or e['type'] == kind]

    def run_main(self, *inputs):
        self.ui.read_input.side_effect = [*inputs, EOFError()]
        agent.main()

    def test_each_request_is_logged_with_provider_model_and_timing(self):
        self.provider.replies = [
            (2.0, reply(tool_calls=[tool_call('echo', text='hi')])),
            (3.5, reply('all done')),
        ]
        self.run_main('go')
        requests = self.events('request')
        self.assertEqual([r['seconds'] for r in requests], [2.0, 3.5])
        self.assertEqual([r['tool_calls'] for r in requests], [1, 0])
        self.assertEqual({(r['provider'], r['model']) for r in requests}, {('fake', 'fake-model')})

    def test_retries_are_counted_and_still_shown(self):
        self.provider.retries = 2
        self.provider.replies = [(1.0, reply('done'))]
        self.run_main('go')
        self.assertEqual(self.events('request')[0]['retries'], 2)
        self.assertEqual(self.ui.retrying.call_count, 2)

    def test_tool_calls_are_timed_and_errors_flagged(self):
        self.provider.replies = [
            (1.0, reply(tool_calls=[tool_call('echo', text='hi'), tool_call('broken')])),
            (1.0, reply('done')),
        ]
        self.run_main('go')
        tools = self.events('tool')
        self.assertEqual([(t['name'], t['seconds'], t['error']) for t in tools],
                         [('echo', 1.0, False), ('broken', 0.0, True)])
        self.assertEqual(self.events('task_end')[0]['tool_errors'], 1)

    def test_failed_task_records_the_error_type(self):
        self.provider.replies = [RuntimeError('API down')]
        self.run_main('go')
        end = self.events('task_end')[0]
        self.assertEqual((end['status'], end['error']), ('failed', 'RuntimeError'))

    def test_rate_command_labels_the_last_task(self):
        self.provider.replies = [(1.0, reply('done'))]
        self.run_main('go', '/rate bad missed the edge case')
        rating = self.events('rating')[0]
        self.assertEqual((rating['task'], rating['value'], rating['note']),
                         (1, 'bad', 'missed the edge case'))
        self.ui.info.assert_any_call('Rated the last task bad.')

    def test_rate_command_needs_good_or_bad(self):
        self.run_main('/rate great')
        self.ui.info.assert_any_call('Usage: /rate good|bad [note]')

    def test_rate_command_before_any_task(self):
        self.run_main('/rate good')
        self.ui.info.assert_any_call("There's no finished task to rate yet.")
        self.assertIsNone(self.log.path)


if __name__ == '__main__':
    unittest.main()
