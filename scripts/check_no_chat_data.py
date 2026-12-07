#!/usr/bin/env python3
"""Refuse to let real chat data into this repository.

This project reads private WhatsApp conversations, so the repo must only ever
contain code and docs. This check runs in three places:

  1. the pre-commit hook   (staged files)
  2. the pre-push hook     (every tracked file)
  3. CI on GitHub          (every tracked file)

It fails when it finds exported chat files, media, databases, WhatsApp IDs,
phone numbers, or (locally only) a name from your private denylist.

    check_no_chat_data.py              check every tracked file
    check_no_chat_data.py --staged     check only what is staged for commit
    check_no_chat_data.py --build-denylist
        Read your chat and contact names from WhatsApp and save them to
        ~/.whatsapp_task_log_denylist (outside the repo, never committed), so
        the hooks can also catch a real name pasted into code or docs.
"""
import os
import re
import subprocess
import sys

DENYLIST_PATH = os.path.expanduser("~/.whatsapp_task_log_denylist")

# The only identifiers allowed to appear: the README example, plus invented ones for
# test fixtures. US numbers of the form 555-01xx are reserved for fiction, and the
# group ID pattern below does not occur in real WhatsApp data.
ALLOWED_IDS = {"15551234567"}
FICTIONAL_ID = re.compile(r"1\d{3}55501\d\d|1203630{8,}\d")


def is_fictional(digits):
    return digits in ALLOWED_IDS or bool(FICTIONAL_ID.fullmatch(digits))
# Files allowed to show sample log lines (invented people only).
DOC_FILES = {"README.md"}
MAX_SAMPLE_LOG_LINES = 10

FORBIDDEN_PATH = re.compile(
    r"(^|/)_media/|(^|/)INDEX\.md$|\.sqlite(-wal|-shm)?$|"
    r"\.(opus|ogg|m4a|aac|mp3|wav|mp4|mov|m4v|jpe?g|png|gif|webp|heic|pdf|"
    r"docx?|xlsx?|pptx?|vcf|zip)$",
    re.IGNORECASE,
)
JID = re.compile(r"(\d{6,})(?:-\d+)?@(?:s\.whatsapp\.net|g\.us|lid|broadcast)")
PHONE = re.compile(r"(?<![\w.])\+?(\d[\d ()-]{8,16}\d)(?![\w.])")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}([ T]\d{2}:\d{2})?")
LOG_LINE = re.compile(r"^- \*\*\d{4}-\d{2}-\d{2} \d{2}:\d{2}\*\* \*\*")
EXPORT_HEADER = re.compile(r"^- \*\*JID:\*\* `")


def git(*args):
    return subprocess.run(
        ["git", *args], capture_output=True, text=True, check=True
    ).stdout


def files_to_check(staged):
    if staged:
        out = git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
    else:
        out = git("ls-files", "-z")
    return [f for f in out.split("\0") if f]


def read(path, staged):
    try:
        if staged:
            data = subprocess.run(
                ["git", "show", f":{path}"], capture_output=True, check=True
            ).stdout
        else:
            with open(path, "rb") as f:
                data = f.read()
    except (OSError, subprocess.CalledProcessError):
        return None
    if b"\0" in data:
        return None  # binary
    return data.decode("utf-8", errors="replace")


def load_denylist():
    try:
        with open(DENYLIST_PATH, encoding="utf-8") as f:
            names = {line.strip() for line in f if len(line.strip()) >= 4}
    except OSError:
        return None
    if not names:
        return None
    alternation = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    return re.compile(rf"(?<!\w)(?:{alternation})(?!\w)", re.IGNORECASE)


def check(staged):
    denylist = load_denylist()
    problems = []
    for path in files_to_check(staged):
        if FORBIDDEN_PATH.search(path):
            problems.append(f"{path}: this kind of file must never be committed")
            continue
        text = read(path, staged)
        if text is None:
            problems.append(f"{path}: binary or unreadable file")
            continue
        is_doc = path in DOC_FILES
        sample_lines = 0
        for n, line in enumerate(text.splitlines(), 1):
            for m in JID.finditer(line):
                if not is_fictional(m.group(1)):
                    problems.append(f"{path}:{n}: WhatsApp ID")
            for m in PHONE.finditer(DATE.sub(" ", line)):
                digits = re.sub(r"\D", "", m.group(1))
                if len(digits) >= 10 and not is_fictional(digits):
                    problems.append(f"{path}:{n}: looks like a phone number")
            if LOG_LINE.match(line) or EXPORT_HEADER.match(line):
                sample_lines += 1
                if not is_doc:
                    problems.append(f"{path}:{n}: exported chat content")
            if denylist and path != "LICENSE":
                m = denylist.search(line)
                if m:
                    problems.append(f"{path}:{n}: name from your private denylist")
        if is_doc and sample_lines > MAX_SAMPLE_LOG_LINES:
            problems.append(f"{path}: too many chat-like lines for a doc example")
    return problems, denylist is not None


def build_denylist():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    import shutil
    import sqlite3
    import tempfile

    import wa_task_log

    db = os.path.join(wa_task_log.DEFAULT_CONTAINER, "ChatStorage.sqlite")
    tmp = tempfile.mkdtemp(prefix="wa_denylist_")
    try:
        conn = sqlite3.connect(f"file:{wa_task_log.copy_database(db, tmp)}?mode=ro", uri=True)
        names = set()
        for query in (
            "SELECT ZPARTNERNAME FROM ZWACHATSESSION",
            "SELECT ZPUSHNAME FROM ZWAPROFILEPUSHNAME",
            "SELECT ZCONTACTNAME FROM ZWAGROUPMEMBER",
        ):
            for (name,) in conn.execute(query):
                name = (name or "").strip()
                # Keep full names and group titles. Skip very short or purely
                # numeric values, which would only cause false alarms.
                if len(name) >= 6 and re.search(r"[^\W\d_]{3}", name):
                    names.add(name)
        conn.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    with open(DENYLIST_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(sorted(names)) + "\n")
    os.chmod(DENYLIST_PATH, 0o600)
    print(f"Saved {len(names)} names to {DENYLIST_PATH} (private, outside the repo)")


def main():
    if "--build-denylist" in sys.argv:
        build_denylist()
        return
    staged = "--staged" in sys.argv
    problems, has_denylist = check(staged)
    if problems:
        print("BLOCKED: possible private chat data in the repo:\n", file=sys.stderr)
        for p in problems:
            print(f"  {p}", file=sys.stderr)
        print("\nRemove it, then try again.", file=sys.stderr)
        sys.exit(1)
    scope = "staged files" if staged else "all tracked files"
    note = "" if has_denylist or os.environ.get("CI") else " (no private denylist found)"
    print(f"No chat data found in {scope}{note}.")


if __name__ == "__main__":
    main()
