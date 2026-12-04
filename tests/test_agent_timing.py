# Tests that agent.py feeds response and task timings into the chat log.
# Run from the project root: python -m unittest
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import chatlog


class FakeClock:
    # shared by agent.py and chatlog.py so both see the same time
    def __init__(self, now=100.0):
        self.now = now

    def perf_counter(self):
        return self.now


class FakeProvider:
    name = 'fake'
    model = 'fake-model'

    def __init__(self, clock):
        self.clock = clock
        self.replies = []  # (seconds the model takes, reply) or an exception to raise

    def new_conversation(self):
        return []

    def user_message(self, text):
        return {'role': 'user', 'content': text}

    def call(self, messages, reminder, on_retry=None):
        item = self.replies.pop(0)
        if isinstance(item, BaseException):
            raise item
        seconds, reply = item
        self.clock.now += seconds
        return reply

    def tool_results(self, results):
        return [{'role': 'tool', 'id': id_, 'content': result} for id_, result, _ in results]


# agent.py builds a real API client when it imports llm, so give it a fake llm module
_fake_llm = types.ModuleType('llm')
_fake_llm.provider = None
with mock.patch.dict(sys.modules, {'llm': _fake_llm}):
    import agent


def reply(text='', tool_calls=()):
    return types.SimpleNamespace(
        message={'role': 'assistant', 'content': text},
        text=text,
        tool_calls=list(tool_calls),
        usage={'prompt_tokens': 1, 'completion_tokens': 1, 'cached_tokens': 0},
        refused=False,
        truncated=False,
    )


def tool_call(name, **args):
    return types.SimpleNamespace(id='call-1', name=name, arguments=json.dumps(args))


class AgentTimingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.clock = FakeClock()
        self.provider = FakeProvider(self.clock)
        self.ui = mock.MagicMock()  # also keeps the test output quiet
        self.log = chatlog.ChatLog()

        def slow_echo(text):
            self.clock.now += 1.0  # the tool itself takes a second
            return text

        for patch in (
            mock.patch.object(chatlog, 'CHAT_DIR', Path(tmp.name)),
            mock.patch.object(chatlog, 'time', self.clock),
            mock.patch.object(agent, 'time', self.clock),
            mock.patch.object(agent, 'chatlog', self.log),
            mock.patch.object(agent, 'provider', self.provider),
            mock.patch.object(agent, 'ui', self.ui),
            mock.patch.object(agent, 'reminder', lambda: {'content': ''}),
            mock.patch.dict(agent.TOOLS, {'echo': slow_echo}),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def text(self):
        return self.log.path.read_text(encoding='utf-8')

    def run_main(self, *inputs):
        self.ui.read_input.side_effect = [*inputs, EOFError()]
        agent.main()

    def test_run_turn_logs_the_time_of_every_response(self):
        self.provider.replies = [
            (2.0, reply(tool_calls=[tool_call('echo', text='hi')])),
            (3.5, reply('all done')),
        ]
        totals = {'requests': 0, 'prompt_tokens': 0, 'completion_tokens': 0, 'cached_tokens': 0}
        self.log.user('go')
        agent.run_turn([], totals)
        self.assertIn('> tool calls generated in 2.0s', self.text())
        self.assertRegex(self.text(), r'## dcode \([^)]*, 3\.5s\)\n\nall done')
        self.assertEqual(totals['requests'], 2)

    def test_completed_task_time_includes_model_and_tool_time(self):
        self.provider.replies = [
            (2.0, reply(tool_calls=[tool_call('echo', text='hi')])),
            (3.5, reply('all done')),
        ]
        self.run_main('go')
        # 2.0s + 3.5s generating, plus 1.0s running the tool
        self.assertIn('*Task completed in 6.5s: 2 responses (5.5s generating), 1 tool call*', self.text())

    def test_failed_task_is_logged_as_failed(self):
        self.provider.replies = [RuntimeError('API down')]
        self.run_main('go')
        self.assertIn('*Task failed in 0.0s: 0 responses (0.0s generating), 0 tool calls*', self.text())
        self.ui.error.assert_called_once()

    def test_interrupted_task_is_logged_as_interrupted(self):
        self.provider.replies = [(1.0, reply(tool_calls=[tool_call('echo', text='hi')])), KeyboardInterrupt()]
        self.run_main('go')
        self.assertIn('*Task interrupted in 2.0s: 1 response (1.0s generating), 1 tool call*', self.text())

    def test_every_task_in_a_session_gets_its_own_summary(self):
        self.provider.replies = [(1.0, reply('one')), (4.0, reply('two'))]
        self.run_main('first', 'second')
        self.assertIn('*Task completed in 1.0s: 1 response (1.0s generating), 0 tool calls*', self.text())
        self.assertIn('*Task completed in 4.0s: 1 response (4.0s generating), 0 tool calls*', self.text())

    def test_slash_commands_are_not_timed_as_tasks(self):
        self.run_main('/usage', '/help')
        self.assertIsNone(self.log.path)


if __name__ == '__main__':
    unittest.main()
