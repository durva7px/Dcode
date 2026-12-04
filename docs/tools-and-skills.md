# Tools and skills

## Tools

Four tools are defined in [tools.py](../dcode/tools.py):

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

[skills.py](../dcode/skills.py) looks for skills in two places when the harness starts:

| Folder | Scope |
|---|---|
| `./.agents/skills/<name>/SKILL.md` | The folder you start dcode in (see [Usage](../README.md#usage)) |
| `~/.agents/skills/<name>/SKILL.md` | Every project on your machine |

If both folders have a skill with the same name, the project one wins. Files with
missing or malformed frontmatter are skipped.

Skills use **progressive disclosure**:

1. Only each skill's `name` and `description` go into the system prompt, so having many
   skills costs few tokens.
2. When a task matches a description, the model calls `read_skill` with that name and
   gets the full instructions back as a tool result.
3. The model then follows those instructions using its other tools.

This repo ships one example, [.agents/skills/git-commit](../.agents/skills/git-commit/SKILL.md),
which teaches the agent this repo's commit style. To add your own, create a new folder
under `.agents/skills/` with a `SKILL.md`, then restart the harness.

To see which skills are found, run:

```bash
python -m dcode.skills
```

It lists the skills dcode would load if you started it in the current folder.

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
Each script times out after 180 seconds (`BROWSER_TIMEOUT` in [tools.py](../dcode/tools.py)).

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
