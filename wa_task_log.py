#!/usr/bin/env python3
"""Export WhatsApp Desktop (macOS) chats to plain markdown, one file per chat.

Reads the local WhatsApp ChatStorage.sqlite read-only, through a temporary copy
so the live database is never locked, and writes:

  <out>/<Chat name>.md   full message history for that chat
  <out>/INDEX.md         every chat, split into "needs your reply" and "you replied last"
  <out>/_media/<chat>/   images, voice notes and documents that exist on this Mac

Nothing is sent anywhere. No dependencies beyond the Python standard library.
Re-running is cheap: media files are only copied when new or changed.
"""
import argparse
import os
import re
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone

__version__ = "0.1.0"

CORE_DATA_EPOCH = 978307200  # 2001-01-01 00:00:00 UTC, in unix seconds

DEFAULT_CONTAINER = os.path.join(
    os.path.expanduser("~"),
    "Library", "Group Containers", "group.net.whatsapp.WhatsApp.shared",
)

# ZWAMESSAGE.ZMESSAGETYPE -> (emoji, kind label). WhatsApp does not document this
# enum. These were derived by cross-tabbing message types against the file
# extensions of real ZMEDIALOCALPATH values. Several ZWAMEDIAITEM columns
# (ZLATITUDE, ZVCARDNAME) are reused or garbage for unrelated media, so the
# message type is the reliable signal.
MESSAGE_TYPE_LABELS = {
    1: ("🖼️", "image"),
    2: ("🎥", "video"),
    3: ("🎤", "voice note"),
    4: ("👤", "contact card"),
    5: ("📍", "location"),
    6: ("📍", "live location"),
    8: ("📄", "document"),
    11: ("🎥", "video note"),
    15: ("🌟", "sticker"),
    20: ("🖼️", "image"),
}
VIDEO_KINDS = ("video", "video note")
TIMED_KINDS = ("video", "voice note", "video note")

NEEDS_REPLY = "🔴 Needs your reply"
REPLIED = "🟢 You replied last"


def sanitize_filename(name):
    name = re.sub(r'[\\/:*?"<>|]', "", (name or "").strip())
    return name or "unnamed"


def coredata_to_dt(value, use_utc):
    if value is None:
        return None
    dt = datetime.fromtimestamp(value + CORE_DATA_EPOCH, tz=timezone.utc)
    return dt if use_utc else dt.astimezone()


def fmt_dt(dt):
    return dt.strftime("%Y-%m-%d %H:%M") if dt else ""


def fmt_duration(seconds):
    if not seconds:
        return None
    m, s = divmod(int(seconds), 60)
    return f"{m}:{s:02d}" if m else f"{s}s"


def describe_media(msg_type, media_row, message_root, chat_media_dir, chat_media_rel, opts):
    """Describe a media message and, when the file exists locally, copy it next to
    the log and link to it. Returns None for message types outside the known map
    (protocol and system events) so the caller can use a generic placeholder."""
    label = MESSAGE_TYPE_LABELS.get(msg_type)
    if label is None:
        return None
    emoji, kind = label

    local_path, duration, title = media_row if media_row else (None, None, None)
    dur = fmt_duration(duration)
    kind_text = f"{kind} ({dur})" if dur and kind in TIMED_KINDS else kind

    src = os.path.join(message_root, local_path) if local_path else None
    on_disk = bool(src) and os.path.exists(src)
    if not on_disk:
        return f"{emoji} {kind_text} (not downloaded to this device)"
    if opts.no_media:
        return f"{emoji} {kind_text}"
    if kind in VIDEO_KINDS and not opts.copy_videos:
        # Videos eat disk space fast. Note that one exists without copying it.
        return f"{emoji} {kind_text} (not copied, open in WhatsApp)"

    basename = os.path.basename(local_path)
    os.makedirs(chat_media_dir, exist_ok=True)
    dst = os.path.join(chat_media_dir, basename)
    if not os.path.exists(dst) or os.path.getmtime(src) > os.path.getmtime(dst):
        shutil.copy2(src, dst)
    link = f"{chat_media_rel}/{basename}".replace(" ", "%20")

    if kind == "document":
        return f"{emoji} [{title or basename}]({link})"
    return f"{emoji} {kind_text}: [{basename}]({link})"


def sender_name(is_from_me, pushname, member_pk, chat_name, is_group, member_names, me):
    if is_from_me:
        return me
    if not is_group:
        return chat_name or "Unknown"
    return member_names.get(member_pk) or pushname or "Unknown member"


def copy_database(db_path, tmp_dir):
    tmp_db = os.path.join(tmp_dir, "ChatStorage.sqlite")
    shutil.copy2(db_path, tmp_db)
    for suffix in ("-wal", "-shm"):
        if os.path.exists(db_path + suffix):
            shutil.copy2(db_path + suffix, tmp_db + suffix)
    return tmp_db


def export(opts):
    db_path = os.path.join(opts.container, "ChatStorage.sqlite")
    message_root = os.path.join(opts.container, "Message")
    if not os.path.exists(db_path):
        sys.exit(
            f"WhatsApp database not found at {db_path}\n"
            "Install WhatsApp Desktop for macOS and open it once, or pass --container."
        )

    out_dir = os.path.abspath(opts.out)
    media_out = os.path.join(out_dir, "_media")
    os.makedirs(out_dir, exist_ok=True)

    tmp_dir = tempfile.mkdtemp(prefix="wa_task_log_")
    try:
        try:
            tmp_db = copy_database(db_path, tmp_dir)
        except PermissionError:
            sys.exit(
                "macOS blocked access to the WhatsApp database.\n"
                "Grant Full Disk Access to the app running this script "
                "(System Settings > Privacy & Security > Full Disk Access)."
            )
        conn = sqlite3.connect(f"file:{tmp_db}?mode=ro", uri=True)
        conn.execute("PRAGMA busy_timeout=5000;")
        cur = conn.cursor()

        # JID -> pushname. This is the dependable name source for group members,
        # because ZWAGROUPMEMBER's own name columns are often blank.
        pushname_by_jid = {
            jid: name
            for jid, name in cur.execute("SELECT ZJID, ZPUSHNAME FROM ZWAPROFILEPUSHNAME")
            if name
        }
        # JID -> name from any 1:1 chat with that contact, as a fallback.
        partner_by_jid = {
            jid: name
            for jid, name in cur.execute(
                "SELECT ZCONTACTJID, ZPARTNERNAME FROM ZWACHATSESSION "
                "WHERE ZPARTNERNAME IS NOT NULL"
            )
            if name
        }

        sessions = cur.execute(
            """
            SELECT Z_PK, ZCONTACTJID, ZPARTNERNAME, ZUNREADCOUNT, ZLASTMESSAGEDATE
            FROM ZWACHATSESSION
            WHERE ZCONTACTJID NOT LIKE '%@status'
              AND ZLASTMESSAGEDATE IS NOT NULL
            ORDER BY ZLASTMESSAGEDATE DESC
            """
        ).fetchall()

        index_rows = []
        used_filenames = set()

        for pk, jid, partner_name, unread, last_date in sessions:
            is_group = bool(jid) and jid.endswith("@g.us")
            if is_group and opts.no_groups:
                continue

            msgs = cur.execute(
                """
                SELECT Z_PK, ZISFROMME, ZTEXT, ZPUSHNAME, ZGROUPMEMBER, ZMESSAGEDATE, ZMESSAGETYPE
                FROM ZWAMESSAGE
                WHERE ZCHATSESSION=?
                ORDER BY ZMESSAGEDATE ASC
                """,
                (pk,),
            ).fetchall()
            if not msgs:
                continue

            # Group member names keyed by ZWAGROUPMEMBER.Z_PK, which is what
            # ZWAMESSAGE.ZGROUPMEMBER points to. (ZFROMJID is an opaque privacy ID
            # on newer WhatsApp builds and cannot be used as a lookup key.)
            member_names = {}
            if is_group:
                for member_pk, member_jid, contact_name, first_name, identifier in cur.execute(
                    "SELECT Z_PK, ZMEMBERJID, ZCONTACTNAME, ZFIRSTNAME, ZCONTACTIDENTIFIER "
                    "FROM ZWAGROUPMEMBER WHERE ZCHATSESSION=?",
                    (pk,),
                ):
                    # ZFIRSTNAME and ZCONTACTIDENTIFIER sometimes hold a privacy-mode
                    # blob for @lid contacts, so the pushname table is trusted first.
                    member_names[member_pk] = (
                        pushname_by_jid.get(member_jid)
                        or contact_name
                        or first_name
                        or partner_by_jid.get(member_jid)
                        or identifier
                        or member_jid
                    )

            media_by_message = {
                row[0]: row[1:]
                for row in cur.execute(
                    """
                    SELECT ZMESSAGE, ZMEDIALOCALPATH, ZMOVIEDURATION, ZTITLE
                    FROM ZWAMEDIAITEM
                    WHERE ZMESSAGE IN (SELECT Z_PK FROM ZWAMESSAGE WHERE ZCHATSESSION=?)
                    """,
                    (pk,),
                )
            }

            last_from_me = msgs[-1][1]
            status = REPLIED if last_from_me else NEEDS_REPLY
            if unread and unread > 0 and not last_from_me:
                status += f" ({unread} unread)"

            display = partner_name or jid
            base = sanitize_filename(display)
            filename, n = base, 2
            while filename.lower() in used_filenames:
                filename = f"{base} ({n})"
                n += 1
            used_filenames.add(filename.lower())

            chat_media_dir = os.path.join(media_out, filename)
            chat_media_rel = f"_media/{filename}"

            lines = [
                f"# {display}\n",
                f"- **Status:** {status}",
                f"- **Type:** {'Group' if is_group else 'Individual'}",
                f"- **JID:** `{jid}`",
                f"- **Last message:** {fmt_dt(coredata_to_dt(last_date, opts.utc))}\n",
                "## Messages\n",
            ]
            for mpk, is_from_me, text, pushname, member_pk, mdate, msg_type in msgs:
                who = sender_name(
                    is_from_me, pushname, member_pk, display, is_group, member_names, opts.me
                )
                body = text or describe_media(
                    msg_type, media_by_message.get(mpk), message_root,
                    chat_media_dir, chat_media_rel, opts,
                ) or "[attachment or system event]"
                lines.append(f"- **{fmt_dt(coredata_to_dt(mdate, opts.utc))}** **{who}:** {body}")

            with open(os.path.join(out_dir, f"{filename}.md"), "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")

            index_rows.append((coredata_to_dt(last_date, opts.utc), display, filename, status))

        conn.close()
        write_index(out_dir, index_rows, opts.utc)
        print(f"Wrote {len(index_rows)} chat files and INDEX.md to {out_dir}")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def write_index(out_dir, rows, use_utc):
    rows.sort(key=lambda r: r[0], reverse=True)
    now = datetime.now(timezone.utc) if use_utc else datetime.now().astimezone()
    lines = [
        f"# WhatsApp Task Log ({len(rows)} chats)\n",
        f"_Generated: {now.strftime('%Y-%m-%d %H:%M %Z')}_\n",
    ]
    for heading, marker in ((NEEDS_REPLY, "🔴"), (REPLIED, "🟢")):
        group = [r for r in rows if marker in r[3]]
        lines.append(f"## {heading} ({len(group)})\n")
        for dt, display, filename, status in group:
            link = f"{filename}.md".replace(" ", "%20")
            unread = status[len(heading):]
            lines.append(f"- [{display}]({link}){unread}, {fmt_dt(dt)}")
        lines.append("")
    with open(os.path.join(out_dir, "INDEX.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        description="Export WhatsApp Desktop (macOS) chats to markdown, one file per chat."
    )
    p.add_argument("-o", "--out", default="whatsapp-task-log",
                   help="output folder (default: ./whatsapp-task-log)")
    p.add_argument("--container", default=DEFAULT_CONTAINER,
                   help="WhatsApp group container folder, if it is not in the default place")
    p.add_argument("--me", default="Me", help="name to show for your own messages")
    p.add_argument("--no-media", action="store_true",
                   help="do not copy any media, only describe it")
    p.add_argument("--copy-videos", action="store_true",
                   help="also copy videos (skipped by default to save disk space)")
    p.add_argument("--no-groups", action="store_true", help="skip group chats")
    p.add_argument("--utc", action="store_true",
                   help="write timestamps in UTC instead of local time")
    p.add_argument("--version", action="version", version=__version__)
    return p.parse_args(argv)


if __name__ == "__main__":
    export(parse_args())
