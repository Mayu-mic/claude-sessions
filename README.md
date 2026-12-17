# claude-sessions

[![test](https://github.com/slpwalks/claude-sessions/actions/workflows/test.yml/badge.svg)](https://github.com/slpwalks/claude-sessions/actions/workflows/test.yml)

A small CLI that lists, searches, and resumes **all** of your local Claude Code sessions, not just the most recent 50.

[日本語版 README](README.ja.md)

## Why

When this tool was written, Claude Code's `/resume` picker (`claude --resume`) showed only the latest 50 sessions. Older sessions were still on disk, but there was no way to find or reopen them from the picker.

`claude-sessions` reads Claude Code's local session files directly, so every session on disk can be listed, filtered, and resumed.

## Requirements

- Python 3.10 or later (standard library only, no packages to install)
- [fzf](https://github.com/junegunn/fzf), only for the `resume` subcommand
- Claude Code (`claude` on your `PATH`), only for `resume`

## Install

It is a single executable script.

```bash
cp claude-sessions ~/.local/bin/
chmod +x ~/.local/bin/claude-sessions
```

## Usage

### List sessions

```bash
claude-sessions list                      # latest 100 sessions
claude-sessions list --project my-app     # filter by project (substring match on the path)
claude-sessions list --after 2026-03-01   # sessions started on or after a date
claude-sessions list --limit 200          # change the number of results
```

### Search by keyword

Matches against the first prompt of each session, case-insensitively.

```bash
claude-sessions search "lambda"
```

### Resume with fzf

```bash
claude-sessions resume                    # pick any session in fzf
claude-sessions resume "worktree"         # pre-filter by keyword, then pick
claude-sessions resume --project my-app   # pre-filter by project, then pick
```

`claude -r <id>` can only open sessions that belong to the current directory's project. `resume` handles this for you: it changes into the session's original directory and then runs `claude -r` with the full session ID.

### Use in pipelines

Output is tab-separated: `date`, `short session ID`, `project name`, `first prompt` (truncated to 80 characters).

```bash
# Count sessions per project
claude-sessions list --limit 9999 | awk -F'\t' '{print $3}' | sort | uniq -c | sort -rn
```

## How it works

- **Two data sources, one list.** Session metadata in `~/.claude/usage-data/session-meta/*.json` is used first. Sessions without metadata (for example, ones created by older versions) are recovered from the transcript files in `~/.claude/projects/*/*.jsonl`. Results are merged by session ID and sorted newest first.
- **Reads as little as possible.** For transcript files, parsing stops at the first user message, so large transcripts do not slow it down.
- **Read-only.** It never writes to `~/.claude`. Corrupt or unreadable files are skipped.
- **Readable prompts.** Slash-command wrappers are unwrapped to their arguments, other XML-like tags are stripped, and whitespace is collapsed so each session fits on one line.
- **Hands off to Claude Code.** `resume` replaces its own process with `claude -r` (`os.execvp`), so the resumed session runs exactly as if you had started it yourself.

Claude Code's on-disk layout is not a public API and may change between versions. If sessions stop showing up, the paths above are the first place to check.

## Development

```bash
python -m pip install pytest
python -m pytest tests/
```

The tests build a temporary `~/.claude`-like directory, so they do not touch your real sessions. CI runs them on Python 3.10 to 3.13.

## License

[MIT](LICENSE)
