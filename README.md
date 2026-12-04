# dcode: build a coding agent harness from scratch

dcode is a terminal coding agent built one stage at a time. Each stage adds one idea on
top of the last, from a single API call to an agent that runs tools in a loop, loads
skills, drives a browser and talks to more than one model provider.

Every stage lives on its own branch with its own code and README, so you can read,
run and compare them separately. This `main` branch always holds the code of the
**latest stage** (currently [stage 4](#stage-4-chat-history-timings-and-a-dcode-command)),
with this overview as its README.

<p align="center">
  <img src="assets/dcode-demo.gif" alt="dcode demo: starting dcode, asking who it is, and asking when context.py was last used" width="900" />
</p>

<details>
<summary>More screenshots</summary>

<img width="1917" height="556" alt="dcode screenshot" src="https://github.com/user-attachments/assets/b191579b-0892-49c4-b45a-0d6ece08bf74" />
<img width="1907" height="956" alt="dcode screenshot" src="https://github.com/user-attachments/assets/1bde3f61-7e4a-4caa-b116-eea3841a50ae" />
<img width="1900" height="370" alt="dcode screenshot" src="https://github.com/user-attachments/assets/31ff01f4-6c2a-4843-8e44-b19d10a19724" />

</details>

## Stages

| Stage | Branch | What it adds | README |
|---|---|---|---|
| 1 | [`stage-01`](https://github.com/durva7px/Dcode/tree/stage-01) | One prompt to a model through OpenRouter, with token usage | [Stage 1 README](https://github.com/durva7px/Dcode/blob/stage-01/README.md) |
| 2 | [`stage-02`](https://github.com/durva7px/Dcode/tree/stage-02) | Tools, the agent loop, and an interactive terminal UI | [Stage 2 README](https://github.com/durva7px/Dcode/blob/stage-02/README.md) |
| 3 | [`stage-03`](https://github.com/durva7px/Dcode/tree/stage-03) | Skills, a browser tool, Anthropic as a second provider, retries | [Stage 3 README](https://github.com/durva7px/Dcode/blob/stage-03/README.md) |
| 4 | [`stage-04`](https://github.com/durva7px/Dcode/tree/stage-04) | Chat history, response and task timings, tests, a `dcode` command | [Stage 4 README](https://github.com/durva7px/Dcode/blob/stage-04/README.md) |

### Stage 1: a basic chat call

A single script ([llm.py](https://github.com/durva7px/Dcode/blob/stage-01/llm.py)) that
sends one prompt to a model through [OpenRouter](https://openrouter.ai/), prints the
reply and reports the tokens used. There's no loop yet: one request, then it exits.

You'll learn: the Chat Completions request format, system prompts, and reading token
usage (including reasoning and cached tokens).

### Stage 2: tool calls and an agent loop

The model gets two tools, `bash` and `read_file`. The harness runs whatever tools the
model asks for, sends the results back and keeps looping until the model answers. The
conversation carries on across prompts in an interactive terminal UI built on `rich`
and `prompt_toolkit`, with `/help`, `/clear`, `/usage` and `/exit`.

You'll learn: tool schemas, `tool_calls` and `tool_call_id`, the agent loop, sending
tool errors back to the model, and keeping the history valid when a turn is interrupted.

### Stage 3: skills, a browser and a second provider

- **Skills**: reusable instructions in `SKILL.md` files. Only their names and
  descriptions go into the system prompt; the model loads the full text with a
  `read_skill` tool when a task needs it.
- **Browser**: a `browser` tool that drives a real Chromium browser through
  [ego-browser](https://lite.ego.app/).
- **Anthropic provider**: call Claude directly with your own Anthropic key, or keep using
  any model on OpenRouter. Picked with `PROVIDER` in `.env`.
- **Retries**: rate limits and server errors are retried with backoff.
- **Environment reminder**: the current time and git branch are sent with each request.

You'll learn: progressive disclosure, hiding two different API formats behind one
interface, prompt caching, and why an agent's history should only ever grow.

### Stage 4: chat history, timings and a `dcode` command

- **Chat history**: every session is saved as a Markdown file in `chat-history/`, named
  by the time it started. Each file holds your messages, dcode's replies and a one-line
  note of every tool call (tool output isn't saved). `/clear` starts a new file, and
  everything in `chat-history/` is ignored by git, so your chats are never committed.
- **Timings**: each reply in the chat history shows how long the model took to generate
  it, and each task (one of your messages plus all the work dcode does for it) ends with
  a summary line: total time, responses, time spent generating and tool calls. Failed
  and interrupted tasks are marked as such.
- **Tests**: `python -m unittest` runs unit tests for the chat history and the timings,
  with a fake model and a fake clock. No API key or extra packages needed.
- **A `dcode` command**: start dcode in any folder by typing `dcode` (see
  [Use dcode from any folder](#use-dcode-from-any-folder)).
- **Easier setup**: a `.env.example` to copy, and setup steps for Windows, macOS and Linux.

You'll learn: logging an agent without letting the log break it, measuring where an
agent's time goes, testing an agent loop with a fake model and a fake clock, and turning
a Python script into a command you can run from anywhere.

## Getting a stage

**Clone just one stage:**

```bash
git clone -b stage-02 --single-branch https://github.com/durva7px/Dcode.git dcode-stage-02
```

**Clone everything and switch between stages:**

```bash
git clone https://github.com/durva7px/Dcode.git
cd Dcode
git switch stage-01
```

**See what a stage changed** compared with the one before it:

```bash
git diff origin/stage-01 origin/stage-02 -- . ":!README.md"
```

or on GitHub, for example
[stage-02...stage-03](https://github.com/durva7px/Dcode/compare/stage-02...stage-03).

Each stage's README has its own requirements, setup and usage, so follow the README on
the branch you're on.

## Setup

### 1. Requirements

- [Python 3.13 or newer](https://www.python.org/downloads/) and [Git](https://git-scm.com/)
- An API key from [OpenRouter](https://openrouter.ai/keys) or [Anthropic](https://console.anthropic.com/)
- Optional: [uv](https://docs.astral.sh/uv/), a faster way to install the dependencies
- Optional: [ego-browser](https://lite.ego.app/), only needed for the `browser` tool. Everything else
  works without it.

### 2. Clone and install

```bash
git clone https://github.com/durva7px/Dcode.git
cd Dcode
```

Then install the dependencies into a virtual environment in `.venv`, either with uv:

```bash
uv sync
```

or with plain Python:

```bash
python -m venv .venv

# activate it: Windows
.venv\Scripts\activate
# activate it: macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Add your API key

Copy the example settings file to `.env`:

```bash
copy .env.example .env    # Windows Command Prompt
cp .env.example .env      # macOS, Linux, Git Bash or PowerShell
```

Then open `.env` and fill in one provider. For [OpenRouter](https://openrouter.ai/) (any model):

```env
PROVIDER=openrouter
BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_API_KEY=your-key-here
MODEL=openai/gpt-4o-mini
```

or for [Anthropic](https://www.anthropic.com/api) (Claude, called directly):

```env
PROVIDER=anthropic
ANTHROPIC_API_KEY=your-key-here
MODEL=claude-opus-5-5
```

`.env` is ignored by git, so your key is never committed. [.env.example](.env.example) also
lists the optional settings (`EFFORT`, `MAX_TOKENS`, `MAX_RETRIES`). For more on each
provider, see the [Stage 4 README](https://github.com/durva7px/Dcode/blob/stage-04/README.md#setup).

### 4. Run it

With the virtual environment active:

```bash
python agent.py    # or: uv run agent.py
```

Type a request at the prompt. `/help` lists the commands: `/usage` shows token usage,
`/clear` starts a new conversation and `/exit` quits. Your sessions are saved in
`chat-history/` (see [stage 4](#stage-4-chat-history-timings-and-a-dcode-command)).

dcode works on the folder you start it from: that's where its `bash` and `read_file` tools
run. Started as above, that's the dcode folder itself. To point it at your own projects,
set up the [`dcode` command](#use-dcode-from-any-folder).

### 5. Run the tests (optional)

```bash
python -m unittest
```

The tests use a fake model and a fake clock, so they need no API key, make no API calls
and finish in under a second.

## Use dcode from any folder

Once it's set up, you can open a terminal in any project and type `dcode` to work on it:

```bash
cd path/to/your-project
dcode
```

The `dcode` command is a tiny launcher script in a folder on your `PATH`. It runs
`agent.py` with the Python in dcode's own `.venv`, so you don't have to activate anything.
Finish the [Setup](#setup) steps first.

### Windows

1. Create the folder `%USERPROFILE%\.local\bin` (for example `C:\Users\you\.local\bin`).
2. In it, create a file named `dcode.cmd` with these two lines. Replace `C:\path\to\Dcode`
   with the folder you cloned the repo into, and keep the quotes so paths with spaces work:

   ```bat
   @echo off
   "C:\path\to\Dcode\.venv\Scripts\python.exe" "C:\path\to\Dcode\agent.py" %*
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

### macOS and Linux

1. Create the launcher. Replace `/path/to/Dcode` with the folder you cloned the repo into:

   ```bash
   mkdir -p ~/.local/bin
   cat > ~/.local/bin/dcode <<'EOF'
   #!/bin/sh
   exec "/path/to/Dcode/.venv/bin/python" "/path/to/Dcode/agent.py" "$@"
   EOF
   chmod +x ~/.local/bin/dcode
   ```

2. Make sure `~/.local/bin` is on your `PATH`. Many Linux systems include it already. If
   `which dcode` finds nothing in a new terminal, add this line to `~/.zshrc` (macOS) or
   `~/.bashrc` (Linux), then open a new terminal:

   ```bash
   export PATH="$HOME/.local/bin:$PATH"
   ```

### Good to know

- **One `.env` for everything**: dcode reads the `.env` in its own folder, wherever you
  start it, so you set your key once.
- **Chat history** is always saved in dcode's own `chat-history/` folder, never in your project.
- **Skills** load from `.agents/skills` in the folder you start dcode in, and from
  `~/.agents/skills` in your home folder.
- **Prompt history** (the up arrow) is kept in `~/.dcode_history` and shared by all projects.
- **Updating**: run `git pull` in the dcode folder, then `uv sync` or
  `pip install -r requirements.txt` if the dependencies changed. The launcher keeps working.
- **Moved the dcode folder?** Update the paths in the launcher.

## How the branches work

- Each `stage-NN` branch is a finished stage. Its README documents that stage only.
- `main` has the same code as the latest stage, but its own README: this overview.
- When a new stage is ready, it's merged into `main`. The stage's code comes across;
  its README doesn't (see below).

### Adding a new stage (for maintainers)

1. Branch the new stage from the latest one, build it and write its README:

   ```bash
   git switch -c stage-05 stage-04
   ```

2. Merge it into `main` **locally**:

   ```bash
   git switch main
   git merge stage-05
   ```

3. Add the new stage to the [Stages](#stages) table and sections above, and update
   "currently stage N" in the intro.

`main` keeps its own README through [.gitattributes](.gitattributes), which marks
`README.md` with `merge=ours`. For that to work, each clone needs this setting once:

```bash
git config merge.ours.driver true
```

Two things to know:

- Merge on your machine, not with a GitHub pull request. GitHub doesn't run custom merge
  drivers, so a pull request would show a README conflict instead.
- Without the setting, git merges `README.md` like any other file, which usually means a
  conflict. If a merge ever brings a stage's README into `main`, restore this one with
  `git checkout HEAD~1 -- README.md` and commit.
