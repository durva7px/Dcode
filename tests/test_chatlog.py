# Tests for the timing added to chatlog.py. Run from the project root: python -m unittest
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dcode import chatlog


class FakeClock:
    # stands in for the time module so tests control perf_counter()
    def __init__(self, now=100.0):
        self.now = now

    def perf_counter(self):
        return self.now


class DurationTests(unittest.TestCase):
    def test_under_a_minute_shows_tenths_of_a_second(self):
        self.assertEqual(chatlog._duration(0), '0.0s')
        self.assertEqual(chatlog._duration(4.2), '4.2s')
        self.assertEqual(chatlog._duration(59.9), '59.9s')

    def test_a_minute_or_more_shows_minutes_and_seconds(self):
        self.assertEqual(chatlog._duration(60), '1m 00s')
        self.assertEqual(chatlog._duration(75.4), '1m 15s')
        self.assertEqual(chatlog._duration(3599.6), '60m 00s')

    def test_plural(self):
        self.assertEqual(chatlog._plural(0, 'tool call'), '0 tool calls')
        self.assertEqual(chatlog._plural(1, 'tool call'), '1 tool call')
        self.assertEqual(chatlog._plural(2, 'response'), '2 responses')


class ChatLogTimingTests(unittest.TestCase):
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

    def text(self):
        return self.log.path.read_text(encoding='utf-8')

    def test_response_heading_includes_generation_time(self):
        self.log.user('hi')
        self.log.agent('hello', 3.4)
        self.assertRegex(self.text(), r'## dcode \(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d, 3\.4s\)\n\nhello')

    def test_response_without_time_keeps_the_old_heading(self):
        self.log.agent('hello')
        self.assertRegex(self.text(), r'## dcode \(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\)\n\nhello')

    def test_reply_with_only_tool_calls_still_logs_its_time(self):
        self.log.user('hi')
        self.log.agent('', 2.0)
        self.assertIn('> tool calls generated in 2.0s', self.text())
        self.assertNotIn('## dcode', self.text())

    def test_empty_reply_without_time_writes_nothing(self):
        self.log.agent('')
        self.assertIsNone(self.log.path)

    def test_task_summary_totals_time_responses_and_tool_calls(self):
        self.log.user('list files')
        self.log.agent('', 2.0)
        self.log.tool('bash', {'command': 'dir'})
        self.log.tool('read_file', {'path': 'a.py'})
        self.log.agent('done', 3.5)
        self.clock.now += 10
        self.log.task_end()
        self.assertIn('*Task completed in 10.0s: 2 responses (5.5s generating), 2 tool calls*', self.text())

    def test_summary_uses_singular_words(self):
        self.log.user('hi')
        self.log.tool('bash', {'command': 'dir'})
        self.log.agent('done', 1.0)
        self.clock.now += 1.5
        self.log.task_end()
        self.assertIn('*Task completed in 1.5s: 1 response (1.0s generating), 1 tool call*', self.text())

    def test_long_task_is_shown_in_minutes(self):
        self.log.user('hi')
        self.clock.now += 125
        self.log.task_end()
        self.assertIn('*Task completed in 2m 05s:', self.text())

    def test_interrupted_and_failed_tasks_are_labelled(self):
        for status in ('interrupted', 'failed'):
            with self.subTest(status=status):
                self.log.user('go')
                self.log.task_end(status)
                self.assertIn('*Task ' + status + ' in 0.0s: 0 responses (0.0s generating), 0 tool calls*', self.text())

    def test_each_task_is_counted_from_zero(self):
        self.log.user('first')
        self.log.agent('one', 4.0)
        self.log.tool('bash', {'command': 'dir'})
        self.clock.now += 5
        self.log.task_end()
        self.log.user('second')
        self.log.agent('two', 1.0)
        self.clock.now += 1
        self.log.task_end()
        self.assertIn('*Task completed in 1.0s: 1 response (1.0s generating), 0 tool calls*', self.text())

    def test_task_end_without_a_task_writes_nothing(self):
        self.log.task_end()
        self.assertIsNone(self.log.path)

    def test_a_task_is_summarised_only_once(self):
        self.log.user('hi')
        self.log.task_end()
        self.log.task_end()
        self.assertEqual(self.text().count('*Task '), 1)

    def test_new_session_drops_the_running_task(self):
        self.log.user('hi')
        old_file = self.log.path
        self.log.new_session()
        self.log.task_end()
        self.assertIsNone(self.log.path)
        self.assertNotIn('*Task', old_file.read_text(encoding='utf-8'))

    def test_tool_calls_and_responses_outside_a_task_are_still_logged(self):
        self.log.tool('bash', {'command': 'dir'})
        self.log.agent('hello', 1.0)
        self.assertIn('> tool `bash`', self.text())
        self.assertIn('hello', self.text())

    def test_logging_errors_never_reach_the_agent(self):
        blocker = self.dir / 'a-file'
        blocker.write_text('')
        # chat-history cannot be created inside a file, so every write fails
        with mock.patch.object(chatlog, 'CHAT_DIR', blocker / 'chat-history'):
            self.log.user('hi')
            self.log.agent('hello', 1.0)
            self.log.task_end()
        self.assertIsNone(self.log.path)


if __name__ == '__main__':
    unittest.main()
