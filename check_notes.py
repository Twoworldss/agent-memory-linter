#!/usr/bin/env python3
"""Structure linter for a plain-markdown agent memory tree.

Usage: python check_notes.py [root] [--strict] [layout flags]

Layout flags (defaults in parentheses): --start index.md, --journal overall.md,
--card-dir DIR[:type] (notes/bitter_lessons:bitter_lesson), --max-start-lines 90,
--max-file-kib 150, --stale-days 120, --workspace-top notes,tools,...

Checks exactly seven things:
  1. local markdown links pointing at a missing file or escaping the tree. Links inside
     fenced code, inline code and HTML comments are ignored; a link title
     (`[a](x.md "title")`) is dropped; an unclosed ``` fence is an error, because
     everything after it then silently counts as code.
  2. memory cards in card folders: frontmatter fields present, type/status from the
     allowed set, ISO date, filename matches the `topic` field, card named in the folder
     README.
  3. size budget: start-file line count (it is loaded into every chat), oversized .md.
  4. stale dates: a card older than --stale-days still marked status=active.
  5. journal headings: every entry heading must be `YYYY-MM-DD`. Section titles and
     headings inside a code block are not entries.
  6. paths written inside backticks: a warning when the file does not exist. Only a token
     that looks like a real path (separator plus known extension) is checked, so
     `YYYY-MM-DD` and `PLAN` are left alone; patterns, URLs and paths inside a foreign
     repository (`backend/db/graph.py`) are skipped. Warning, not error, because a journal
     legitimately mentions files that existed when the entry was written.
  7. start-file coverage: a .md file at the top of the tree should be named in the start
     file, otherwise nobody finds it.

What it does NOT check: whether a fact is true, whether an external URL opens, whether a
path written in prose without backticks exists. Structure only — deliberately, so that
the linter never goes stale the way a memory-content checker does.

Exit code: 0 clean, 1 findings (warnings too with --strict), 2 bad arguments.
The whole checker is covered by test_check_notes.py (102 cases on throwaway trees); run it
before editing the checker.

The idea (linter for an agent's own memory) was taken from github.com/Rai220/crew_template
scripts/check_memory.py; that repo publishes no license file, so this is a rewrite for a
different layout with a much broader rule set, not a copy.
"""
import argparse
import datetime
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

LINK = re.compile(r"\[[^\]\n]*\]\(([^)\n]+)\)")
LINK_TARGET = re.compile(r'(\S+)\s+(?:"[^"]*"|\'[^\']*\'|<[^<]*>)\s*\Z')
FM = re.compile(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|$)", re.S)
CARD_DIRS = {"bitter_lessons": "bitter_lesson"}
CARD_REQUIRED = ["type", "date", "topic", "status"]
CARD_STATUS = {"active", "resolved", "superseded"}
START_FILE = "index.md"
MAX_START_LINES = 90
JOURNAL_FILE = "overall.md"
JOURNAL_HEADING = re.compile(r"^#{1,3}\s+(\S+)")
MAX_FILE_KIB = 150
STALE_DAYS = 120
ISO = re.compile(r"\d{4}-\d{2}-\d{2}")
TODAY = datetime.date.today()


def note_text(path: Path) -> str:
    """Read a note as UTF-8, dropping any leading BOM and decoding CRLF like LF."""
    return path.read_text(encoding="utf-8-sig", errors="replace").lstrip("\ufeff")


def fence_count(text: str) -> int:
    """Number of code fences: only a ``` at the start of a line is a fence, so the same
    characters mentioned in prose do not count."""
    return sum(1 for line in text.splitlines() if line.lstrip().startswith("```"))


def strip_fences_keep_lines(text: str) -> str:
    """Blank out fenced code blocks but keep one newline per removed line, so a caller that
    reports line numbers still reports the real ones. Only a ``` at the start of a line opens
    a fence: the same characters inside inline code are prose, not a fence."""
    out, inside = [], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            inside = not inside
            out.append("")
            continue
        out.append("" if inside else line)
    return "\n".join(out)


def local_links(path: Path, text: str):
    """Absolute targets of local markdown links; fenced code, inline code and HTML
    comments skipped, optional link title ("..." or <...>) dropped from the target."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    if fence_count(text) % 2:
        text = re.sub(r"```.*\Z", "", text, flags=re.S)  # unclosed fence: rest of file is code
    text = re.sub(r"`[^`\n]*`", "", text)
    for raw in LINK.findall(text):
        marked = LINK_TARGET.match(raw.strip())
        target = (marked.group(1) if marked else raw).strip().strip("<>")
        if target.startswith(("#", "mailto:", "tel:")):
            continue
        parsed = urlsplit(target)
        if parsed.scheme or parsed.netloc or not parsed.path:
            continue
        yield (path.parent / unquote(parsed.path)).resolve()


def check_links(root: Path, files, errors):
    for path in files:
        rel = path.relative_to(root)
        text = note_text(path)
        if fence_count(text) % 2:
            errors.append(f"{rel}: unclosed code fence: ``` opens without a closing ```")
        for target in local_links(path, text):
            if root not in target.parents and target != root:
                errors.append(f"{rel}: link leaves the notes tree -> {target}")
            elif not target.exists():
                errors.append(f"{rel}: broken link -> {target.relative_to(root)}")


def read_frontmatter(path: Path, root: Path, errors):
    text = note_text(path)
    match = FM.match(text)
    if not match:
        errors.append(f"{path.relative_to(root)}: missing frontmatter")
        return None
    meta, dup = {}, False
    for line in match.group(1).splitlines():
        key, sep, value = line.partition(":")
        if not sep:
            continue
        key = key.strip()
        dup = dup or key in meta
        meta[key] = value.strip().strip('"')
    if dup:
        errors.append(f"{path.relative_to(root)}: duplicate frontmatter field")
    return meta


def check_cards(root: Path, errors, warnings):
    for folder, card_type in CARD_DIRS.items():
        base = root / folder
        if not base.is_dir():
            errors.append(f"{folder}/: card folder missing")
            continue
        index = base / "README.md"
        if not index.is_file():
            errors.append(f"{folder}/README.md: index missing")
            continue
        indexed = set(local_links(index, note_text(index)))
        for card in sorted(base.rglob("*.md")):
            if card.name in ("README.md", "TEMPLATE.md"):
                continue
            rel = card.relative_to(root)
            if card.resolve() not in indexed:
                errors.append(f"{rel}: card not listed in {folder}/README.md")
            meta = read_frontmatter(card, root, errors)
            if meta is None:
                continue
            missing = [k for k in CARD_REQUIRED if not meta.get(k)]
            if missing:
                errors.append(f"{rel}: empty/missing frontmatter {', '.join(missing)}")
            if meta.get("type") and meta["type"] != card_type:
                errors.append(f"{rel}: type '{meta['type']}' must be '{card_type}'")
            if meta.get("status") and meta["status"] not in CARD_STATUS:
                errors.append(f"{rel}: status '{meta['status']}' must be one of {sorted(CARD_STATUS)}")
            if meta.get("topic") and meta["topic"] != card.stem:
                errors.append(f"{rel}: topic '{meta['topic']}' != filename '{card.stem}'")
            date = None
            if meta.get("date"):
                if ISO.fullmatch(meta["date"]):
                    try:
                        date = datetime.date.fromisoformat(meta["date"])
                    except ValueError:
                        errors.append(f"{rel}: date '{meta['date']}' is not a real calendar date")
                else:
                    errors.append(f"{rel}: date '{meta['date']}' is not YYYY-MM-DD")
            if date and meta.get("status") == "active" and (TODAY - date).days > STALE_DAYS:
                age = (TODAY - date).days
                warnings.append(f"{rel}: active card from {date} is {age} days old; re-verify")


def check_journal(root: Path, errors, warnings):
    journal = root / JOURNAL_FILE
    if not journal.is_file():
        errors.append(f"{JOURNAL_FILE}: journal missing")
        return
    in_fence = False
    for no, line in enumerate(note_text(journal).splitlines(), 1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence  # a heading inside an example block is not an entry
            continue
        if in_fence:
            continue
        match = JOURNAL_HEADING.match(line)
        if not match:
            continue
        head = match.group(1).strip(":")
        if ISO.fullmatch(head) or re.fullmatch(r"\d{1,2}[.)]", head):
            continue  # a dated entry, or a numbered section
        if re.search(r"\d", head):
            errors.append(f"{JOURNAL_FILE}:{no}: entry heading '{head}' is not YYYY-MM-DD")
        # a heading without digits is a section title, not an entry
    if journal.stat().st_size > MAX_FILE_KIB * 1024:
        warnings.append(f"{JOURNAL_FILE}: {journal.stat().st_size // 1024} KiB; split old entries to notes/archive")


def check_sizes(root: Path, files, errors, warnings):
    start = root / START_FILE
    if not start.is_file():
        errors.append(f"{START_FILE}: start map missing")
        return
    lines = len(note_text(start).splitlines())
    if lines > MAX_START_LINES:
        warnings.append(f"{START_FILE}: {lines} lines > {MAX_START_LINES}; move details to notes/projects")
    for path in files:
        if path.name == JOURNAL_FILE:
            continue  # sized once, by check_journal
        kib = path.stat().st_size // 1024
        if kib > MAX_FILE_KIB:
            warnings.append(f"{path.relative_to(root)}: {kib} KiB > {MAX_FILE_KIB}")


CODE_SPAN = re.compile(r"`([^`\n]+)`")
PATH_EXT = ("md", "py", "ps1", "psm1", "json", "txt", "log", "csv", "tsv", "db", "sqlite",
            "exe", "msi", "cmd", "bat", "ini", "toml", "yaml", "yml", "html", "xml")
DRIVE = re.compile(r"\A[A-Za-z]:[\\/]")
BAD_CHARS = ("*", "?", "<", ">", "|", '"', "%")


WORKSPACE_TOP = {"notes", "tools", "skills", "skills-draft", "skills-disabled", "agent",
                 ".agents", "fiction", "tests", "extracted", "downloads", "scripts", "docs"}
PLACEHOLDER = re.compile(r"YYYY|\.\.\.|…|<[A-Za-z_-]+>")


def path_candidates(token: str, root: Path):
    """Candidate resolutions for a backticked path: as written when absolute, otherwise
    under the notes root and under the workspace (the notes root parent). A relative path
    whose first folder is not a workspace folder is left alone: it belongs to a foreign
    repository quoted in a research note, not to this workspace."""
    clean = token.strip().strip(".,;:)]}'\"").lstrip("@")
    if not clean or any(ch in clean for ch in BAD_CHARS) or " " in clean:
        return []
    if "://" in clean or clean.lower().startswith(("http:", "https:", "mailto:")):
        return []
    if PLACEHOLDER.search(clean):
        return []  # `daily/YYYY-MM-DD.md` is a pattern, not a claim about a file
    if not re.search(r"[\\/]", clean):
        return []  # a bare word is not a path
    norm = clean.replace("\\", "/")
    ext = norm.rsplit("/", 1)[-1].rsplit(".", 1)[-1].lower()
    if ext not in PATH_EXT:
        return []  # `YYYY-MM-DD` and `PLAN` have no known extension
    if DRIVE.match(clean):
        return [Path(clean)]
    parts = [p for p in norm.split("/") if p and p != "."]
    if not parts or parts[0].lower() not in WORKSPACE_TOP:
        return []  # `backend/db/graph.py` is a path inside somebody else's repo
    name = Path(*parts)
    extra = [root / Path(*parts[1:])] if len(parts) > 1 else []
    return [root / name, root.parent / name] + extra


def check_backtick_paths(root: Path, files, warnings):
    """A path inside backticks is a claim that the file exists. Reported as a warning:
    notes and journal entries also record states that were true earlier, so a dead path
    is a signal to look, not proof of a mistake."""
    for path in files:
        rel = path.relative_to(root)
        text = note_text(path)
        text = strip_fences_keep_lines(text)  # examples inside code blocks are not claims
        for no, line in enumerate(text.splitlines(), 1):
            for token in CODE_SPAN.findall(line):
                cands = path_candidates(token, root)
                if cands and not any(c.exists() for c in cands):
                    warnings.append(f"{rel}:{no}: backticked path does not exist -> {token}")


def check_index_coverage(root: Path, warnings):
    start = root / START_FILE
    if not start.is_file():
        return  # absence already reported by check_sizes
    text = note_text(start).lower()
    for path in sorted(root.glob("*.md")):
        if path.name in {START_FILE, JOURNAL_FILE, "README.md"}:
            continue
        if path.name.lower() not in text and path.stem.lower() not in text:
            warnings.append(f"{path.name}: top-level note not named in {START_FILE}; nobody will find it")


def main():
    global CARD_DIRS, START_FILE, JOURNAL_FILE, MAX_START_LINES, MAX_FILE_KIB, STALE_DAYS, WORKSPACE_TOP
    parser = argparse.ArgumentParser(description="Check a markdown memory tree for structural mistakes.")
    parser.add_argument("root", nargs="?", default=".", help="notes folder to check (default: current)")
    parser.add_argument("--strict", action="store_true", help="treat warnings as errors")
    parser.add_argument("--start", default=START_FILE, help="start file loaded into every chat")
    parser.add_argument("--journal", default=JOURNAL_FILE, help="chat journal file")
    parser.add_argument("--card-dir", action="append", metavar="DIR[:TYPE]",
                        help="folder of memory cards and the card type it holds (repeatable)")
    parser.add_argument("--max-start-lines", type=int, default=MAX_START_LINES)
    parser.add_argument("--max-file-kib", type=int, default=MAX_FILE_KIB)
    parser.add_argument("--stale-days", type=int, default=STALE_DAYS)
    parser.add_argument("--workspace-top", default=",".join(sorted(WORKSPACE_TOP)),
                        help="comma separated folder names a relative backtick path may start with")
    args = parser.parse_args()
    START_FILE, JOURNAL_FILE = args.start, args.journal
    MAX_START_LINES, MAX_FILE_KIB, STALE_DAYS = args.max_start_lines, args.max_file_kib, args.stale_days
    WORKSPACE_TOP = {part.strip().lower() for part in args.workspace_top.split(",") if part.strip()}
    if args.card_dir:
        CARD_DIRS = {}
        for spec in args.card_dir:
            folder, _, card_type = spec.partition(":")
            CARD_DIRS[folder.strip().replace("\\", "/").strip("/")] = (card_type or "lesson").strip()
    root = Path(args.root).expanduser().resolve()
    if not root.is_dir():
        print(f"ERROR: not a directory: {root}")
        return 2
    files = sorted(p for p in root.rglob("*.md") if "archive" not in p.parts and "backups" not in p.parts)
    errors, warnings = [], []
    check_links(root, files, errors)
    check_cards(root, errors, warnings)
    check_journal(root, errors, warnings)
    check_sizes(root, files, errors, warnings)
    check_backtick_paths(root, files, warnings)
    check_index_coverage(root, warnings)
    for issue in errors:
        print("ERROR:", issue)
    for issue in warnings:
        print("WARNING:", issue)
    print(f"{len(errors)} errors, {len(warnings)} warnings; {len(files)} .md files scanned under {root}")
    print("Not checked: truth of facts, external URLs, paths written without backticks.")
    if errors or (args.strict and warnings):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
