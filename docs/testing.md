# Tests

The tests are in [tests/](../tests) and use Python's built-in `unittest`, so there's nothing
extra to install. From the project folder, with the virtual environment active:

```bash
python -m unittest    # or: uv run python -m unittest
```

| File | What it covers |
|---|---|
| [tests/test_chatlog.py](../tests/test_chatlog.py) | The chat history on its own: time formats, reply headings, task summaries, failed and interrupted tasks, `/clear`, and that a failed write never raises |
| [tests/test_agent_timing.py](../tests/test_agent_timing.py) | The real `run_turn()` and `main()` from [agent.py](../dcode/agent.py): every response and task is timed and labelled correctly, and slash commands aren't timed |
| [tests/test_session_events.py](../tests/test_session_events.py) | The `.jsonl` events: what each one records, task numbering, ratings, and that the agent logs usage, retries, tool errors, failures and `/rate` correctly |
| [tests/test_stats.py](../tests/test_stats.py) | [stats.py](../dcode/stats.py): cost estimates, percentiles, the summary numbers, grouping by session or model, and reading the log files |
| [tests/test_ui_usage.py](../tests/test_ui_usage.py) | The cache hit rate in the `/usage` table |

They need no API key and no network connection:

- A **fake provider** stands in for the model and returns scripted replies.
- A **fake clock** replaces `time.perf_counter()`. The fake model and tools move it
  forward, so the expected times are exact and the tests never actually wait.
- **Temporary folders** hold the chat logs, so your real `chat-history/` isn't touched.

Importing dcode doesn't read `.env` or create an API client; that happens when the chat
starts. So the tests import the real modules and patch `agent.provider` with the fake one.
