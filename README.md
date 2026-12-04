# Coding Agent Harness: Step 4, chat history, session stats and a `dcode` command

This is a project to build a coding agent harness from scratch, one step at a time.

- **Step 1** sent a single prompt to a language model through
  [OpenRouter](https://openrouter.ai/) and printed the reply.
- **Step 2** gave the model tools it can call, ran those tools on your machine, sent the
  results back, and kept looping until the model gave a final answer. It also added the
  terminal UI and kept the conversation going across prompts.
- **Step 3** added skills, a `browser` tool that drives a real Chromium browser, Anthropic
  as a second provider, retries with backoff, and a reminder of the time and git branch
  sent with each request.
- **Step 4** (this stage) adds:
  - **[Chat history](#chat-history)**: every session is saved as a Markdown file in
    `chat-history/`, and kept out of git.
  - **[Timings](#timings)**: each reply in the chat history shows how long the model took
    to generate it, and each task ends with a summary of its total time.
  - **[Session stats](#session-stats)**: every request, tool call and task is also logged
    as JSON, and `stats.py` turns those logs into tables of token usage, cost, task
    outcomes and reliability per session or per model. `/rate` lets you mark tasks good or
    bad, and `/usage` shows the cache hit rate.
  - **[Tests](#tests)**: unit tests for the chat history, the timings and the session
    stats, using a fake model and a fake clock.
  - **[A `dcode` command](#the-dcode-command)**: a small launcher, so you can start dcode
    in any folder by typing `dcode`.
  - **[Easier setup](#setup)**: a `.env.example` to copy, and setup steps for Windows,
    macOS and Linux.

You can look back at any session, see where the time and tokens went, measure how well
the agent is doing, and use dcode on any project on your machine.

## What it does

1. Loads settings from a `.env` file and finds the available skills.
2. Asks you for a prompt in the terminal.
3. Sends the conversation to the model set in `MODEL`, through OpenRouter or directly to
   Anthropic (see [Calling the model](#calling-the-model)), along with the system
   prompt, the schemas of the available tools and a short `<env>` reminder. Rate limits
   and server errors are retried.
4. If the model asks for one or more tool calls, the harness:
   - runs each tool with the arguments the model chose,
   - prints the tool name, its arguments and its output,
   - appends the results to the conversation in the provider's format,
   - and calls the model again.
5. When the model replies without asking for a tool, the harness prints the answer and
   that request's token usage, then waits for your next prompt.
6. All along, it writes your prompts, its replies (with how long each took), a note of each
   tool call and a summary of each task to a Markdown file in `chat-history/` (see
   [Chat history](#chat-history)), and the same events with their numbers to a `.jsonl`
   file next to it (see [Session stats](#session-stats)).

## Tools

Four tools are defined in [tools.py](tools.py):

| Tool | Arguments | What it does |
|---|---|---|
| `bash` | `command` | Runs a shell command and returns its stdout and stderr |
| `read_file` | `path` | Reads a file (as UTF-8) and returns its contents |
| `read_skill` | `name` | Returns the full `SKILL.md` of a skill (see [Skills](#skills)) |
| `browser` | `script` | Runs a JavaScript script in [ego-browser](#browser-ego-browser) and returns its output |

Each tool has two parts:

- A **Python function** that does the work (`bash`, `read_file`, `read_skill`, `browser`).
- A **JSON schema** in `TOOL_SCHEMAS` that tells the model the tool's name, what it
  does and which arguments it takes.

The `TOOLS` dictionary maps each tool name to its function, so the loop can look up
whichever tool the model asks for by name.

## Skills

A skill is a folder with a `SKILL.md` file that starts with YAML frontmatter:

```markdown
---
name: git-commit
description: Use when the user asks to commit changes. Covers checking what
  changed, staging the right files and writing the commit message.
---

# Committing changes

1. Run `git status` and `git diff` to see what changed.
...
```

[skills.py](skills.py) looks for skills in two places when the harness starts:

| Folder | Scope |
|---|---|
| `./.agents/skills/<name>/SKILL.md` | The folder you start dcode in (see [Usage](#usage)) |
| `~/.agents/skills/<name>/SKILL.md` | Every project on your machine |

If both folders have a skill with the same name, the project one wins. Files with
missing or malformed frontmatter are skipped.

Skills use **progressive disclosure**:

1. Only each skill's `name` and `description` go into the system prompt, so having many
   skills costs few tokens.
2. When a task matches a description, the model calls `read_skill` with that name and
   gets the full instructions back as a tool result.
3. The model then follows those instructions using its other tools.

This repo ships one example, [.agents/skills/git-commit](.agents/skills/git-commit/SKILL.md),
which teaches the agent this repo's commit style. To add your own, create a new folder
under `.agents/skills/` with a `SKILL.md`, then restart the harness.

To see which skills are found, run:

```bash
python skills.py
```

## Browser (ego-browser)

The `browser` tool lets the agent drive a real Chromium browser through
[ego lite](https://lite.ego.app/)'s `ego-browser` CLI. It's optional: without
`ego-browser` on your `PATH`, the tool just returns an error to the model.

How it fits together:

1. The ego-browser skill (installed by ego lite in `~/.agents/skills/ego-browser`) shows
   up in the system prompt like any other skill.
2. Before its first browser task, the model runs `ego-browser skill` with `bash` to read
   the usage guide for the installed version.
3. It then writes JavaScript against ego-browser's API (`taskSpace()`, `page.goto()`,
   `page.snapshot()`, `page.click()`, ...) and sends it to the `browser` tool.

The tool runs `ego-browser nodejs` and passes the script on **stdin**, not through a
shell. On Windows, `bash` goes through cmd.exe, which has no heredoc and breaks
multi-line `-e` arguments, so stdin is the one form that works the same everywhere.
Each script times out after 180 seconds (`BROWSER_TIMEOUT` in [tools.py](tools.py)).

Things to know:

- Every call is a new Node process. Browser tabs and task spaces persist between calls,
  but JavaScript variables do not, so the model reuses its task space by id.
- The script doesn't run in your working directory and doesn't see your environment
  variables. Use absolute paths.
- Tool results are text only, so the model reads pages with `page.snapshot()`.
  Screenshots don't reach it yet.
- ego lite uses your real browser profile, including sites you're signed in to, and the
  harness doesn't ask before running a script. Watch what it does.
- On OpenRouter, raise `MAX_TOKENS` to around `4096` so long scripts aren't cut off
  (the default there is `1000`). The Anthropic default of `16000` is enough.

## Chat history

[chatlog.py](chatlog.py) saves every session as a Markdown file in `chat-history/`, named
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
| **Response time** | From sending a request to the model until its reply arrives, including any [retries](#retries) | In the reply's heading, e.g. `## dcode (2026-12-04 15:00:23, 1.2s)`. A reply that only asks for tools has no text, so it gets its own line: `> tool calls generated in 0.3s` |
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

How it's wired up in [agent.py](agent.py):

1. `chatlog.user()` logs your message and starts the task's clock.
2. `run_turn()` times each `provider.call()` and passes the reply and its time to
   `chatlog.agent()`. Each tool call goes to `chatlog.tool()`, which counts it.
3. When the turn is over, `main()` calls `chatlog.task_end()` with `completed`,
   `interrupted` or `failed`, which writes the summary line.

## Session stats

The Markdown chat history is for reading a session back. To measure token usage and how
well the agent is doing across sessions, [chatlog.py](chatlog.py) also writes every event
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

### The stats script

[stats.py](stats.py) reads every `.jsonl` file in `chat-history/` and prints three tables:

```bash
python stats.py               # one row per session
python stats.py --by model    # one row per model, e.g. to compare two models
python stats.py --last 10     # only the 10 most recent sessions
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
| `est. cost` | Estimated from `PRICES` in [stats.py](stats.py). A `*` means some requests used a model with no price there |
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

## Tests

The tests are in [tests/](tests) and use Python's built-in `unittest`, so there's nothing
extra to install. From the project folder, with the virtual environment active:

```bash
python -m unittest    # or: uv run python -m unittest
```

| File | What it covers |
|---|---|
| [tests/test_chatlog.py](tests/test_chatlog.py) | The chat history on its own: time formats, reply headings, task summaries, failed and interrupted tasks, `/clear`, and that a failed write never raises |
| [tests/test_agent_timing.py](tests/test_agent_timing.py) | The real `run_turn()` and `main()` from [agent.py](agent.py): every response and task is timed and labelled correctly, and slash commands aren't timed |
| [tests/test_session_events.py](tests/test_session_events.py) | The `.jsonl` events: what each one records, task numbering, ratings, and that the agent logs usage, retries, tool errors, failures and `/rate` correctly |
| [tests/test_stats.py](tests/test_stats.py) | [stats.py](stats.py): cost estimates, percentiles, the summary numbers, grouping by session or model, and reading the log files |
| [tests/test_ui_usage.py](tests/test_ui_usage.py) | The cache hit rate in the `/usage` table |

They need no API key and no network connection:

- A **fake provider** stands in for the model and returns scripted replies.
- A **fake clock** replaces `time.perf_counter()`. The fake model and tools move it
  forward, so the expected times are exact and the tests never actually wait.
- **Temporary folders** hold the chat logs, so your real `chat-history/` isn't touched.

[llm.py](llm.py) creates a real API client as soon as it's imported, so the agent tests
swap in a fake `llm` module before importing [agent.py](agent.py).

## Project layout

| File | Purpose |
|---|---|
| [agent.py](agent.py) | Entry point. Reads your prompt, runs the agent loop and times each response and task |
| [llm.py](llm.py) | System prompt, retries, and the OpenRouter and Anthropic providers |
| [context.py](context.py) | The `<env>` reminder (time, git branch) sent with each request |
| [tools.py](tools.py) | Tool functions, their schemas and the `TOOLS` lookup table |
| [skills.py](skills.py) | Finds `SKILL.md` files, builds the skills list for the system prompt, and implements `read_skill` |
| [.agents/skills/](.agents/skills) | Project skills |
| [ui.py](ui.py) | Terminal UI: prompt, spinner, tool panels, Markdown replies, usage (built on `rich` and `prompt_toolkit`) |
| [chatlog.py](chatlog.py) | Saves each session to `chat-history/`, with response and task [timings](#timings), and logs its [events](#session-stats) as JSON |
| [stats.py](stats.py) | Summarises the JSON logs into tables of token usage, cost, task outcomes and reliability (see [Session stats](#session-stats)) |
| [tests/](tests) | Unit tests for the chat history, the timings and the session stats (see [Tests](#tests)) |
| [.env.example](.env.example) | Template for your `.env` settings |
| `chat-history/` | Your saved sessions (`.md`) and their events (`.jsonl`). Ignored by git, except an empty `.gitkeep` |

## Requirements

- Python 3.13 or newer (see `pyproject.toml`)
- An API key for one of the two providers:
  - [OpenRouter](https://openrouter.ai/keys), for many models (including free ones) through
    one OpenAI-compatible API, or
  - [Anthropic](https://platform.claude.com/), to call Claude models directly. API usage
    needs credits in the Anthropic Console; a Claude.ai subscription doesn't include them.

## Setup

Clone this stage and go into its folder:

```bash
git clone -b stage-04 --single-branch https://github.com/durva7px/Dcode.git dcode
cd dcode
```

Install the dependencies with [uv](https://docs.astral.sh/uv/), which uses `pyproject.toml`
and `uv.lock`:

```bash
uv sync
```

Or with pip:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Copy the example settings file to `.env`:

```bash
copy .env.example .env    # Windows Command Prompt
cp .env.example .env      # macOS, Linux, Git Bash or PowerShell
```

Then open `.env` and fill in one provider. For OpenRouter:

```env
PROVIDER=openrouter
BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_API_KEY=your-key-here
MODEL=openai/gpt-4o-mini
```

Or for Anthropic:

```env
PROVIDER=anthropic
ANTHROPIC_API_KEY=your-key-here
MODEL=claude-opus-5-5
```

| Variable | Used by | Description |
|---|---|---|
| `PROVIDER` | Both | `openrouter` or `anthropic`. Defaults to `openrouter` |
| `MODEL` | Both | The model ID. OpenRouter: any ID from [its model list](https://openrouter.ai/models) that supports tool calling (required). Anthropic: e.g. `claude-opus-5-5`, `claude-sonnet-5-5` or `claude-haiku-5-5`; defaults to `claude-opus-5-5` |
| `BASE_URL` | OpenRouter | The OpenAI-compatible API endpoint: `https://openrouter.ai/api/v1` |
| `OPENROUTER_API_KEY` | OpenRouter | Your OpenRouter API key |
| `ANTHROPIC_API_KEY` | Anthropic | Your Anthropic API key |
| `EFFORT` | Anthropic | Optional. How hard Claude thinks: `low`, `medium`, `high`, `xhigh` or `max`. Unset uses the model's default |
| `MAX_TOKENS` | Both | Optional. Maximum length of each reply in tokens. Defaults to `1000` for OpenRouter and `16000` for Anthropic, where thinking counts towards it |
| `MAX_RETRIES` | Both | Optional. How many times to retry a failed API request (see [Retries](#retries)). Defaults to `5` |

`.env` is already listed in `.gitignore`, so your API key won't be committed.

### The dcode command

Optional, but handy: a `dcode` command lets you open a terminal in any project and type
`dcode` to work on it. It's a tiny launcher script in a folder on your `PATH` that runs
`agent.py` with the Python in dcode's own `.venv`, so there's nothing to activate.

**Windows**

1. Create the folder `%USERPROFILE%\.local\bin` (for example `C:\Users\you\.local\bin`).
2. In it, create a file named `dcode.cmd` with these two lines. Replace `C:\path\to\dcode`
   with the folder you cloned into, and keep the quotes so paths with spaces work:

   ```bat
   @echo off
   "C:\path\to\dcode\.venv\Scripts\python.exe" "C:\path\to\dcode\agent.py" %*
   ```

3. Add the folder to your user `PATH`. In PowerShell:

   ```powershell
   $bin = "$env:USERPROFILE\.local\bin"
   $path = [Environment]::GetEnvironmentVariable("Path", "User")
   if (($path -split ";") -notcontains $bin) {
       [Environment]::SetEnvironmentVariable("Path", "$path;$bin", "User")
   }
   ```

   Or add it by hand: search Windows for **Edit environment variables for your account**,
   select `Path`, click **Edit**, then **New**. Don't use `setx PATH ...`: it cuts long
   paths off at 1024 characters.

4. Open a **new** terminal (open ones don't see the change) and check with `where dcode`.

**macOS and Linux**

1. Create the launcher. Replace `/path/to/dcode` with the folder you cloned into:

   ```bash
   mkdir -p ~/.local/bin
   cat > ~/.local/bin/dcode <<'EOF'
   #!/bin/sh
   exec "/path/to/dcode/.venv/bin/python" "/path/to/dcode/agent.py" "$@"
   EOF
   chmod +x ~/.local/bin/dcode
   ```

2. Make sure `~/.local/bin` is on your `PATH`. Many Linux systems include it already. If
   `which dcode` finds nothing in a new terminal, add this line to `~/.zshrc` (macOS) or
   `~/.bashrc` (Linux), then open a new terminal:

   ```bash
   export PATH="$HOME/.local/bin:$PATH"
   ```

Wherever you start it, dcode reads the `.env` in its own folder (so you set your key
once) and saves its [chat history](#chat-history) there too. If you move the dcode folder,
update the paths in the launcher.

## Usage

Start dcode in the folder you want it to work on. With the [dcode command](#the-dcode-command):

```bash
cd path/to/your-project
dcode
```

Or run `python agent.py` (or `uv run agent.py`) from the dcode folder, which makes the
dcode folder itself the one it works on. That folder is where its `bash` and `read_file`
tools run, and where project [skills](#skills) are loaded from (`.agents/skills`).

This opens an interactive session:

- **Banner** showing the model, the provider and the working directory.
- **Prompt** with history (saved to `~/.dcode_history`), autosuggest from past prompts,
  and tab completion for slash commands.
- **Spinner** while the model is thinking, and a `↻` line for each retry.
- **Tool calls** shown as a badge per tool (`$ bash`, `▤ read_file`, `✦ read_skill`,
  `◎ browser`) with its arguments, and the output in a panel (long output is cut to 12
  lines on screen; the model still gets all of it). Tool errors show in red.
- **Replies** rendered as Markdown, followed by that request's token usage.
- **Follow-ups**: the conversation carries on until you `/clear` or quit.
- **Chat history**: everything is saved to `chat-history/` as you go (see
  [Chat history](#chat-history)).

| Command | What it does |
|---|---|
| `/help` | List commands |
| `/clear` | Start a new conversation and a new chat history file |
| `/usage` | Show token totals and the cache hit rate for the session |
| `/rate good\|bad [note]` | Rate the last task, for [session stats](#rating-tasks) |
| `/exit` | Quit (Ctrl+D also works) |

Press **Ctrl+C** while the agent is working to stop that turn. The interrupted turn is
removed from the history so the next request stays valid, and the chat history marks
the task as `interrupted`.

## How it works

### Calling the model

[llm.py](llm.py) has two **providers**, picked by `PROVIDER` in `.env`. They speak
different API formats, so each one owns the format of its messages, and the agent loop
only talks to them through the same five methods:

| Method | What it does |
|---|---|
| `new_conversation()` | An empty history (OpenRouter puts the system prompt in it) |
| `user_message(text)` | Your prompt as a history entry |
| `call(messages, reminder, on_retry)` | Sends the history and returns a `Reply` |
| `tool_results(results)` | Turns `(id, output, is_error)` tuples into history entries |
| `.model` / `.name` | Shown in the banner |

A `Reply` looks the same from either provider: `message` (appended to the history
as-is), `text`, `tool_calls` (each with `id`, `name` and JSON `arguments`), `usage`,
`truncated` (hit `MAX_TOKENS`) and `refused` (the model declined).

How the two differ:

| | `OpenRouterProvider` | `AnthropicProvider` |
|---|---|---|
| SDK and API | `openai`, Chat Completions | `anthropic`, Messages API |
| System prompt | First message in the history | Separate `system` parameter |
| Tool schemas | `TOOL_SCHEMAS` as written | Converted to `name` / `description` / `input_schema` |
| Model's tool calls | `message.tool_calls` | `tool_use` blocks in the reply's content |
| Tool results | One `role: "tool"` message per result | All results in one `user` message as `tool_result` blocks |
| `<env>` reminder | Sent at the end of each request, then dropped | Added to the latest user message and kept (see below) |
| Prompt caching | Whatever the model does automatically | Turned on with `cache_control` |

`usage` has the same four counts for both:

- `prompt_tokens`: tokens in the input (system prompt, history and tool results)
- `completion_tokens`: tokens in the model's reply
- `reasoning_tokens`: tokens spent on internal reasoning, when the model reports them
- `cached_tokens`: input tokens served from the prompt cache, when reported

#### Why Anthropic keeps the reminder

Current Claude models think before they answer, and their thinking blocks come back in
each reply. The harness must send those blocks back unchanged, and the API checks that
the history they were written after hasn't been edited since. A reminder that is sent
once and then dropped counts as an edit, so the Anthropic provider keeps each one in
the history instead. The history only ever grows, which also keeps it cacheable.

#### Refusals and fallbacks

On `claude-opus-5-5`, `claude-opus-5`, `claude-sonnet-5-5` and `claude-fable-5-1`, the
Anthropic provider turns on **server-side fallbacks** (`fallbacks="default"`). If the
model declines a request on safety grounds, the API reruns it on another model in the
same call instead of just stopping. If the whole chain declines, dcode says so. To turn
it off, empty `FALLBACK_MODELS` in [llm.py](llm.py).

### Retries

Some API errors go away if you wait: rate limits (`429`, common on `:free` models),
server errors (`5xx`), timeouts and dropped connections. `with_retries()` in
[llm.py](llm.py) catches these from either SDK and tries again, up to `MAX_RETRIES` times:

- If the server sends a `retry-after` header, it waits that long (capped at `MAX_WAIT`).
- Otherwise it backs off exponentially: 2s, 4s, 8s, then `MAX_WAIT` (8s) for each
  later try.
- Each wait is shown in the terminal, e.g. `↻ 429 from the API, retrying in 4s (2/5)`.
- Ctrl+C during a wait stops the turn as usual.

Other errors are not retried, because waiting won't fix them: a bad API key (`401`),
running out of credits (`402`) or a malformed request (`400`). Those are shown straight
away.

Both SDKs have their own short built-in retries. They're turned off
(`max_retries=0` on each client) so the two don't stack.

### The environment reminder

`reminder()` in [context.py](context.py) builds a small block that goes with every
request:

```
<env>
time: 2026-10-28 17:30
git branch: stage-04
</env>
```

It goes at the **end** of what's sent, not in the system prompt, because it changes on
every request. Everything in front of it stays the same, so providers can serve that
prefix from their prompt cache. How each provider attaches it is in
[Calling the model](#calling-the-model).

[context.py](context.py) also starts tracking file reads: each time `read_file` runs,
`note_read()` records the file's modification time in `SEEN`. Nothing uses `SEEN` yet;
it's groundwork for telling the model when a file it read earlier has changed on disk.

### The agent loop

[agent.py](agent.py) keeps a `messages` list that starts with
`provider.new_conversation()` and your prompt, then repeats:

1. Call `provider.call()` with the whole `messages` list and the `<env>` reminder from
   [context.py](context.py).
2. Append `reply.message` to `messages`, so the model's tool calls (and, for Claude, its
   thinking) stay in the history.
3. If the reply has no tool calls, stop.
4. Otherwise run each tool call: parse the JSON arguments and run
   `TOOLS[name](**args)`. Each result is an `(id, output, is_error)` tuple. The id
   links the result to the call that asked for it, and the API rejects the next request
   if a tool call has no matching result.
5. Append `provider.tool_results(results)` to `messages` and go back to step 1.

If a reply was cut off at `MAX_TOKENS` in the middle of a tool call, its arguments may
be incomplete. The loop doesn't run those calls, but still answers each one with an
error so the history stays valid.

Because the full history is sent on every turn, the model sees everything it has
already run and read, and can decide what to do next.

## Current limitations

- **No turn limit.** The loop runs until the model stops asking for tools. A model that
  keeps calling tools will keep the loop going and keep using tokens.
- **Commands run without confirmation.** `bash` runs whatever the model asks for with
  `shell=True`, including commands that change or delete files. Only use it in a folder
  you're happy for it to touch.
- **No command timeout for `bash`.** (`browser` has one.) A command that never exits, or
  waits for input, hangs the harness.
- **The browser acts without asking.** It uses your real, signed-in browser profile.
- **Text-only tool results.** Screenshots and images don't reach the model.
- **The history keeps growing.** Every request resends the whole conversation, so long
  sessions get slower and more expensive. Use `/clear` between unrelated tasks.
- **Skills are found once, at startup.** Restart the harness after adding a skill.
- **Tool errors aren't retried.** Tool errors (missing file, bad JSON arguments, unknown
  tool) are sent back to the model to deal with. API errors are retried only when
  waiting can help (see [Retries](#retries)).
- **Chat histories are never cleaned up.** `chat-history/` grows with every session.
  Delete old files by hand (both the `.md` and the `.jsonl`).
- **Costs are estimates.** They depend on the prices in `PRICES`, which you keep up to
  date, and they count cache writes as normal input.
- **Success needs your ratings.** Nothing checks whether an answer was right unless you
  `/rate` it.
- **Two conversations in the same second share a file.** Files are named to the second,
  so a `/clear` followed by a message in the same second adds to the previous file.
- **Timings are only in the chat history.** The terminal doesn't show them yet.

## Roadmap

Done:

- Step 1
  - [x] Send a prompt to a model through OpenRouter and report token usage
- Step 2
  - [x] Pass tool schemas to the API and handle tool calls in the response
  - [x] Run the requested tools and send their output back to the model
  - [x] Loop until the model gives a final answer
  - [x] Catch tool errors so they go back to the model instead of crashing the harness
  - [x] Keep the conversation going across prompts
  - [x] Polished terminal UI (`rich` + `prompt_toolkit`)
- Step 3
  - [x] Load skills from `SKILL.md` files on demand
  - [x] Drive a real browser with ego-browser
  - [x] Retry rate limits and server errors with backoff
  - [x] Call Anthropic directly as a second provider
  - [x] Send the time and git branch with each request
- Step 4
  - [x] Save each session to a Markdown chat history, kept out of git
  - [x] Time each response and each task
  - [x] Log every request, tool call and task as JSON, and summarise them with `stats.py`
  - [x] Rate tasks with `/rate`, and show the cache hit rate in `/usage`
  - [x] Unit tests with a fake model and a fake clock
  - [x] A `dcode` command to start dcode in any folder
  - [x] A `.env.example` and setup steps for Windows, macOS and Linux

Next:

- [ ] Add a turn limit to the loop
- [ ] Ask for confirmation before running commands that could change or delete files
- [ ] Add a timeout to `bash`
- [ ] Trim or summarize old history when it grows large
- [ ] Return images (such as browser screenshots) to the model
- [ ] Show the timings in the terminal, not just the chat history
- [ ] Save tool output in the chat history too, so runs can be fully debugged
