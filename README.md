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
  - **[Chat history](docs/session-stats.md#chat-history)**: every session is saved as a Markdown file in
    `chat-history/`, and kept out of git.
  - **[Timings](docs/session-stats.md#timings)**: each reply in the chat history shows how long the model took
    to generate it, and each task ends with a summary of its total time.
  - **[Session stats](docs/session-stats.md#session-stats)**: every request, tool call and task is also logged
    as JSON, and `dcode stats` turns those logs into tables of token usage, cost, task
    outcomes and reliability per session or per model. `/rate` lets you mark tasks good or
    bad, and `/usage` shows the cache hit rate.
  - **[Tests](docs/testing.md#tests)**: unit tests for the chat history, the timings and the session
    stats, using a fake model and a fake clock.
  - **[A `dcode` command](#the-dcode-command)**: the code is now a Python package in
    `dcode/`, installed with a `dcode` command, so you can start dcode in any folder by
    typing `dcode`, and see your stats with `dcode stats`.
  - **[Easier setup](#setup)**: a `.env.example` to copy, and setup steps for Windows,
    macOS and Linux.

You can look back at any session, see where the time and tokens went, measure how well
the agent is doing, and use dcode on any project on your machine.

## What it does

1. Loads settings from a `.env` file and finds the available skills.
2. Asks you for a prompt in the terminal.
3. Sends the conversation to the model set in `MODEL`, through OpenRouter or directly to
   Anthropic (see [Calling the model](docs/architecture.md#calling-the-model)), along with the system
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
   [Chat history](docs/session-stats.md#chat-history)), and the same events with their numbers to a `.jsonl`
   file next to it (see [Session stats](docs/session-stats.md#session-stats)).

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
and `uv.lock`. This also installs dcode itself into `.venv`, in editable mode, so your
changes to the code take effect without reinstalling:

```bash
uv sync
```

Or with pip:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt -e .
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
| `MAX_RETRIES` | Both | Optional. How many times to retry a failed API request (see [Retries](docs/architecture.md#retries)). Defaults to `5` |

`.env` is already listed in `.gitignore`, so your API key won't be committed.

### The dcode command

Setup puts a `dcode` command in `.venv`, so `uv run dcode` (or `dcode`, with the virtual
environment active) works from the dcode folder. To type `dcode` in **any** folder
without activating anything, install it as a uv tool from the dcode folder:

```bash
uv tool install --editable .
```

This puts `dcode` in uv's tool folder (`~/.local/bin`, or `%USERPROFILE%\.local\bin` on
Windows). `--editable` keeps it pointing at your clone, so edits and `git pull` take
effect straight away. If `dcode` isn't found in a new terminal, run `uv tool update-shell`
once, then open another terminal.

Run `uv tool install --editable . --force` again only when the dependencies in
`pyproject.toml` change, and `uv tool uninstall dcode-harness` to remove it.

Wherever you start it, dcode reads the `.env` in the cloned folder (so you set your key
once) and saves its [chat history](docs/session-stats.md#chat-history) there too. If you move the folder,
install it again.

## Usage

Start dcode in the folder you want it to work on. With the [dcode command](#the-dcode-command):

```bash
cd path/to/your-project
dcode
```

Or run `uv run dcode` (or `python -m dcode`, with the virtual environment active) from
the dcode folder, which makes the dcode folder itself the one it works on. That folder is where its `bash` and `read_file`
tools run, and where project [skills](docs/tools-and-skills.md#skills) are loaded from (`.agents/skills`).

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
  [Chat history](docs/session-stats.md#chat-history)).

| Command | What it does |
|---|---|
| `/help` | List commands |
| `/clear` | Start a new conversation and a new chat history file |
| `/usage` | Show token totals and the cache hit rate for the session |
| `/rate good\|bad [note]` | Rate the last task, for [session stats](docs/session-stats.md#rating-tasks) |
| `/exit` | Quit (Ctrl+D also works) |

Press **Ctrl+C** while the agent is working to stop that turn. The interrupted turn is
removed from the history so the next request stays valid, and the chat history marks
the task as `interrupted`.

## Documentation

The details are in [docs/](docs):

| Page | What's in it |
|---|---|
| [Architecture](docs/architecture.md) | The project layout, and how dcode calls the model, retries, sends the `<env>` reminder and runs the agent loop |
| [Tools and skills](docs/tools-and-skills.md) | The four tools, how skills are found and loaded, and the ego-browser tool |
| [Chat history and session stats](docs/session-stats.md) | The Markdown chat history and its timings, the JSON event log, `/rate` and `dcode stats` |
| [Tests](docs/testing.md) | What the tests cover and how to run them |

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
  waiting can help (see [Retries](docs/architecture.md#retries)).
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
  - [x] Log every request, tool call and task as JSON, and summarise them with `dcode stats`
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
