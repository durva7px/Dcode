# Chat history and session stats

## Chat history

[chatlog.py](../dcode/chatlog.py) saves every session as a Markdown file in `chat-history/`, named
by the time the session started, for example `chat-history/2026-12-04_15-00-21.md`:

```markdown
# dcode session - 2026-12-04 15:00:21

## You (2026-12-04 15:00:21)

list the files here

> tool calls generated in 0.3s

> tool `bash`: {'command': 'dir'}

## dcode (2026-12-04 15:00:23, 1.2s)

Here are the files.

*Task completed in 2.1s: 2 responses (1.5s generating), 1 tool call*
```

Each file holds:

- Your messages and dcode's replies, each with the time it was written.
- One line per tool call with its arguments, cut to 500 characters (`MAX_ARG_CHARS`).
  Tool output isn't saved.
- The [timings](#timings) of every reply and task.

Things to know:

- **One file per conversation.** The file is created when you send your first message,
  so a session where you only run commands doesn't leave an empty file. `/clear` starts a
  new file.
- **Private by default.** `.gitignore` ignores everything in `chat-history/` except an
  empty `.gitkeep`, so the folder exists when you clone but your chats are never committed.
- **Always in dcode's folder.** Logs go to the `chat-history/` next to `chatlog.py`, wherever
  you start dcode.
- **Logging never breaks the agent.** If a write fails (a full disk, a locked file), the
  error is ignored and dcode carries on.

### Timings

The chat history times two things, with `time.perf_counter()`:

| What | Measured | Where it shows |
|---|---|---|
| **Response time** | From sending a request to the model until its reply arrives, including any [retries](architecture.md#retries) | In the reply's heading, e.g. `## dcode (2026-12-04 15:00:23, 1.2s)`. A reply that only asks for tools has no text, so it gets its own line: `> tool calls generated in 0.3s` |
| **Task time** | From your message until dcode has finished with it: every model call plus every tool it runs | A summary line at the end of the task |

The summary line also counts the task's responses and tool calls, and shows how much of
the total was the model generating. The rest is mostly time spent running tools:

```markdown
*Task completed in 2.1s: 2 responses (1.5s generating), 1 tool call*
```

A task ends in one of three ways, and the summary says which: `completed`, `interrupted`
(you pressed Ctrl+C) or `failed` (an error, such as a bad API key, ended the turn).
Times under a minute show tenths of a second (`4.2s`); longer ones show minutes and
seconds (`2m 05s`).

How it's wired up in [agent.py](../dcode/agent.py):

1. `chatlog.user()` logs your message and starts the task's clock.
2. `run_turn()` times each `provider.call()` and passes the reply and its time to
   `chatlog.agent()`. Each tool call goes to `chatlog.tool()`, which counts it.
3. When the turn is over, `main()` calls `chatlog.task_end()` with `completed`,
   `interrupted` or `failed`, which writes the summary line.

## Session stats

The Markdown chat history is for reading a session back. To measure token usage and how
well the agent is doing across sessions, [chatlog.py](../dcode/chatlog.py) also writes every event
as one line of JSON to a `.jsonl` file with the same name, for example
`chat-history/2026-12-04_15-00-21.jsonl`:

```json
{"type": "request", "time": "2026-12-04 15:00:23", "session": "2026-12-04_15-00-21", "task": 1, "provider": "anthropic", "model": "claude-opus-5-5", "prompt_tokens": 18450, "completion_tokens": 612, "cached_tokens": 17900, "reasoning_tokens": null, "seconds": 9.7, "retries": 1, "truncated": false, "refused": false, "tool_calls": 2}
```

Every event has `type`, `time` and `session`, plus `task` (its number in the session)
while a task is running:

| Event | Written when | Fields |
|---|---|---|
| `task_start` | You send a message | `prompt_chars` |
| `request` | A model reply arrives | `provider`, `model`, `prompt_tokens`, `completion_tokens`, `cached_tokens`, `reasoning_tokens`, `seconds`, `retries`, `truncated`, `refused`, `tool_calls` |
| `tool` | A tool call finishes | `name`, `seconds`, `error`, `output_chars` |
| `task_end` | The task is over | `status`, `seconds`, `responses`, `model_seconds`, `tool_calls`, `tool_errors`, the task's token totals, and `error` (the exception type) when it failed |
| `rating` | You run `/rate` | `task`, `value` (`good` or `bad`), `note` |

The JSONL file holds numbers and tool names, not your prompts, the replies or tool
output. Those are only in the Markdown file. Both are ignored by git.

### Rating tasks

Token counts and timings show how efficient the agent is, not whether it got the answer
right. After a task, rate it:

```
/rate good
/rate bad missed the edge case in the parser
```

The rating goes to the last task that finished. Rating a task again replaces the earlier
rating. A few dozen ratings give you a success rate per model, which is the number to
compare when you change models or prompts.

### The stats command

`dcode stats` ([stats.py](../dcode/stats.py)) reads every `.jsonl` file in `chat-history/` and
prints three tables:

```bash
dcode stats               # one row per session
dcode stats --by model    # one row per model, e.g. to compare two models
dcode stats --last 10     # only the 10 most recent sessions
```

```
Tokens and cost
  model              requests   input   output   cached   cache %   est. cost
 ─────────────────────────────────────────────────────────────────────────────
  claude-haiku-5-5          9   64.0k     2.2k    38.4k       60%     $0.0040
  claude-opus-5-5           8   60.0k     2.6k    35.2k       59%       $0.16
  total                    17  124.0k     4.8k    73.6k       59%       $0.16

Tasks
  model              tasks   outcome   rated good   median time   req/task
 ──────────────────────────────────────────────────────────────────────────
  claude-haiku-5-5       4     4/0/0    1/2 (50%)         46.5s          2
  claude-opus-5-5        4     3/1/0   2/2 (100%)         38.4s          1
  total                  8     7/1/0    3/4 (75%)         40.8s          2

Reliability
  model              p95 reply   tool errors   retries   cut off   refused
 ──────────────────────────────────────────────────────────────────────────
  claude-haiku-5-5        7.9s      0/5 (0%)         2         0         0
  claude-opus-5-5         8.5s     1/4 (25%)         4         0         0
  total                   8.5s     1/9 (11%)         6         0         0
```

| Column | Meaning |
|---|---|
| `cache %` | Share of input tokens read from the prompt cache. Higher is cheaper |
| `est. cost` | Estimated from `PRICES` in [stats.py](../dcode/stats.py). A `*` means some requests used a model with no price there |
| `outcome` | Tasks completed / interrupted / failed |
| `rated good` | Of the tasks you rated with `/rate`, how many were good |
| `median time`, `req/task` | Median task time, and median model requests per task |
| `p95 reply` | 95% of model replies arrived within this time |
| `tool errors` | Tool calls that returned an error |
| `retries`, `cut off`, `refused` | Retried API errors, replies cut off at `MAX_TOKENS`, and replies the model declined |

About the cost estimate:

- `PRICES` has the current Claude models. Add the models you use, in US dollars per
  million tokens: `(input, output, cache read)`. Models whose ID ends in `:free` cost $0.
- Cache writes are counted as normal input, so Anthropic costs come out slightly low.
  OpenRouter's Activity page and the Anthropic Console show the exact cost.

Sessions from before this was added only have a Markdown file, so they don't appear in
the stats.
