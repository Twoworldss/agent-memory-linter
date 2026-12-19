# agent-memory-linter

A structure linter for the plain-markdown memory folder an LLM agent keeps about you.

Agent memory is usually a pile of `.md` files that an agent writes and later reads back.
Nobody lints that pile. This does: it checks **structure only**, never facts, and it ships
with 106 test cases that build throwaway memory trees and assert what the linter reports.

```
python check_notes.py path/to/notes
python check_notes.py path/to/notes --strict
python test_check_notes.py            # 106 cases, exits 1 if the linter misbehaves
```

## What it checks

1. **Broken local links** — a markdown link pointing at a file that does not exist, or
   escaping the notes tree. Links inside fenced code, inline code and HTML comments are
   ignored; `[a](x.md "title")` is parsed correctly; an unclosed ``` fence is an error,
   because everything after it then silently counts as code.
2. **Memory cards** — dated notes with frontmatter (`type`, `date`, `topic`, `status`):
   required fields present, `status` from the allowed set, ISO date, filename matches the
   `topic` field, and the card is actually listed in the folder README. Otherwise the card
   exists but is never read.
3. **Size budget** — the start file (the one loaded into every chat) has a line budget;
   oversized `.md` files are flagged. This is the cheapest way to keep context costs flat.
4. **Stale cards** — a card older than `--stale-days` still marked `status: active`.
5. **Journal headings** — every entry heading in the chat journal must be `YYYY-MM-DD`, so
   the journal stays greppable by date. Section titles and headings inside code blocks are
   not entries.
6. **Paths in backticks** — `` `notes/logs/x.log` `` should point at something that exists.
   Reported as a warning, not an error: a journal entry legitimately mentions files that
   existed when it was written. Only tokens that really look like paths are checked
   (separator + known extension), so `YYYY-MM-DD`, `PLAN`, `notes/*.md`, URLs and paths
   inside a quoted foreign repository (`backend/db/graph.py`) are left alone.
7. **Start-file coverage** — a `.md` file sitting at the top of the tree should be named in
   the start file, otherwise nobody finds it. This catches the most common memory failure:
   the note exists, was written correctly, and is never read again.

## What it deliberately does NOT check

- Whether a fact is true. Only a machine that reads the source can tell.
- Whether an external URL still opens.
- Whether a path written in prose without backticks exists.

Structure is the part a script can settle; correctness of memory content is not, and a
linter that guesses at facts goes stale and gets ignored.

## Adapting to your layout

Nothing is hardcoded to one folder scheme:

```
python check_notes.py ./my-memory --start MEMORY.md --journal LOG.md \
    --card-dir lessons:lesson --max-start-lines 60 --workspace-top memory,projects
```

Defaults: `index.md`, `overall.md`, `bitter_lessons:bitter_lesson`, 90 start lines,
150 KiB per file, 120 stale days.

## Exit codes

`0` clean · `1` findings (warnings count too with `--strict`) · `2` bad arguments.

## Why this exists

Checked on a real memory tree in daily use: 100 files, 0 structural errors, and the two
newest checks still found 3 dead paths and 10 top-level notes that no index mentioned —
notes that were written, never linked, and therefore never read.

## Origin

The idea (lint an agent's own memory instead of trusting it) comes from
[`Rai220/crew_template`](https://github.com/Rai220/crew_template) `scripts/check_memory.py`.
That repo publishes no license file, so this is a rewrite for a different layout with a much
broader rule set and a test suite, not a copy of its code.

## Files

- `check_notes.py` — the linter, stdlib only, Python 3.11+.
- `test_check_notes.py` — 106 cases on temporary trees; run it before editing the linter.
  Five of them assume a Windows filesystem (backslash as a separator, names that ignore
  case, `C:\Windows\...` paths) and skip themselves on Linux and macOS, where 101 run.

MIT — see `LICENSE`.
