# whatsapp-task-log

Turn WhatsApp Desktop on macOS into a folder of plain markdown: one file per chat, plus an
index of who is still waiting on a reply from you.

If you run your work through WhatsApp, your to-do list is buried in hundreds of chats. This
tool reads the local WhatsApp database and writes it out as text that you, `grep`, Obsidian or
an AI assistant can actually work with.

- **Local only.** It reads a file already on your Mac. Nothing is uploaded, and no WhatsApp
  API, QR code or phone pairing is involved.
- **Read-only.** It works on a temporary copy of the database, so WhatsApp is never locked
  or modified.
- **No dependencies.** One Python file, standard library only. Works with the Python that
  ships with macOS (3.9+).

## What you get

```
whatsapp-task-log/
  INDEX.md              every chat, newest first, split into
                        "Needs your reply" and "You replied last"
  Alex Rivera.md        full history of one chat
  Project Group.md
  _media/
    Alex Rivera/        images, voice notes and documents from that chat
```

A chat file looks like this:

```markdown
# Alex Rivera

- **Status:** 🔴 Needs your reply (2 unread)
- **Type:** Individual
- **JID:** `15551234567@s.whatsapp.net`
- **Last message:** 2026-03-14 18:02

## Messages

- **2026-03-14 17:55** **Me:** Sent the draft, have a look when you can
- **2026-03-14 18:01** **Alex Rivera:** 📄 [quote-v2.pdf](_media/Alex%20Rivera/3f2a.pdf)
- **2026-03-14 18:02** **Alex Rivera:** Can you confirm the delivery date?
```

## Quick start

1. Install [WhatsApp Desktop](https://www.whatsapp.com/download) from the Mac App Store and
   let it sync.
2. Give your terminal app Full Disk Access: System Settings > Privacy & Security >
   Full Disk Access. macOS protects the WhatsApp folder, so the script cannot read it
   without this.
3. Run it:

```bash
python3 wa_task_log.py --out ~/Documents/whatsapp-task-log
```

## Options

| Flag | What it does |
| --- | --- |
| `-o`, `--out DIR` | Output folder. Default: `./whatsapp-task-log` |
| `--me NAME` | Name shown for your own messages. Default: `Me` |
| `--no-media` | Describe media but copy none of it |
| `--copy-videos` | Also copy videos (skipped by default, they fill disks quickly) |
| `--no-groups` | Skip group chats |
| `--utc` | Timestamps in UTC instead of local time |
| `--container DIR` | WhatsApp data folder, if yours is not in the default place |

Each run rewrites the markdown from scratch and only copies media that is new or changed, so
running it repeatedly is cheap. Files for chats you later delete in WhatsApp are left alone.

## Run it every day

`run_daily.py` runs the export at most once per day, and retries on the next check if it
fails. The launchd template calls it every 30 minutes, so the export happens soon after your
Mac first wakes each day.

```bash
cp launchd/com.example.whatsapp-task-log.plist ~/Library/LaunchAgents/
# edit the two paths inside the file, then:
launchctl load ~/Library/LaunchAgents/com.example.whatsapp-task-log.plist
```

Give `/usr/bin/python3` Full Disk Access for the scheduled run. In the Full Disk Access list,
press `+`, then `Cmd+Shift+G` and type `/usr/bin/python3`.

## Use it with an AI assistant

The output is plain markdown, so any assistant that can read files can work from it. Point
one at the folder and ask things like:

- "Read INDEX.md and list the ten chats I most need to reply to, with one line on each."
- "What did I promise people this week that I have not done yet?"
- "Summarise where the Project Group chat stands."

Voice notes and images are linked, not transcribed. An assistant only sees their content if
you transcribe them or it opens the files itself.

## Privacy

The output folder contains your private conversations in plain text, along with other
people's messages and phone numbers. Treat it like the chats themselves:

- Do not put the output folder in a public repo or a shared drive.
- Think before syncing it to a cloud service.
- Check what an AI tool does with files before pointing it at this folder.

## How it works, and its limits

WhatsApp Desktop keeps its data in a Core Data SQLite file at
`~/Library/Group Containers/group.net.whatsapp.WhatsApp.shared/ChatStorage.sqlite`. This tool
copies that file to a temporary folder, reads it, and deletes the copy.

- **macOS only.** It reads the Mac app's database. It does not work with WhatsApp Web, and
  it has not been tried on Windows.
- **Undocumented schema.** WhatsApp does not publish this format and can change it in any
  update. The message type map in the script was worked out by observation. If an update
  breaks something, please open an issue with the error (never with your chat data).
- **Only what is on this Mac.** History that WhatsApp has not synced to the desktop app, and
  media you have not downloaded, cannot be exported. Missing media is marked in the log.
- **Not affiliated with WhatsApp or Meta.**

## Contributing

Issues and pull requests are welcome. You can work on this project without touching anyone's
real chats: the tests build a small fake WhatsApp database with invented people.

```bash
python3 -m unittest discover tests
```

Good first areas:

- Message types that show up as `[attachment or system event]` (reactions, polls, replies)
- Incremental export for very large histories
- A date filter (`--since`)
- Testing on other macOS and WhatsApp versions

Please never include real chat content, names or phone numbers in an issue or a test.

### The chat data guard

Because this tool handles private conversations, the repo checks itself for leaked chat data
in three places: before each commit, before each push, and in CI on every push and pull
request. Turn the local hooks on once after cloning:

```bash
git config core.hooksPath .githooks
```

The guard (`scripts/check_no_chat_data.py`) blocks exported chat files, media, databases,
WhatsApp IDs and phone numbers. For a stronger local check, let it learn the names in your
own WhatsApp, so it also catches a real name pasted into code or docs:

```bash
python3 scripts/check_no_chat_data.py --build-denylist
```

That list is saved in your home folder, outside the repo, and is never committed.

## Contact

Questions, ideas or press: open an issue, or email contact@mahtabmashuq.com.

## Licence

MIT. See [LICENSE](LICENSE).
