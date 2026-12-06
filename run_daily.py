#!/usr/bin/python3
"""Run the export once per day, the first time this check finds the Mac awake.

Meant to be launched by launchd every hour or so (see launchd/). launchd starts
this file with /usr/bin/python3 directly, so macOS checks Full Disk Access
against /usr/bin/python3 and not against a shell.

Any arguments are passed through to wa_task_log.py, for example:
    run_daily.py --out ~/Documents/whatsapp-task-log
"""
import datetime
import os
import subprocess
import sys

STATE_FILE = os.path.expanduser("~/.whatsapp_task_log_last_run")
EXPORTER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wa_task_log.py")

today = datetime.date.today().isoformat()
try:
    with open(STATE_FILE) as f:
        last_run = f.read().strip()
except OSError:
    last_run = ""

if last_run == today:
    sys.exit(0)

result = subprocess.run([sys.executable, EXPORTER, *sys.argv[1:]])
if result.returncode == 0:
    with open(STATE_FILE, "w") as f:
        f.write(today + "\n")
else:
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    print(f"{stamp} export failed, will retry on the next check", file=sys.stderr)
    sys.exit(1)
