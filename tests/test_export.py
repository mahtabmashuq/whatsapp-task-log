"""Run with: python3 -m unittest discover tests"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import make_fixture  # noqa: E402
import wa_task_log  # noqa: E402


class ExportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.container = os.path.join(self.tmp.name, "container")
        self.out = os.path.join(self.tmp.name, "out")
        make_fixture.build(self.container)

    def tearDown(self):
        self.tmp.cleanup()

    def run_export(self, *extra):
        args = ["--container", self.container, "--out", self.out, "--utc", *extra]
        wa_task_log.export(wa_task_log.parse_args(args))

    def read(self, name):
        with open(os.path.join(self.out, name), encoding="utf-8") as f:
            return f.read()

    def test_writes_one_file_per_chat_with_messages(self):
        self.run_export()
        files = sorted(f for f in os.listdir(self.out) if f.endswith(".md"))
        self.assertEqual(files, ["Alex Rivera.md", "INDEX.md", "Project LaunchPlan.md"])

    def test_reply_status(self):
        self.run_export()
        self.assertIn("Needs your reply (2 unread)", self.read("Alex Rivera.md"))
        self.assertIn("You replied last", self.read("Project LaunchPlan.md"))
        index = self.read("INDEX.md")
        self.assertLess(index.index("Alex Rivera"), index.index("Project: Launch/Plan?"))

    def test_senders_and_timestamps(self):
        self.run_export("--me", "Mahi")
        alex = self.read("Alex Rivera.md")
        self.assertIn("**2026-03-14 14:53** **Mahi:** Sent the draft", alex)
        self.assertIn("**Alex Rivera:** Can you confirm the date?", alex)
        self.assertIn("**Sam Okafor:** Morning all", self.read("Project LaunchPlan.md"))

    def test_media_is_copied_and_linked(self):
        self.run_export()
        alex = self.read("Alex Rivera.md")
        self.assertIn("[quote-v2.pdf](_media/Alex%20Rivera/quote.pdf)", alex)
        self.assertTrue(os.path.exists(os.path.join(self.out, "_media", "Alex Rivera", "quote.pdf")))
        self.assertIn("video (1:15) (not copied, open in WhatsApp)", alex)
        self.assertIn("voice note (9s) (not downloaded to this device)", alex)
        self.assertIn("[attachment or system event]", alex)

    def test_copy_videos(self):
        self.run_export("--copy-videos")
        self.assertTrue(os.path.exists(os.path.join(self.out, "_media", "Alex Rivera", "clip.mp4")))

    def test_no_media_copies_nothing(self):
        self.run_export("--no-media")
        self.assertFalse(os.path.exists(os.path.join(self.out, "_media")))
        self.assertIn("📄 document", self.read("Alex Rivera.md"))

    def test_no_groups(self):
        self.run_export("--no-groups")
        self.assertFalse(os.path.exists(os.path.join(self.out, "Project LaunchPlan.md")))

    def test_source_database_is_untouched(self):
        db = os.path.join(self.container, "ChatStorage.sqlite")
        before = (os.path.getsize(db), os.path.getmtime(db))
        self.run_export()
        self.assertEqual(before, (os.path.getsize(db), os.path.getmtime(db)))


if __name__ == "__main__":
    unittest.main()
