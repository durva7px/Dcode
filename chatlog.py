# Save every dcode session as a Markdown file in dcode-harness/chat-history.
# Each task (one user message plus everything the agent does for it) is timed:
# every model response gets the time it took to generate, and the task ends
# with a summary line of its total time.
#
# Next to each .md file, a .jsonl file gets one JSON object per line for every
# event (task_start, request, tool, task_end, rating). The Markdown is for reading
# a session back; the JSONL is for numbers, and stats.py summarises it.
import json
import time
from datetime import datetime
from pathlib import Path

CHAT_DIR = Path(__file__).resolve().parent / 'chat-history'
MAX_ARG_CHARS = 500
TOKEN_KEYS = ('prompt_tokens', 'completion_tokens', 'cached_tokens')


def _now():
    return datetime.now().isoformat(sep=' ', timespec='seconds')


def _duration(seconds):
    if seconds < 60:
        return f'{seconds:.1f}s'
    minutes, seconds = divmod(round(seconds), 60)
    return f'{minutes}m {seconds:02d}s'


def _plural(n, word):
    return str(n) + ' ' + word + ('' if n == 1 else 's')


class ChatLog:
    def __init__(self):
        self.path = None  # created lazily on the first message
        self.task = None  # timing for the task in progress
        self.task_number = 0  # tasks started in this session
        self.last_task = None  # number of the last task that ended, for /rate

    def new_session(self):
        self.path = None
        self.task = None
        self.task_number = 0
        self.last_task = None

    def _open(self):
        # create the session's file on first use; raises OSError if that fails
        if self.path is None:
            CHAT_DIR.mkdir(parents=True, exist_ok=True)
            started = _now()
            name = started.replace(':', '-').replace(' ', '_')
            self.path = CHAT_DIR / (name + '.md')
            self.path.write_text('# dcode session - ' + started + '\n\n', encoding='utf-8')

    def _write(self, text):
        try:
            self._open()
            with self.path.open('a', encoding='utf-8') as f:
                f.write(text)
        except OSError:
            pass  # logging must never break the agent

    def _event(self, kind, **fields):
        # one line of JSON in the session's .jsonl file
        try:
            self._open()
            event = {'type': kind, 'time': _now(), 'session': self.path.stem}
            if self.task is not None:
                event['task'] = self.task_number
            event.update(fields)
            with self.path.with_suffix('.jsonl').open('a', encoding='utf-8') as f:
                f.write(json.dumps(event) + '\n')
        except OSError:
            pass  # logging must never break the agent

    def user(self, text):
        # a user message starts a new task
        self.task_number += 1
        self.task = {'start': time.perf_counter(), 'responses': 0, 'model_time': 0.0, 'tools': 0,
                     'tool_errors': 0, **{key: 0 for key in TOKEN_KEYS}}
        self._write('## You (' + _now() + ')\n\n' + text + '\n\n')
        self._event('task_start', prompt_chars=len(text))

    def agent(self, text, seconds=None):
        # seconds: how long the model took to generate this response
        if seconds is not None and self.task is not None:
            self.task['responses'] += 1
            self.task['model_time'] += seconds
        if text:
            took = '' if seconds is None else ', ' + _duration(seconds)
            self._write('## dcode (' + _now() + took + ')\n\n' + text + '\n\n')
        elif seconds is not None:
            # a reply with only tool calls has no text, but its time still counts
            self._write('> tool calls generated in ' + _duration(seconds) + '\n\n')

    def request(self, provider, model, usage, seconds, retries=0, truncated=False,
                refused=False, tool_calls=0):
        # one model request: its token usage and how it went (JSONL only)
        tokens = {key: usage.get(key) or 0 for key in TOKEN_KEYS}
        if self.task is not None:
            for key, value in tokens.items():
                self.task[key] += value
        self._event(
            'request', provider=provider, model=model, **tokens,
            reasoning_tokens=usage.get('reasoning_tokens'), seconds=round(seconds, 3),
            retries=retries, truncated=truncated, refused=refused, tool_calls=tool_calls,
        )

    def tool(self, name, args):
        if self.task is not None:
            self.task['tools'] += 1
        arg_text = str(args)
        if len(arg_text) > MAX_ARG_CHARS:
            arg_text = arg_text[:MAX_ARG_CHARS] + ' ...'
        self._write('> tool `' + name + '`: ' + arg_text + '\n\n')

    def tool_result(self, name, seconds, error, output):
        # how a tool call went (JSONL only); the call itself is logged by tool()
        if error and self.task is not None:
            self.task['tool_errors'] += 1
        self._event('tool', name=name, seconds=round(seconds, 3), error=error,
                    output_chars=len(output or ''))

    def task_end(self, status='completed', error=None):
        # status: completed, interrupted or failed; error: what made it fail
        task = self.task
        if task is None:
            return
        total = time.perf_counter() - task['start']
        self._write(
            '*Task ' + status + ' in ' + _duration(total) + ': '
            + _plural(task['responses'], 'response')
            + ' (' + _duration(task['model_time']) + ' generating), '
            + _plural(task['tools'], 'tool call') + '*\n\n'
        )
        fields = {'error': error} if error else {}
        self._event(
            'task_end', status=status, seconds=round(total, 3), responses=task['responses'],
            model_seconds=round(task['model_time'], 3), tool_calls=task['tools'],
            tool_errors=task['tool_errors'], **{key: task[key] for key in TOKEN_KEYS}, **fields,
        )
        self.task = None
        self.last_task = self.task_number

    def rate(self, value, note=''):
        # rate the last finished task, e.g. good or bad; False if there is none yet
        if self.last_task is None:
            return False
        self._write('*Rated ' + value + (': ' + note if note else '') + '*\n\n')
        self._event('rating', task=self.last_task, value=value, note=note)
        return True


log = ChatLog()
