r"""Assertion suite for check_notes.py — 104 cases on throwaway trees.

Run: python test_check_notes.py [--verbose]
Builds throwaway memory trees under the system temp folder, runs the checker on each, and
compares the reported issues with what the case expects. Exits 1 if any expectation fails.
Fixture folders are removed at the end.

Case = (name, files, must_contain, must_not_contain, allowed_exit_codes)
  the must/must_not lists are substrings checked case-insensitively against the ERROR: and
  WARNING: lines plus stderr; a case name containing "strict" runs the checker with --strict;
  a case name containing "layout" runs it with --start/--journal/--card-dir moved elsewhere.
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

CHECK = pathlib.Path(__file__).with_name("check_notes.py")
BASE = pathlib.Path(tempfile.gettempdir()) / "memory_linter_fixtures"
VERBOSE = "--verbose" in sys.argv
if hasattr(sys.stdout, "reconfigure"):  # non-ASCII case names on a cp1251 console
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INDEX = "# map\n[card](bitter_lessons/one.md)\n"
README = "# index\n[one](one.md)\n"
JOURNAL = "## 2026-12-19: запись\n- ок\n"


def card(_date="2026-12-01", _topic="one", _type="bitter_lesson", _status="active", **extra):
    """Card text; underscore args set the four contract fields (None drops the line),
    **extra adds free frontmatter fields."""
    fields = [("type", _type), ("date", _date), ("topic", _topic), ("status", _status)]
    lines = [f"{k}: {v}" for k, v in fields if v is not None]
    lines += [f"{k}: {v}" for k, v in extra.items()]
    return "---\n" + "\n".join(lines) + "\n---\n\nbody\n"


CARD = card()
OK = {"index.md": INDEX, "bitter_lessons/README.md": README,
      "bitter_lessons/one.md": CARD, "overall.md": JOURNAL}


def tree(**changes):
    """The clean tree with files added, replaced (str) or deleted (None)."""
    result = dict(OK)
    for key, value in changes.items():
        if value is None:
            result.pop(key, None)
        else:
            result[key] = value
    return result


LONG = "a-very-long-card-name-" * 6 + "end"

# Кейсы, которые завязаны на файловую систему Windows: обратный слэш как разделитель,
# регистронезависимые имена и абсолютные пути вида C:\Windows\... . На Linux они падают
# не потому, что линтер ошибся: там обратный слэш - обычный символ имени файла, регистр
# настоящий, а абсолютный путь не проходит проверку на «похоже на путь».
WINDOWS_ONLY = {
    "link_backslash_separator",
    "link_case_insensitive",
    "bt_path_absolute_exists",
    "bt_path_absolute_missing",
    "bt_path_absolute_strict_fails",
}

CASES = [
    # --- базовое состояние -------------------------------------------------
    ("clean_tree", OK, [], ["ERROR:", "WARNING:"], [0]),
    ("clean_tree_strict", OK, [], ["ERROR:", "WARNING:"], [0]),
    # --- ссылки ------------------------------------------------------------
    ("link_broken", tree(**{"index.md": INDEX + "[нет](nope.md)\n"}),
     ["index.md: broken link -> nope.md"], [], [1]),
    ("link_anchor_ok", tree(**{"index.md": INDEX + "[раздел](bitter_lessons/one.md#sec)\n"}),
     [], ["broken link"], [0]),
    ("link_pure_anchor_mailto_http",
     tree(**{"index.md": "[a](#top) [m](mailto:a@b.c) [t](tel:+7) [w](https://example.com/x.md) "
                         "[f](ftp://h/x.md) [d](data:text/plain,x)\n"}),
     [], ["broken", "leaves"], [0]),
    ("link_with_title", tree(**{"index.md": INDEX + '[т](bitter_lessons/one.md "подпись")\n'}),
     [], ["broken link"], [0]),
    ("link_angle_brackets_and_spaces",
     tree(**{"index.md": '[a](<bitter_lessons/one.md>)\n[b](bitter_lessons/two words.md)\n',
             "bitter_lessons/README.md": README + "[two](two words.md)\n",
             "bitter_lessons/two words.md": card(_topic="two words")}),
     [], ["broken link"], [0]),
    ("link_percent_encoded",
     tree(**{"index.md": "[a](bitter_lessons/two%20words.md)\n",
             "bitter_lessons/README.md": README + "[two](two words.md)\n",
             "bitter_lessons/two words.md": card(_topic="two words")}),
     [], ["broken link"], [0]),
    ("link_spaces_unencoded",
     tree(**{"index.md": "[a](bitter_lessons/two words.md)\n",
             "bitter_lessons/README.md": README + "[two](two words.md)\n",
             "bitter_lessons/two words.md": card(_topic="two words")}),
     [], ["broken link"], [0]),
    ("link_cyrillic_target",
     tree(**{"index.md": "[урок](bitter_lessons/урок-ошибки.md)\n",
             "bitter_lessons/one.md": None,
             "bitter_lessons/README.md": "# индекс\n[урок](урок-ошибки.md)\n",
             "bitter_lessons/урок-ошибки.md": card(_topic="урок-ошибки")}),
     [], ["broken link"], [0]),
    ("link_backslash_separator", tree(**{"index.md": INDEX + "[bs](bitter_lessons\\one.md)\n"}),
     [], ["broken link"], [0]),
    ("link_case_insensitive", tree(**{"index.md": INDEX + "[up](BITTER_LESSONS/One.MD)\n"}),
     [], ["broken link"], [0]),
    ("link_to_directory", tree(**{"index.md": INDEX + "[dir](bitter_lessons/)\n"}),
     [], ["broken link"], [0]),
    ("link_leaves_tree_relative", tree(**{"index.md": INDEX + "[out](../outside.md)\n"}),
     ["leaves the notes tree"], [], [1]),
    ("link_absolute_windows_path_not_checked", tree(**{"index.md": "[abs](H:/Workspace/AGENTS.md)\n"}),
     [], ["broken", "leaves"], [0]),
    ("link_inside_code_skipped",
     tree(**{"index.md": INDEX + "```\n[fenced](gone1.md)\n```\ninline `[coded](gone2.md)` text\n"}),
     [], ["gone1", "gone2"], [0]),
    ("link_unclosed_fence_is_an_error", tree(**{"index.md": "```\n[a](gone3.md)\n"}),
     ["unclosed code fence"], ["broken"], [1]),
    ("link_image_missing_reported", tree(**{"index.md": "![нет](pictures/miss.png)\n"}),
     ["broken link"], [], [1]),
    ("link_reference_style_not_supported", tree(**{"index.md": "[r][ref]\n[ref]: nowhere.md\n"}),
     [], ["nowhere"], [0]),
    ("link_in_html_comment", tree(**{"index.md": "<!-- [c](gone4.md) -->\n"}),
     [], ["gone4"], [0]),
    ("link_repeated_target_ok", tree(**{"index.md": INDEX + INDEX + INDEX}), [], ["broken"], [0]),
    ("link_into_archive_checked_but_files_not_scanned",
     tree(**{"index.md": "[old](archive/old.md)\n[back](index.md)\n",
             "archive/old.md": "# old\n[дальше](nowhere.md)\n",
             "archive/README.md": "frontmatter нет и не надо\n"}),
     [], ["broken", "frontmatter"], [0]),
    ("link_into_backups_not_scanned",
     tree(**{"index.md": "[x](backups/one.md)\n", "backups/README.md": "# b\n",
             "backups/one.md": "[y](nowhere.md)\n"}),
     [], ["broken"], [0]),
    # --- карточки ----------------------------------------------------------
    ("card_not_in_index", tree(**{"bitter_lessons/README.md": "# index\n"}),
     ["one.md: card not listed"], [], [1]),
    ("card_in_index_twice", tree(**{"bitter_lessons/README.md": README + README}),
     [], ["not listed"], [0]),
    ("card_in_subfolder_is_checked",
     tree(**{"index.md": "[deep](bitter_lessons/sub/deep.md)\n",
             "bitter_lessons/README.md": "# index\n[deep](sub/deep.md)\n",
             "bitter_lessons/one.md": None,
             "bitter_lessons/sub/deep.md": card(_date="2026-13-45", _topic="deep")}),
     ["date '2026-13-45' is not a real calendar date"], [], [1]),
    ("card_in_subfolder_missing_from_index",
     tree(**{"index.md": "[deep](bitter_lessons/sub/deep.md)\n", "bitter_lessons/one.md": None,
             "bitter_lessons/sub/deep.md": card(_topic="deep")}),
     ["card not listed"], [], [1]),
    ("card_template_and_readme_exempt",
     tree(**{"bitter_lessons/TEMPLATE.md": "без frontmatter вообще"}),
     [], ["TEMPLATE", "missing frontmatter"], [0]),
    ("card_folder_absent", tree(**{"bitter_lessons/README.md": None, "bitter_lessons/one.md": None}),
     ["bitter_lessons/: card folder missing", "index.md: broken link"], [], [1]),
    ("card_index_absent", tree(**{"bitter_lessons/README.md": None}),
     ["README.md: index missing"], [], [1]),
    ("card_wrong_type", tree(**{"bitter_lessons/one.md": card(_type="project")}),
     ["type 'project' must be 'bitter_lesson'"], [], [1]),
    ("card_wrong_status", tree(**{"bitter_lessons/one.md": card(_status="open")}),
     ["status 'open' must be one of"], [], [1]),
    ("card_topic_mismatch", tree(**{"bitter_lessons/one.md": card(_topic="другое")}),
     ["topic 'другое' != filename 'one'"], [], [1]),
    ("card_empty_fields",
     tree(**{"bitter_lessons/one.md": "---\ntype: bitter_lesson\ndate:\ntopic: one\nstatus:\n---\nx\n"}),
     ["empty/missing frontmatter date, status"], [], [1]),
    ("card_no_frontmatter", tree(**{"bitter_lessons/one.md": "# просто текст\n"}),
     ["one.md: missing frontmatter"], [], [1]),
    ("card_frontmatter_after_blank_line", tree(**{"bitter_lessons/one.md": "\n" + CARD}),
     ["missing frontmatter"], [], [1]),
    ("card_frontmatter_unclosed",
     tree(**{"bitter_lessons/one.md": "---\ntype: bitter_lesson\ndate: 2026-12-01\n"}),
     ["missing frontmatter"], [], [1]),
    ("card_frontmatter_closing_marker_without_newline",
     tree(**{"bitter_lessons/one.md": "---\ntype: bitter_lesson\ndate: 2026-12-01\ntopic: one\n"
                                        "status: active\n---"}),
     [], ["missing frontmatter", "not YYYY"], [0]),
    ("card_duplicate_field",
     tree(**{"bitter_lessons/one.md": "---\ntype: bitter_lesson\ntype: project\ndate: 2026-12-01\n"
                                      "topic: one\nstatus: active\n---\n"}),
     ["duplicate frontmatter field", "type 'project'"], [], [1]),
    ("card_value_with_colon", tree(**{"bitter_lessons/one.md": card(url="http://x/y")}),
     [], ["ERROR:"], [0]),
    ("card_quoted_values",
     tree(**{"bitter_lessons/one.md": '---\ntype: "bitter_lesson"\ndate: "2026-12-01"\n'
                                      'topic: "one"\nstatus: "active"\n---\n'}),
     [], ["ERROR:"], [0]),
    ("card_yaml_comment_line",
     tree(**{"bitter_lessons/one.md": "---\n# комментарий\ntype: bitter_lesson\ndate: 2026-12-01\n"
                                      "topic: one\nstatus: active\n---\n"}),
     [], ["ERROR:"], [0]),
    ("card_nested_metadata_block",
     tree(**{"bitter_lessons/one.md": "---\ntype: bitter_lesson\ndate: 2026-12-01\ntopic: one\n"
                                      "status: active\nmetadata:\n  version: \"1.2\"\n---\n"}),
     [], ["ERROR:"], [0]),
    ("card_date_dots", tree(**{"bitter_lessons/one.md": card(_date="19.12.2026")}),
     ["date '19.12.2026' is not YYYY-MM-DD"], [], [1]),
    ("card_date_with_time", tree(**{"bitter_lessons/one.md": card(_date="2026-12-01 12:00")}),
     ["is not YYYY-MM-DD"], [], [1]),
    ("card_date_impossible_day", tree(**{"bitter_lessons/one.md": card(_date="2026-02-30")}),
     ["not a real calendar date"], [], [1]),
    ("card_date_future_ok", tree(**{"bitter_lessons/one.md": card(_date="2035-01-01")}),
     [], ["days old", "not a real"], [0]),
    ("card_stale_active_warns", tree(**{"bitter_lessons/one.md": card(_date="2025-01-01")}),
     ["days old; re-verify"], ["ERROR:"], [0]),
    ("card_stale_resolved_silent",
     tree(**{"bitter_lessons/one.md": card(_date="2025-01-01", _status="resolved")}),
     [], ["days old", "ERROR:"], [0]),
    ("card_stale_superseded_silent",
     tree(**{"bitter_lessons/one.md": card(_date="2025-01-01", _status="superseded")}),
     [], ["days old", "ERROR:"], [0]),
    ("card_two_names_differing_only_in_case",
     tree(**{"bitter_lessons/Two.md": card(_type="wrong")}),
     ["Two.md: type 'wrong'", "card not listed"], [], [1]),
    # --- журнал ------------------------------------------------------------
    ("journal_heading_day_month_swapped", tree(**{"overall.md": "## 2026-18.12: запись\n"}),
     ["overall.md:1: entry heading '2026-18.12'"], [], [1]),
    ("journal_heading_dots", tree(**{"overall.md": "## 19.12.2026: запись\n"}),
     ["'19.12.2026'"], [], [1]),
    ("journal_heading_without_date_is_section",
     tree(**{"overall.md": "## Без даты: раздел\n# Журнал\n"}), [], ["ERROR:"], [0]),
    ("journal_heading_numbered_is_section", tree(**{"overall.md": "## 1. Раздел\n### 2) Ещё\n"}),
     [], ["ERROR:"], [0]),
    ("journal_heading_level_four_ignored", tree(**{"overall.md": "#### 2026-18.12: хвост\n"}),
     [], ["ERROR:"], [0]),
    ("journal_heading_indented_ignored", tree(**{"overall.md": "   ## 2026-18.12: отступ\n"}),
     [], ["ERROR:"], [0]),
    ("journal_heading_inside_code_block_ignored",
     tree(**{"overall.md": "```\n## 2026-18.12: пример формата\n```\n" + JOURNAL}),
     [], ["entry heading"], [0]),
    ("journal_heading_after_tab", tree(**{"overall.md": "##\t2026-18.12: таб\n"}),
     ["entry heading '2026-18.12'"], [], [1]),
    ("journal_dates_in_body_ignored",
     tree(**{"overall.md": JOURNAL + "- сверено 18.12.2026, снимок от 2026-13-45\n"}),
     [], ["entry heading"], [0]),
    ("journal_missing", tree(**{"overall.md": None}), ["journal missing"], [], [1]),
    ("journal_empty_file", tree(**{"overall.md": ""}), [], ["ERROR:"], [0]),
    # --- размеры -----------------------------------------------------------
    ("index_over_line_budget_warns", tree(**{"index.md": INDEX + "- строка\n" * 95}),
     ["index.md: 97 lines > 90"], ["ERROR:"], [0]),
    ("index_at_line_budget_ok", tree(**{"index.md": INDEX + "- строка\n" * 88}),
     [], ["lines >"], [0]),
    ("index_missing", tree(**{"index.md": None}), ["index.md: start map missing"], [], [1]),
    ("index_empty", tree(**{"index.md": ""}), [], ["ERROR:"], [0]),
    ("file_oversized_warns", tree(**{"bitter_lessons/one.md": CARD + "x" * 160 * 1024}),
     ["one.md: 160 KiB > 150"], ["ERROR:"], [0]),
    ("file_at_size_limit_ok",
     tree(**{"bitter_lessons/one.md": CARD + "x" * (150 * 1024 - len(CARD))}),
     [], [" KiB > 150"], [0]),
    ("journal_sized_only_once", tree(**{"overall.md": JOURNAL + "y" * 200 * 1024}),
     ["overall.md: 200 KiB"], [], [0]),
    # --- кодировки ---------------------------------------------------------
    ("encoding_bom_everywhere", {k: "\ufeff" + v for k, v in OK.items()},
     [], ["missing frontmatter", "broken"], [0]),
    ("encoding_crlf_everywhere", {k: v.replace("\n", "\r\n") for k, v in OK.items()},
     [], ["missing frontmatter", "broken"], [0]),
    ("encoding_bom_and_crlf", {k: "\ufeff" + v.replace("\n", "\r\n") for k, v in OK.items()},
     [], ["missing frontmatter", "broken"], [0]),
    ("encoding_not_utf8_survives",
     tree(**{"notes-cp1251.md": "текст cp1251 «кириллица» \u043f [ok](index.md)\n"
                                .encode("cp1251").decode("latin-1")}),
     [], ["ERROR:", "Traceback"], [0]),
    ("encoding_binary_like_file_survives",
     tree(**{"junk.md": "\x00\x01\xff\xfe bytes\n[ok](index.md)\n"}), [], ["Traceback"], [0]),
    # --- запуск ------------------------------------------------------------
    ("cli_missing_root", {}, [], [], [2]),
    ("cli_root_is_a_file", {}, [], [], [2]),
    ("cli_trailing_separator", {}, [], ["ERROR:"], [0]),
    ("cli_strict_turns_warning_into_failure", tree(**{"index.md": INDEX + "- строка\n" * 95}),
     ["lines > 90"], [], [1]),
    # --- вложенность и объём ----------------------------------------------
    ("deep_nesting_links_ok",
     tree(**{"index.md": "[deep](a/b/c/d/e/f/g/h/i/j/deep.md)\n",
             "a/b/c/d/e/f/g/h/i/j/deep.md": "# deep\n[up](" + "../" * 10 + "index.md)\n"}),
     [], ["broken"], [0]),
    ("three_hundred_links_ok",
     tree(**{"index.md": INDEX + "".join(f"[{i}](bitter_lessons/one.md)\n" for i in range(300))}),
     [], ["broken"], [0]),
    ("long_file_name_ok",
     tree(**{"index.md": f"[long](bitter_lessons/{LONG}.md)\n",
             "bitter_lessons/one.md": None,
             "bitter_lessons/README.md": f"# index\n[long]({LONG}.md)\n",
             f"bitter_lessons/{LONG}.md": card(_topic=LONG)}),
     [], ["broken", "not listed"], [0]),
    ("empty_card_folder_ok",
     tree(**{"index.md": "# map\n", "bitter_lessons/README.md": "# index\n",
             "bitter_lessons/one.md": None}),
     [], ["ERROR:"], [0]),
    # --- новые правила, добавленные этим набором ---------------------------
    ("fence_marker_mentioned_in_prose_not_an_error",
     tree(**{"index.md": INDEX + "ссылки внутри ``` и `inline` — игнор\n"}),
     [], ["unclosed", "broken"], [0]),
    ("unclosed_fence_hides_later_links",
     tree(**{"index.md": INDEX + "\n```\n[a](gone5.md)\n[b](gone6.md)\n"}),
     ["unclosed code fence"], ["gone5", "gone6"], [1]),
    ("closed_fence_after_prose_still_checked",
     tree(**{"index.md": INDEX + "```\ncode\n```\nпосле блока [бито](gone7.md)\n"}),
     ["broken link -> gone7.md"], ["unclosed"], [1]),
    ("link_title_single_quotes",
     tree(**{"index.md": INDEX + "[s](bitter_lessons/one.md 'заголовок')\n"}),
     [], ["broken link"], [0]),
    ("html_comment_and_real_link_together",
     tree(**{"index.md": "<!-- [спрятано](gone8.md) -->\n[живое](bitter_lessons/one.md)\n"}),
     [], ["gone8", "broken"], [0]),
    ("journal_heading_reappears_after_fence",
     tree(**{"overall.md": "```\n## 2026-18.12: пример\n```\n## 2026-19.12: настоящая запись\n"}),
     ["overall.md:4: entry heading '2026-19.12'"], ["overall.md:2"], [1]),
    ("frontmatter_marker_inside_body_not_a_card",
     tree(**{"bitter_lessons/one.md": "---\ntype: bitter_lesson\ndate: 2026-12-01\ntopic: one\n"
                                      "status: active\n---\n\nраздел\n\n---\n\nпосле\n"}),
     [], ["ERROR:"], [0]),
    ("indented_fence_not_confused_with_heading",
     tree(**{"overall.md": JOURNAL + "    ## 2026-18.12: код с отступом\n"}),
     [], ["entry heading"], [0]),
    # --- пути в бэктиках ----------------------------------------------------
    ("bt_path_missing_relative",
     tree(**{"index.md": INDEX + "прогн: `tools\\nope-tool.py`\n"}),
     ["backticked path does not exist -> tools\\nope-tool.py"], [], [0]),
    ("bt_path_exists_relative_to_notes_subfolder",
     tree(**{"index.md": INDEX + "карта: `notes/one.md`\n", "notes/one.md": "тело\n"}),
     [], ["backticked path"], [0]),
    ("bt_path_absolute_exists",
     tree(**{"index.md": INDEX + "редактор: `C:\\Windows\\System32\\notepad.exe`\n"}),
     [], ["backticked path"], [0]),
    ("bt_path_absolute_missing",
     tree(**{"index.md": INDEX + "редактор: `C:\\Windows\\System32\\notepad-nope.exe`\n"}),
     ["backticked path does not exist"], [], [0]),
    ("bt_path_absolute_strict_fails",
     tree(**{"index.md": INDEX + "редактор: `C:\\Windows\\System32\\notepad-nope.exe`\n"}),
     ["backticked path does not exist"], [], [1]),
    ("bt_path_placeholders_and_foreign_repo_skipped",
     tree(**{"index.md": INDEX + "шаблон `daily/YYYY-MM-DD.md`, чужой код `backend/db/graph.py`, "
                                 "дата `YYYY-MM-DD`, план `PLAN`, маска `notes/*.md`, "
                                 "URL `https://example.com/x.md`, папка `H:\\Workspace\\notes`\n"}),
     [], ["backticked path"], [0]),
    ("bt_path_inside_code_block_skipped",
     tree(**{"index.md": INDEX + "```\npython tools\\nope-in-fence.py\n```\n"}),
     [], ["backticked path"], [0]),
    ("bt_path_known_extensions_only",
     tree(**{"index.md": INDEX + "папки `skills/` и `agent/skills/` без файла\n"}),
     [], ["backticked path"], [0]),
    # --- покрытие index.md --------------------------------------------------
    ("coverage_top_level_note_orphan",
     tree(**{"standalone-note.md": "# Заметка\nтело\n"}),
     ["standalone-note.md: top-level note not named in index.md"], [], [0]),
    ("coverage_top_level_note_named",
     tree(**{"standalone-note.md": "# Заметка\nтело\n",
             "index.md": INDEX + "`standalone-note.md` — детали\n"}),
     [], ["top-level note not named"], [0]),
    ("coverage_readme_at_top_exempt",
     tree(**{"README.md": "# Про notes\n"}),
     [], ["top-level note not named"], [0]),
    ("coverage_strict_fails",
     tree(**{"standalone-note.md": "# Заметка\nтело\n"}),
     ["top-level note not named"], [], [1]),
     # --- чужая раскладка: start / journal / card-dir переезжают -------------
     ("layout_custom_names_clean",
      {"MEMORY.md": "# map\n[card](lessons/one.md)\n",
       "lessons/README.md": "# index\n[one](one.md)\n",
       "lessons/one.md": card(_type="lesson", _topic="one"),
       "LOG.md": JOURNAL},
      [], ["ERROR:", "WARNING:"], [0]),
     ("layout_custom_names_still_catches_bad_journal",
      {"MEMORY.md": "# map\n[card](lessons/one.md)\n",
       "lessons/README.md": "# index\n[one](one.md)\n",
       "lessons/one.md": card(_type="lesson", _topic="one"),
       "LOG.md": JOURNAL + "## 19.12.2026: заголовок не в ISO\n- ок\n"},
      ["entry heading"], [], [1]),
     # номер строки должен оставаться настоящим, даже до пути был код-блок
     ("bt_path_line_number_after_code_block",
      tree(**      {"overall.md": JOURNAL + "```\ncode\n```\nпроверка `tools\\nope-here.py`\n"}),
      ["overall.md:6: backticked path does not exist"], [], [0]),
      ("bt_path_inline_triple_backticks_do_not_hide_later_lines",
      tree(**{"overall.md": JOURNAL
       + "было: `re.sub(r\"```.*?```\", \"\", ...)` не трогает остальной текст\n"
       + "проверка `tools\\nope-there.py`\n"}),
      ["overall.md:4: backticked path does not exist"], [], [0]),
]


def build(name, files, *, as_file=False):
    root = BASE / name
    if as_file:
        root.parent.mkdir(parents=True, exist_ok=True)
        root.write_text("это файл, не папка\n", encoding="utf-8")
        return root
    if root.exists():
        shutil.rmtree(root)
    for rel, text in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        encoding = "utf-8-sig" if text.startswith("\ufeff") else "utf-8"
        target.write_bytes(text.encode(encoding, errors="replace"))
    return root


def run_checker(root, *flags):
    proc = subprocess.run([sys.executable, str(CHECK), str(root), *flags],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    lines = [line for line in (proc.stdout or "").splitlines()
             if line.startswith(("ERROR:", "WARNING:"))]
    return proc.returncode, lines, proc.stderr or ""


def main():
    if BASE.exists():
        shutil.rmtree(BASE)
    failures = []
    skipped = [n for n, *_ in CASES if n in WINDOWS_ONLY and os.name != "nt"]
    for name, files, must, must_not, codes in CASES:
        if name in WINDOWS_ONLY and os.name != "nt":
            continue
        if name == "cli_missing_root":
            root, target = BASE / name / "нет-такой-папки", str(BASE / name / "нет-такой-папки")
            flags = ()
        elif name == "cli_root_is_a_file":
            root = build(name, {}, as_file=True)
            target, flags = str(root), ()
        elif name == "cli_trailing_separator":
            root = build(name, OK)
            target, flags = str(root) + os.sep, ()
        else:
            root = build(name, files)
            target = str(root)
            if "layout" in name:
                flags = ("--start", "MEMORY.md", "--journal", "LOG.md",
                         "--card-dir", "lessons:lesson")
            else:
                flags = ("--strict",) if "strict" in name else ()
        code, lines, stderr = run_checker(target, *flags)
        blob = ("\n".join(lines) + "\n" + stderr).lower()
        problems = []
        if code not in codes:
            problems.append(f"exit code {code}, expected one of {codes}")
        problems += [f"expected but absent: {text!r}" for text in must if text.lower() not in blob]
        problems += [f"unexpected: {text!r}" for text in must_not if text.lower() in blob]
        if problems:
            failures.append(name)
        if VERBOSE or problems:
            print(f"{'FAIL' if problems else 'PASS':4} {name}")
            for problem in problems:
                print("      " + problem)
            if problems and (lines or stderr):
                print("      got: " + " | ".join(lines or [stderr.strip()[:200]]))
    shutil.rmtree(BASE, ignore_errors=True)
    total = len(CASES) - len(skipped)
    note = f" ({len(skipped)} windows-only skipped on this OS)" if skipped else ""
    print(f"\n{total - len(failures)}/{total} cases pass{note}; fixtures removed: {not BASE.exists()}")
    if failures:
        print("failed: " + ", ".join(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
