# Summarise token usage and agent performance from the .jsonl session logs
# that chatlog.py writes to chat-history/.
#
#   python stats.py               one row per session
#   python stats.py --by model    one row per model
#   python stats.py --last 10     only the 10 most recent sessions
import argparse
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

from rich import box
from rich.console import Console
from rich.table import Table

CHAT_DIR = Path(__file__).resolve().parent / 'chat-history'

# USD per million tokens: (input, output, cache read). Approximate; check the
# provider's pricing page. A cache read without a price is billed at 10% of input.
# Cache writes are counted as normal input, so Anthropic costs come out slightly low.
PRICES = {
    'claude-opus-5-5': (4.00, 20.00, 0.20),
    'claude-sonnet-5-5': (2.00, 10.00, 0.20),
    'claude-haiku-5-5': (0.10, 0.50, None),
}

console = Console(highlight=False)


def load_events(chat_dir=None, last=None):
    """Every event from the .jsonl logs, oldest session first."""
    paths = sorted((chat_dir or CHAT_DIR).glob('*.jsonl'))
    if last:
        paths = paths[-last:]
    events = []
    for path in paths:
        for line in path.read_text(encoding='utf-8').splitlines():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue  # skip a line cut off by a crash
    return events


def price(model):
    """(input, output, cache read) per million tokens, or None if unknown."""
    if model and model.endswith(':free'):
        return (0.0, 0.0, 0.0)
    if model not in PRICES:
        return None
    input_price, output_price, cache_price = PRICES[model]
    return input_price, output_price, input_price * 0.1 if cache_price is None else cache_price


def request_cost(event):
    rates = price(event.get('model'))
    if rates is None:
        return None
    input_price, output_price, cache_price = rates
    cached = event.get('cached_tokens', 0)
    uncached = max(event.get('prompt_tokens', 0) - cached, 0)
    return (uncached * input_price + cached * cache_price
            + event.get('completion_tokens', 0) * output_price) / 1_000_000


def percentile(values, p):
    """Nearest-rank percentile, e.g. p=95; None for no values."""
    if not values:
        return None
    values = sorted(values)
    return values[max(math.ceil(p / 100 * len(values)) - 1, 0)]


def group_events(events, by='session'):
    """Split events into groups keyed by session or by model."""
    if by == 'session':
        groups = defaultdict(list)
        for event in events:
            groups[event.get('session', '?')].append(event)
        return dict(groups)

    # a task's model is the model of its requests
    task_model = {}
    for event in events:
        if event.get('type') == 'request':
            task_model[(event.get('session'), event.get('task'))] = event.get('model')
    groups = defaultdict(list)
    for event in events:
        model = event.get('model') or task_model.get((event.get('session'), event.get('task')))
        groups[model or '(no requests)'].append(event)
    return dict(groups)


def summarise(events):
    """The numbers for one group of events."""
    requests = [e for e in events if e.get('type') == 'request']
    tools = [e for e in events if e.get('type') == 'tool']
    tasks = [e for e in events if e.get('type') == 'task_end']
    ratings = [e for e in events if e.get('type') == 'rating']

    costs = [request_cost(e) for e in requests]
    prompt = sum(e.get('prompt_tokens', 0) for e in requests)
    cached = sum(e.get('cached_tokens', 0) for e in requests)
    # a task can be rated more than once; the last rating counts
    latest = {(e.get('session'), e.get('task')): e.get('value') for e in ratings}

    return {
        'sessions': len({e.get('session') for e in events}),
        'requests': len(requests),
        'prompt_tokens': prompt,
        'completion_tokens': sum(e.get('completion_tokens', 0) for e in requests),
        'cached_tokens': cached,
        'cache_rate': cached / prompt if prompt else None,
        'cost': sum(c for c in costs if c is not None),
        'unpriced_requests': sum(c is None for c in costs),
        'tasks': len(tasks),
        'completed': sum(e.get('status') == 'completed' for e in tasks),
        'interrupted': sum(e.get('status') == 'interrupted' for e in tasks),
        'failed': sum(e.get('status') == 'failed' for e in tasks),
        'good': sum(v == 'good' for v in latest.values()),
        'bad': sum(v == 'bad' for v in latest.values()),
        'median_task_seconds': percentile([e.get('seconds', 0) for e in tasks], 50),
        'median_requests_per_task': percentile([e.get('responses', 0) for e in tasks], 50),
        'p95_response_seconds': percentile([e.get('seconds', 0) for e in requests], 95),
        'tool_calls': len(tools),
        'tool_errors': sum(bool(e.get('error')) for e in tools),
        'retries': sum(e.get('retries', 0) for e in requests),
        'truncated': sum(bool(e.get('truncated')) for e in requests),
        'refused': sum(bool(e.get('refused')) for e in requests),
    }


def _tokens(n):
    if n >= 1_000_000:
        return f'{n / 1_000_000:.1f}M'
    return f'{n / 1000:.1f}k' if n >= 1000 else str(n)


def _pct(part, whole):
    return f'{part / whole:.0%}' if whole else '–'


def _seconds(s):
    if s is None:
        return '–'
    return f'{s:.1f}s' if s < 60 else f'{s / 60:.1f}m'


def _money(summary):
    cost = summary['cost']
    if cost == 0:
        text = '$0'
    else:
        text = f'${cost:.4f}' if cost < 0.01 else f'${cost:.2f}'
    if summary['unpriced_requests']:
        text += '*'  # some requests used a model with no price in PRICES
    return text


def _label(key, by):
    if by == 'session' and len(key) >= 16:
        return key[:10] + ' ' + key[11:16].replace('-', ':')  # 2026-12-04_16-25-23 -> 2026-12-04 16:25
    return key


def _table(title, first, columns):
    table = Table(title=title, title_justify='left', box=box.SIMPLE_HEAD, padding=(0, 1))
    table.add_column(first, no_wrap=True)
    for name in columns:
        table.add_column(name, justify='right', no_wrap=True)
    return table


def print_tables(rows, by):
    first = 'session' if by == 'session' else 'model'
    tokens = _table('Tokens and cost', first,
                    ('requests', 'input', 'output', 'cached', 'cache %', 'est. cost'))
    tasks = _table('Tasks', first,
                   ('tasks', 'outcome', 'rated good', 'median time', 'req/task'))
    reliability = _table('Reliability', first,
                         ('p95 reply', 'tool errors', 'retries', 'cut off', 'refused'))

    for label, s in rows:
        style = 'bold' if label == 'total' else None
        tokens.add_row(
            label, str(s['requests']), _tokens(s['prompt_tokens']), _tokens(s['completion_tokens']),
            _tokens(s['cached_tokens']), _pct(s['cached_tokens'], s['prompt_tokens']), _money(s),
            style=style,
        )
        rated = s['good'] + s['bad']
        median_requests = s['median_requests_per_task']
        tasks.add_row(
            label, str(s['tasks']), f"{s['completed']}/{s['interrupted']}/{s['failed']}",
            f"{s['good']}/{rated} ({_pct(s['good'], rated)})" if rated else '–',
            _seconds(s['median_task_seconds']),
            '–' if median_requests is None else str(median_requests),
            style=style,
        )
        reliability.add_row(
            label, _seconds(s['p95_response_seconds']),
            f"{s['tool_errors']}/{s['tool_calls']} ({_pct(s['tool_errors'], s['tool_calls'])})"
            if s['tool_calls'] else '–',
            str(s['retries']), str(s['truncated']), str(s['refused']),
            style=style,
        )

    for table in (tokens, tasks, reliability):
        console.print(table)
    console.print('[dim]outcome: completed/interrupted/failed. rated good: of the tasks you rated '
                  'with /rate. req/task: median model requests per task.\ncut off: replies that hit '
                  'MAX_TOKENS. refused: replies the model declined.[/]')
    if any(s['unpriced_requests'] for _, s in rows):
        console.print('[dim]* includes requests to a model with no price in PRICES (stats.py)[/]')


def main(argv=None):
    parser = argparse.ArgumentParser(description='Summarise dcode session logs.')
    parser.add_argument('--by', choices=('session', 'model'), default='session',
                        help='one row per session (default) or per model')
    parser.add_argument('--last', type=int, metavar='N', help='only the N most recent sessions')
    args = parser.parse_args(argv)

    events = load_events(last=args.last)
    if not events:
        console.print('No session logs yet. dcode writes them to chat-history/ as you use it.')
        return

    groups = group_events(events, args.by)
    rows = [(_label(key, args.by), summarise(group)) for key, group in groups.items()]
    if len(rows) > 1:
        rows.append(('total', summarise(events)))
    print_tables(rows, args.by)


if __name__ == '__main__':
    main()
