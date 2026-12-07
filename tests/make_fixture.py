"""Build a small fake WhatsApp container for tests. Every name and number is invented."""
import os
import sqlite3

EPOCH = 978307200  # Core Data epoch, see wa_task_log.CORE_DATA_EPOCH

ALEX = "12125550101@s.whatsapp.net"
SAM = "12125550102@s.whatsapp.net"
GROUP = "120363000000000001@g.us"


def ts(unix_seconds):
    return unix_seconds - EPOCH


def build(container):
    """Create ChatStorage.sqlite and one media file under `container`."""
    os.makedirs(os.path.join(container, "Message", "Media", "alex"), exist_ok=True)
    with open(os.path.join(container, "Message", "Media", "alex", "quote.pdf"), "wb") as f:
        f.write(b"%PDF-1.4 fake")
    with open(os.path.join(container, "Message", "Media", "alex", "clip.mp4"), "wb") as f:
        f.write(b"fake video")

    db = sqlite3.connect(os.path.join(container, "ChatStorage.sqlite"))
    db.executescript(
        """
        CREATE TABLE ZWAPROFILEPUSHNAME (ZJID TEXT, ZPUSHNAME TEXT);
        CREATE TABLE ZWACHATSESSION (Z_PK INTEGER PRIMARY KEY, ZCONTACTJID TEXT,
            ZPARTNERNAME TEXT, ZUNREADCOUNT INTEGER, ZLASTMESSAGEDATE REAL);
        CREATE TABLE ZWAGROUPMEMBER (Z_PK INTEGER PRIMARY KEY, ZMEMBERJID TEXT,
            ZCONTACTNAME TEXT, ZFIRSTNAME TEXT, ZCONTACTIDENTIFIER TEXT, ZCHATSESSION INTEGER);
        CREATE TABLE ZWAMESSAGE (Z_PK INTEGER PRIMARY KEY, ZISFROMME INTEGER, ZTEXT TEXT,
            ZPUSHNAME TEXT, ZGROUPMEMBER INTEGER, ZMESSAGEDATE REAL, ZMESSAGETYPE INTEGER,
            ZCHATSESSION INTEGER);
        CREATE TABLE ZWAMEDIAITEM (ZMESSAGE INTEGER, ZMEDIALOCALPATH TEXT,
            ZMOVIEDURATION REAL, ZTITLE TEXT);
        """
    )
    t = 1_773_500_000  # 2026-03-14, UTC
    db.executemany("INSERT INTO ZWAPROFILEPUSHNAME VALUES (?,?)", [(SAM, "Sam Okafor")])
    db.executemany(
        "INSERT INTO ZWACHATSESSION VALUES (?,?,?,?,?)",
        [
            (1, ALEX, "Alex Rivera", 2, ts(t + 300)),          # they wrote last
            (2, GROUP, "Project: Launch/Plan?", 0, ts(t + 200)),  # I wrote last
            (3, "status@status", "Status", 0, ts(t)),           # must be skipped
            (4, SAM, "Sam Okafor", 0, None),                    # no messages, skipped
        ],
    )
    db.execute("INSERT INTO ZWAGROUPMEMBER VALUES (10, ?, NULL, NULL, NULL, 2)", (SAM,))
    db.executemany(
        "INSERT INTO ZWAMESSAGE VALUES (?,?,?,?,?,?,?,?)",
        [
            (1, 1, "Sent the draft", None, None, ts(t), 0, 1),
            (2, 0, None, None, None, ts(t + 100), 8, 1),           # document, on disk
            (3, 0, None, None, None, ts(t + 150), 2, 1),           # video, on disk
            (4, 0, None, None, None, ts(t + 200), 3, 1),           # voice note, missing
            (5, 0, "Can you confirm the date?", None, None, ts(t + 300), 0, 1),
            (6, 0, "Morning all", "ignored", 10, ts(t + 100), 0, 2),
            (7, 1, "On it", None, None, ts(t + 200), 0, 2),
            (8, 0, None, None, None, ts(t + 250), 99, 1),          # unknown system type
        ],
    )
    db.executemany(
        "INSERT INTO ZWAMEDIAITEM VALUES (?,?,?,?)",
        [
            (2, "Media/alex/quote.pdf", None, "quote-v2.pdf"),
            (3, "Media/alex/clip.mp4", 75, None),
            (4, "Media/alex/missing.opus", 9, None),
        ],
    )
    db.commit()
    db.close()
