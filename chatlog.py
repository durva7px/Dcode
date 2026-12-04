# Save every dcode session as a Markdown file in dcode-harness/chat-history.
# Each task (one user message plus everything the agent does for it) is timed:
# every model response gets the time it took to generate, and the task ends
# with a summary line of its total time.
import time
from datetime import datetime
from pathlib import Path

CHAT_DIR = Path(__file__).resolve().parent / 'chat-history'
MAX_ARG_CHARS = 500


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

    def new_session(self):
        self.path = None
        self.task = None

    def _write(self, text):
        try:
            if self.path is None:
                CHAT_DIR.mkdir(parents=True, exist_ok=True)
                started = _now()
                name = started.replace(':', '-').replace(' ', '_')
                self.path = CHAT_DIR / (name + '.md')
                self.path.write_text('# dcode session - ' + started + '\n\n', encoding='utf-8')
            with self.path.open('a', encoding='utf-8') as f:
                f.write(text)
        except OSError:
            pass  # logging must never break the agent

    def user(self, text):
        # a user message starts a new task
        self.task = {'start': time.perf_counter(), 'responses': 0, 'model_time': 0.0, 'tools': 0}
        self._write('## You (' + _now() + ')\n\n' + text + '\n\n')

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

    def tool(self, name, args):
        if self.task is not None:
            self.task['tools'] += 1
        arg_text = str(args)
        if len(arg_text) > MAX_ARG_CHARS:
            arg_text = arg_text[:MAX_ARG_CHARS] + ' ...'
        self._write('> tool `' + name + '`: ' + arg_text + '\n\n')

    def task_end(self, status='completed'):
        # status: completed, interrupted or failed
        task, self.task = self.task, None
        if task is None:
            return
        total = time.perf_counter() - task['start']
        self._write(
            '*Task ' + status + ' in ' + _duration(total) + ': '
            + _plural(task['responses'], 'response')
            + ' (' + _duration(task['model_time']) + ' generating), '
            + _plural(task['tools'], 'tool call') + '*\n\n'
        )


log = ChatLog()
