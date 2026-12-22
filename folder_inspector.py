#!/usr/bin/env python3
"""Check that a folder an AI works in is still tidy: notes there, notes finished, files and links real.

    python folder_inspector.py [FOLDER] [--skip NAME ...] [--max-lines 60]

FOLDER is the folder you are in if you leave it out. It only reads: it never changes, moves or
deletes anything, never goes online, and uses no AI. Python 3.9 or newer, nothing to install.

Ends with 0 when there are no problems, 1 when there are, and 2 when it could not do the check.
"""
import argparse
import os
import re
import sys
import urllib.parse
from pathlib import Path
from typing import NamedTuple

NOTE = "context.md"
START_FILES = ("agents.md", "claude.md", "gemini.md")
MAX_LINES = 60

# Folders it does not open: finished work, blank starters, untouched originals, old things, software.
CLOSED = {"output", "outputs", "templates", "_templates", "raw", "_archive", "node_modules", "venv", "__pycache__"}
# Folders whose numbered subfolders are material, not steps.
MATERIAL = {"references", "examples", "assets"}

STEP_FOLDER = re.compile(r"\d{1,3}[-_ ]+[^\W\d]")
PARTS = (  # what a step's note must say, and the headings people use for it
    ("what it needs (Inputs)", re.compile(r"\b(inputs?|reads)\b", re.I)),
    ("what to do (Process)", re.compile(r"\b(process|steps?|procedure|instructions|method)\b", re.I)),
    ("what it makes (Outputs)", re.compile(r"\b(outputs?|writes|produces|deliverables?)\b", re.I)),
    ("how to check the work (Check)", re.compile(r"\b(check\w*|verif\w+|validat\w+|audits?|reviews?|quality|gate)\b", re.I)),
)
INPUTS = PARTS[0][1]

HEADING = re.compile(r"\s{0,3}(#{1,6})\s+(.*)")
BOLD_HEADING = re.compile(r"\s{0,3}\*\*([^*]{1,40})\*\*:?\s*(.*)")
FENCE = re.compile(r"\s*(`{3,}|~{3,})(.*)")
CODE = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")
BARE_NAME = re.compile(r"`[^`/\\]+`")
LIST_OR_TABLE = re.compile(r"\s*([-*+]|\d+[.)]|\|)")
LINK = re.compile(r"\]\(\s*(<[^<>\n]*>|(?:[^()\s<>]|\([^()\s]*\))+)(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)")
LINK_LIST = re.compile(r"^\s{0,3}\[(?!\^)[^\]\n]+\]:[ \t]*(<[^<>\n]*>|\S+)(?:[ \t]+(?:\"[^\"\n]*\"|'[^'\n]*'))?[ \t]*$", re.M)
POINTER = re.compile(r"^@(\S+\.md)\s*$", re.M)
ELSEWHERE = re.compile(r"[/\\~#]|[A-Za-z][\w+.-]*:")  # web, network, home and whole-computer paths
COMMAND = re.compile(r"(python3?|py|node|npm|npx|uv|pip|bash|sh|git|cd)\s|\S+\s+(?:.*\s)?--?\w", re.I)
PATTERN = re.compile(r"[*?\[\]{}<>]")
FILE_ENDING = re.compile(r"\.(md|txt|csv|tsv|json|jsonl|ya?ml|toml|html?|css|js|ts|tsx|jsx|py|sh|sql|pdf|docx?|xlsx?|pptx?|"
                         r"png|jpe?g|gif|svg|webp|mp3|mp4|wav|srt|vtt)$", re.I)
ANY_ENDING = re.compile(r"\.[A-Za-z]\w{0,4}$")
EVERY_RUN = re.compile(r"\breference\b|every run", re.I)
THIS_RUN = re.compile(r"\bworking\b|this run|per-run", re.I)
MAY_BE_MISSING = re.compile(r"\boptional\b|\bif (it|they|any|present|available)\b", re.I)
KEEP_AWAY = re.compile(r"\b(do not|don['\u2019]t|never)\b", re.I)
BLANK = re.compile(r"(?<![\\$^])\{+\s*[^\W\d][^{}]*\}+"
                   r"|\[(?:your|insert|enter|fill in)\b[^\]\n]*\](?![(\[])"
                   r"|\breplace[-_]with[-_]\w[\w-]*"
                   r"|\b(?:write )?(?:your )?(?:name|title|description) (?:goes )?here\b", re.I)
TO_DO = re.compile(r"\b(TODO|TBD|FIXME)\b")


class Finding(NamedTuple):
    where: str
    what: str


class Report(NamedTuple):
    problems: list
    looks: list      # worth a look, but not a failure
    folders: int
    files: int
    unopened: list


class CannotCheck(Exception):
    pass


def read_text(path):
    data = path.read_bytes()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):  # what older PowerShell writes
        return data.decode("utf-16", errors="replace")
    return data.decode("utf-8-sig", errors="replace")


def without_examples(text):
    """The text with code blocks and hidden comments emptied, keeping every line in its place."""
    lines, fence = [], None
    for line in text.splitlines():
        m = FENCE.match(line)
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not m.group(2).strip():
                fence = None
            lines.append("")
        elif m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
            fence = m.group(1)
            lines.append("")
        else:
            lines.append(line)
    return without_comments("\n".join(lines))


def without_comments(text):
    kept, at = [], 0
    while True:
        start = text.find("<!--", at)
        end = text.find("-->", start + 4) if start >= 0 else -1
        if end < 0:
            return "".join(kept) + text[at:]
        kept += [text[at:start], "\n" * text.count("\n", start, end)]
        at = end + 3


def without_code(text):
    return CODE.sub(lambda m: " " * len(m.group()), text)


def sections(text):
    """[(heading, [lines under it, smaller headings included])], leaving out the title."""
    found, still_open = [], []
    for line in text.splitlines():
        heading, bold = HEADING.match(line), BOLD_HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            still_open = [s for s in still_open if s[0] < level]
            if level > 1:
                still_open.append((level, []))
                found.append((heading.group(2), still_open[-1][1]))
            continue
        if bold and any(names.search(bold.group(1)) for _, names in PARTS):
            still_open = [s for s in still_open if s[0] < 7]
            still_open.append((7, []))
            found.append((bold.group(1), still_open[-1][1]))
            line = bold.group(2)
        for _, lines in still_open:
            lines.append(line)
    return found


def looks_like_a_file(p):
    if ELSEWHERE.match(p) or "//" in p or COMMAND.match(p):
        return False
    if "/" in p:
        return p.endswith("/") or p.startswith(".") or bool(PATTERN.search(p)) or bool(ANY_ENDING.search(p))
    return bool(FILE_ENDING.search(p))


class Inspector:
    def __init__(self, root, skip=(), max_lines=MAX_LINES):
        self.root = root
        self.skip = {s.replace("\\", "/").strip("/").removeprefix("./").lower() for s in skip}
        self.max_lines = max_lines
        self.problems, self.looks, self.unopened = [], [], []
        self.folders, self.texts = {}, {}   # folder -> file names, file -> its text

    # Looking around -----------------------------------------------------------------------------

    def name(self, path):
        rel = path.relative_to(self.root).as_posix()
        return "(top folder)" if rel == "." else rel

    def problem(self, path, what):
        self.problems.append(Finding(self.name(path), what))

    def look(self, path, what):
        self.looks.append(Finding(self.name(path), what))

    def is_closed(self, path):
        name = path.name.lower()
        return (name in CLOSED or name.startswith(".") or path.is_symlink()
                or name in self.skip or self.name(path).lower() in self.skip)

    def walk(self):
        def refused(error):
            self.problem(Path(error.filename), "could not be opened, so it was not checked")

        for here, folders, files in os.walk(self.root, onerror=refused):
            here = Path(here)
            closed = {f for f in folders if self.is_closed(here / f)}
            self.unopened += [self.name(here / f) for f in sorted(closed) if not f.startswith(".")]
            folders[:] = sorted(set(folders) - closed)
            self.folders[here] = sorted(files)
            for f in sorted(files):
                path = here / f
                if not f.lower().endswith(".md"):
                    continue
                if path.is_symlink() and self.root not in path.resolve().parents:
                    self.unopened.append(self.name(path))
                    continue
                try:
                    self.texts[path] = read_text(path)
                except OSError:
                    self.problem(path, "could not be opened, so it was not checked")

    def file_in(self, folder, wanted):
        return next((folder / f for f in self.folders.get(folder, ()) if f.lower() == wanted), None)

    def start_files(self, folder):
        return [p for p in (self.file_in(folder, n) for n in START_FILES) if p]

    def is_step(self, folder):
        above = {p.lower() for p in folder.relative_to(self.root).parts[:-1]}
        return folder != self.root and bool(STEP_FOLDER.match(folder.name)) and not above & MATERIAL

    # The checks ---------------------------------------------------------------------------------

    def run(self):
        self.walk()
        steps = [f for f in self.folders if self.is_step(f)]
        notes = [p for p in self.texts if p.name.lower() == NOTE]
        if not (steps or notes or self.start_files(self.root) or self.problems):
            raise CannotCheck(f'"{self.root.name}" doesn\'t look like a folder set up for an AI: it has no start file '
                              "(AGENTS.md), no instruction notes (CONTEXT.md) and no numbered folders like 01_ideas.")
        if not self.start_files(self.root):
            self.problem(self.root, "has no start file (AGENTS.md) telling the AI where things are")
        if steps and not self.file_in(self.root, NOTE):
            self.look(self.root, "has no overview (CONTEXT.md) showing how the steps fit together")
        for folder in steps:
            note = self.file_in(folder, NOTE)
            if not note:
                self.problem(folder, "has no instruction note (CONTEXT.md)")
            elif note in self.texts:
                self.check_parts(note)
        self.check_mystery_folders()
        for path, text in self.texts.items():
            text = without_examples(text)
            is_start = path.name.lower() in START_FILES
            if is_start:
                self.check_start(path)
            if is_start or path.name.lower() == NOTE:
                self.check_blanks(path, without_code(text))
            if path.name.lower() == NOTE:
                self.check_inputs(path, text)
            self.check_links(path, without_code(text))

        def order(finding):
            return finding.where != "(top folder)", finding.where.lower()
        return Report(sorted(dict.fromkeys(self.problems), key=order), sorted(dict.fromkeys(self.looks), key=order),
                      len(self.folders), len(self.texts), self.unopened)

    def check_parts(self, note):
        said = sections(without_examples(self.texts[note]))
        missing = [part for part, names in PARTS
                   if not any(names.search(heading) and "".join(lines).strip() for heading, lines in said)]
        if missing:
            self.problem(note, "doesn't say " + ", or ".join([", ".join(missing[:-1]), missing[-1]] if missing[1:] else missing))

    def check_mystery_folders(self):
        guides = [self.file_in(self.root, n) for n in (*START_FILES, NOTE, "readme.md")]
        said = "\n".join(self.texts.get(p, "") for p in guides if p)
        for folder, files in self.folders.items():
            if folder.parent != self.root or folder == self.root or folder.name.startswith("_") or self.is_step(folder):
                continue
            explained = any(self.file_in(folder, n) for n in (*START_FILES, NOTE, "readme.md"))
            in_use = files or any(f for f in self.folders if folder in f.parents)
            if in_use and not explained and not re.search(rf"(?<![\w-]){re.escape(folder.name)}(?![\w-])", said, re.I):
                self.look(folder, "nothing says what this folder is for")

    def check_start(self, path):
        text = self.texts[path]
        lines = len(text.splitlines())
        if not text.strip():
            self.problem(path, "is empty")
        elif lines > self.max_lines:
            self.look(path, f"is {lines} lines long; the AI reads it every time, so aim for {self.max_lines} or fewer")

    def check_blanks(self, path, text):
        blanks = [" ".join(m.group().split()) for m in BLANK.finditer(text)]
        if blanks:
            first = blanks[0] if len(blanks[0]) <= 40 else blanks[0][:37] + "..."
            self.problem(path, f'still has a blank to fill in: "{first}"' if len(blanks) == 1
                         else f'still has {len(blanks)} blanks to fill in, such as "{first}"')
        marker = TO_DO.search(text)
        if marker:
            self.look(path, f"has a {marker.group()} marker, so it may not be finished")

    def check_inputs(self, note, text):
        homes = [note.parent, *(f for f in note.parents if f == self.root or (self.root in f.parents and self.start_files(f)))]
        for heading, lines in sections(text):
            if not INPUTS.search(heading):
                continue
            for line in lines:
                if LIST_OR_TABLE.match(line) and not KEEP_AWAY.search(line) and not MAY_BE_MISSING.search(line):
                    if line.lstrip().startswith("|"):  # in a table, a file name inside a sentence is only a mention
                        line = "|".join(c for c in line.split("|") if c.lstrip().startswith("`") or not BARE_NAME.search(c))
                    named = [p for p in (m.group(2).strip() for m in CODE.finditer(line)) if looks_like_a_file(p.replace("\\", "/"))]
                    for i, shown in enumerate(named):
                        # After a path, a bare name such as `Root.tsx` describes what is inside it.
                        if i == 0 or "/" in shown or "\\" in shown or not re.search(r"[/\\]", named[0]):
                            self.check_input(note, line, shown, homes)

    def check_input(self, note, line, shown, homes):
        path = shown.replace("\\", "/")
        parts = path.split("#")[0].rstrip("/").split("/")
        # An earlier step's output may not be made yet, and a pattern has no single file:
        # for those, check the folder that comes before.
        stop = next((i for i, p in enumerate(parts) if PATTERN.search(p) or p.lower() in ("output", "outputs")), None)
        wanted = "/".join(parts[:stop])
        if not wanted or any(os.path.exists(home / wanted) for home in homes):
            return
        if stop is not None:
            self.problem(note, f'asks for "{shown}", but there\'s no folder "{wanted}"')
        elif THIS_RUN.search(line) and not EVERY_RUN.search(line) and any(os.path.exists((h / wanted).parent) for h in homes):
            self.look(note, f'asks for "{shown}", which isn\'t there yet')
        else:
            self.problem(note, f'asks for "{shown}", but that {"folder" if path.endswith("/") else "file"} doesn\'t exist')

    def check_links(self, path, text):
        for pattern in (LINK, LINK_LIST, POINTER):
            for m in pattern.finditer(text):
                shown = m.group(1).strip("<>")
                target = re.split(r"[#?]", urllib.parse.unquote(shown.split("#")[0].split("?")[0]) if shown else "")[0]
                if not target or ELSEWHERE.match(shown) or ELSEWHERE.match(target) or "{" in target:
                    continue
                if pattern is LINK_LIST and not ("/" in target or ANY_ENDING.search(target)):
                    continue  # an ordinary line such as "[Note]: later"
                if not os.path.exists(path.parent / target.replace("\\", "/")):
                    self.problem(path, f'links to "{shown}", which doesn\'t exist')


def inspect_folder(root, skip=(), max_lines=MAX_LINES):
    return Inspector(Path(root).resolve(), skip, max_lines).run()


def as_text(report):
    def count(n, thing):
        return f"{n} {thing}{'' if n == 1 else 's'}"

    def table(findings):
        width = min(max(len(f.where) for f in findings), 36)
        return [f"  {f.where:<{width}}  {f.what}" for f in findings]

    out = []
    if report.problems:
        out += [f"{count(len(report.problems), 'problem')} found", "", *table(report.problems), ""]
    if report.looks:
        out += [*([] if report.problems else ["No problems found.", ""]), "Worth a look", "", *table(report.looks), ""]
    if not out:
        out += ["All good!", ""]
    out.append(f"Looked at {count(report.folders, 'folder')} and {count(report.files, 'text file')}. Nothing was changed.")
    if report.unopened:
        out.append("Didn't look inside: " + ", ".join(report.unopened[:8]) +
                   (f" and {len(report.unopened) - 8} more" if len(report.unopened) > 8 else ""))
    # File names come from the folder being checked, so keep screen-control characters out.
    return "\n".join("".join(c if c.isprintable() else "?" for c in line) for line in out) + "\n"


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Check that a folder an AI works in is still tidy. It only reads; it changes nothing.")
    parser.add_argument("folder", nargs="?", default=".", help="the folder to check (default: the one you are in)")
    parser.add_argument("--skip", action="append", default=[], metavar="NAME", help="a folder to leave out; can be used more than once")
    parser.add_argument("--max-lines", type=int, default=MAX_LINES, metavar="N", help=f"how long a start file may be (default: {MAX_LINES})")
    args = parser.parse_args()
    if args.max_lines < 1:
        parser.error("--max-lines must be 1 or more")
    if not os.path.isdir(args.folder):
        print(f'Could not check: there is no folder called "{args.folder}".', file=sys.stderr)
        return 2
    try:
        report = inspect_folder(args.folder, args.skip, args.max_lines)
    except CannotCheck as why:
        print(f"Could not check: {why}", file=sys.stderr)
        return 2
    print(as_text(report), end="")
    return 1 if report.problems else 0


if __name__ == "__main__":
    sys.exit(main())
