# Tests for the cache hit rate in the /usage table (ui.py).
# Run from the project root: python -m unittest
import unittest

from dcode import ui

DASH = '\u2013'


def totals(prompt_tokens, cached_tokens, requests=1):
    return {'requests': requests, 'prompt_tokens': prompt_tokens,
            'completion_tokens': 500, 'cached_tokens': cached_tokens}


def render_usage(session_totals):
    with ui.console.capture() as captured:
        ui.session_usage(session_totals)
    return captured.get()


class PercentTests(unittest.TestCase):
    def test_share_of_the_whole_with_one_decimal(self):
        self.assertEqual(ui._percent(42_000, 50_000), '84.0%')
        self.assertEqual(ui._percent(1, 3), '33.3%')
        self.assertEqual(ui._percent(50_000, 50_000), '100.0%')

    def test_nothing_cached_is_zero_percent(self):
        self.assertEqual(ui._percent(0, 1_200), '0.0%')

    def test_nothing_to_divide_by_shows_a_dash(self):
        self.assertEqual(ui._percent(0, 0), DASH)


class SessionUsageTests(unittest.TestCase):
    def test_usage_table_shows_the_cache_hit_rate(self):
        output = render_usage(totals(prompt_tokens=50_000, cached_tokens=42_000))
        self.assertIn('cache hit rate', output)
        self.assertIn('84.0%', output)

    def test_usage_before_any_request_shows_a_dash(self):
        output = render_usage(totals(prompt_tokens=0, cached_tokens=0, requests=0))
        line = next(l for l in output.splitlines() if 'cache hit rate' in l)
        self.assertIn(DASH, line)


if __name__ == '__main__':
    unittest.main()
