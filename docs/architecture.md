# Architecture

## Project layout

The code is a package in [dcode/](../dcode):

| File | Purpose |
|---|---|
| [cli.py](../dcode/cli.py) | The `dcode` command: starts a chat, or runs `dcode stats` |
| [\_\_main\_\_.py](../dcode/__main__.py) | Makes `python -m dcode` work the same as `dcode` |
| [agent.py](../dcode/agent.py) | The chat: reads your prompt, runs the agent loop and times each response and task |
| [llm.py](../dcode/llm.py) | System prompt, retries, and the OpenRouter and Anthropic providers |
| [context.py](../dcode/context.py) | The `<env>` reminder (time, git branch) sent with each request |
| [tools.py](../dcode/tools.py) | Tool functions, their schemas and the `TOOLS` lookup table |
| [skills.py](../dcode/skills.py) | Finds `SKILL.md` files, builds the skills list for the system prompt, and implements `read_skill` |
| [.agents/skills/](../.agents/skills) | Project skills |
| [ui.py](../dcode/ui.py) | Terminal UI: prompt, spinner, tool panels, Markdown replies, usage (built on `rich` and `prompt_toolkit`) |
| [chatlog.py](../dcode/chatlog.py) | Saves each session to `chat-history/`, with response and task [timings](session-stats.md#timings), and logs its [events](session-stats.md#session-stats) as JSON |
| [stats.py](../dcode/stats.py) | Summarises the JSON logs into tables of token usage, cost, task outcomes and reliability (see [Session stats](session-stats.md#session-stats)) |
| [paths.py](../dcode/paths.py) | Where dcode keeps its own files: `.env` and `chat-history/` in the cloned folder |

And in the project folder:

| File | Purpose |
|---|---|
| [pyproject.toml](../pyproject.toml) | Dependencies, and the `dcode` command (`[project.scripts]`) |
| [tests/](../tests) | Unit tests for the chat history, the timings and the session stats (see [Tests](testing.md#tests)) |
| [.env.example](../.env.example) | Template for your `.env` settings |
| `chat-history/` | Your saved sessions (`.md`) and their events (`.jsonl`). Ignored by git, except an empty `.gitkeep` |


## Calling the model

[llm.py](../dcode/llm.py) has two **providers**, picked by `PROVIDER` in `.env`. They speak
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

### Why Anthropic keeps the reminder

Current Claude models think before they answer, and their thinking blocks come back in
each reply. The harness must send those blocks back unchanged, and the API checks that
the history they were written after hasn't been edited since. A reminder that is sent
once and then dropped counts as an edit, so the Anthropic provider keeps each one in
the history instead. The history only ever grows, which also keeps it cacheable.

### Refusals and fallbacks

On `claude-opus-5-5`, `claude-opus-5`, `claude-sonnet-5-5` and `claude-fable-5-1`, the
Anthropic provider turns on **server-side fallbacks** (`fallbacks="default"`). If the
model declines a request on safety grounds, the API reruns it on another model in the
same call instead of just stopping. If the whole chain declines, dcode says so. To turn
it off, empty `FALLBACK_MODELS` in [llm.py](../dcode/llm.py).

## Retries

Some API errors go away if you wait: rate limits (`429`, common on `:free` models),
server errors (`5xx`), timeouts and dropped connections. `with_retries()` in
[llm.py](../dcode/llm.py) catches these from either SDK and tries again, up to `MAX_RETRIES` times:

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

## The environment reminder

`reminder()` in [context.py](../dcode/context.py) builds a small block that goes with every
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

[context.py](../dcode/context.py) also starts tracking file reads: each time `read_file` runs,
`note_read()` records the file's modification time in `SEEN`. Nothing uses `SEEN` yet;
it's groundwork for telling the model when a file it read earlier has changed on disk.

## The agent loop

[agent.py](../dcode/agent.py) keeps a `messages` list that starts with
`provider.new_conversation()` and your prompt, then repeats:

1. Call `provider.call()` with the whole `messages` list and the `<env>` reminder from
   [context.py](../dcode/context.py).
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
