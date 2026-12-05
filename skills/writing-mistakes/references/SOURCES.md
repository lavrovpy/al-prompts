# Sources

Where the person's messages come from, and how to keep everything else out of the corpus. Reached from [phase 2](../SKILL.md#phase-2-corpus).

## Built in

| Source | What `corpus.py` reads | What it leaves out |
|---|---|---|
| Claude Code | `~/.claude/projects/*/*.jsonl`, records of type `user` | tool results, meta and compaction records, subagent transcripts |
| Codex | `~/.codex/sessions` and `archived_sessions`, user `input_text` | sessions started as subagents |
| Cursor | `~/.cursor/projects/*/agent-transcripts` | — |
| T3 Code | `~/.t3/userdata/statev2.sqlite` and the older `state.sqlite` | messages an agent created, subagent threads |
| Antigravity CLI | `~/.gemini/antigravity-cli/history.jsonl` | slash commands |

Two stores cannot be read: the Antigravity desktop app keeps conversations in a binary format, and chats in the Claude and ChatGPT apps are not on the disk. Name them in `notes.md` when the person uses them.

## Another harness

Find where the harness keeps its sessions (a dot-directory in the home folder, or the app's folder under `~/Library/Application Support`), and write one JSON line per message the user sent:

```json
{"source": "aider", "ts": "2026-10-01T10:00:00Z", "text": "…", "thread": "<session id>", "project": "<working directory>"}
```

Leave out tool results, compaction summaries and the user turns of subagent sessions. When the store marks a message as created by an agent, keep the row and add `"by_agent": true`: the same text is then also dropped where another harness recorded it as a user message. Pass the file with `--extra <file>`, once per harness.

## Filters

A harness delivers some text in the user's turn that the user never wrote. `corpus.py` knows the common cases; the rest shows up in `sample.txt` and goes into `<work>/filters.json`:

```json
{
  "skip_prefixes": ["run the nightly skill", "ci failed:"],
  "wrappers": ["<my_hook_context>.*?</my_hook_context>"],
  "skip_regex": ["^## (Task|Brief)\\b"]
}
```

- `skip_prefixes` drops a message that starts with the text, in any case. Use it for hook feedback, scheduled prompts and messages relayed from other tools.
- `wrappers` are regular expressions removed from inside a message; what is left stays. Use them for context a harness attaches around the person's words.
- `skip_regex` drops a message that matches anywhere. Use it for briefs with a fixed structure.

Text written by a machine usually gives itself away: it opens with a tag or a bracketed label, addresses "you" with a role ("You are a reviewer…"), carries headings and numbered constraints, or repeats word for word across many sessions. A long, tidy message is not proof: people dictate long messages too, and the `dictated` mark in the sample header settles those.

## Dictation

A dictation app that keeps a history holds two versions of each message: what the person said, and the rewritten text it pasted. The corpus uses both. The pasted text tells which messages were spoken, so the typed stream holds only what the person typed. The raw speech becomes the spoken stream, where the mistakes the app later hides are still visible.

- **Wispr Flow** is read from `~/Library/Application Support/Wispr Flow/flow.sqlite`, read-only.
- **Another app:** write one JSON line per dictation and pass the file with `--dictations <file>`:
  ```json
  {"ts": "2026-10-01T10:00:00Z", "app": "com.apple.Terminal", "spoken": "raw transcript", "pasted": "text as pasted", "lang": "en"}
  ```
- **No history:** every message is marked `unknown` and joins one stream. Say in the report that its rate mixes typed and dictated text, and that `typos.tsv` may hold recognition errors.

Only dictations made into agent apps, editors and terminals are read; `corpus.py` prints the other apps it saw with counts and reads nothing from them. `--no-dictation` skips the history altogether.
