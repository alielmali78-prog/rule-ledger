import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "skills/rule-ledger/scripts"))
import rule_ledger as rl  # noqa: E402


class LedgerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "rules"
        self.run_ok("init")

    def run_cmd(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = rl.main(["--dir", str(self.root), *args])
        return code, out.getvalue()

    def run_ok(self, *args):
        code, out = self.run_cmd(*args)
        self.assertEqual(code, 0, out)
        return out

    def add(self, title, summary, *extra):
        return self.run_ok("add", title, "--summary", summary, *extra)

    def summary(self):
        return (self.root / "SUMMARY.md").read_text(encoding="utf-8")

    def test_line_is_copied_word_for_word(self):
        self.add("Email", "Never send email without approval — drafts only.")
        self.assertIn("- Never send email without approval — drafts only. (R-0001, volume-01.md)",
                      self.summary())
        self.run_ok("check")

    def test_sync_twice_changes_nothing(self):
        self.add("Email", "Never send email without approval.")
        before = self.summary()
        self.assertIn("already up to date", self.run_ok("sync"))
        self.assertEqual(before, self.summary())

    def test_near_duplicate_is_refused(self):
        self.add("Email", "Never send email without approval.")
        code, out = self.run_cmd("add", "Mail", "--summary", "Never send an email without approval")
        self.assertEqual(code, 1)
        self.assertIn("R-0001", out)
        self.assertNotIn("R-0002", (self.root / "volume-01.md").read_text(encoding="utf-8"))

    def test_replaced_rule_leaves_summary_but_stays_in_volume(self):
        self.add("Email", "Never send email without approval.")
        self.add("Email v2", "Email needs approval, except to the team list.", "--replaces", "R-0001")
        self.assertNotIn("Never send email", self.summary())
        self.assertIn("Never send email", (self.root / "volume-01.md").read_text(encoding="utf-8"))

    def test_topic_rule_is_only_a_pointer(self):
        self.add("Deploy", "Run the smoke test before deploy.", "--topic", "deploy")
        self.assertNotIn("smoke test", self.summary())
        self.assertIn("**deploy**: R-0001 in volume-01.md", self.summary())

    def test_hand_edit_is_kept_and_reported(self):
        self.add("Email", "Never send email without approval.")
        path = self.root / "SUMMARY.md"
        path.write_text(self.summary() + "- A rule written in the wrong place\n", encoding="utf-8")
        for cmd in (("sync",), ("add", "X", "--summary", "Back up first.")):
            code, out = self.run_cmd(*cmd)
            self.assertEqual(code, 1)
            self.assertIn("wrong place", out)
        self.assertIn("wrong place", self.summary())
        self.assertEqual(self.run_cmd("check")[0], 1)
        self.run_ok("sync", "--force")
        self.run_ok("check")

    def test_missing_summary_line_stops_sync(self):
        path = self.root / "volume-01.md"
        path.write_text(path.read_text(encoding="utf-8") + "\n## R-0001 — Bare\nDate: 2026-01-01\n\nText\n",
                        encoding="utf-8")
        code, out = self.run_cmd("sync")
        self.assertEqual(code, 1)
        self.assertIn("no Summary line", out)

    def test_field_words_in_the_body_are_ignored(self):
        self.add("Email", "Never send email without approval.", "--body", "Summary: not this\nTopic: nor this")
        self.assertNotIn("not this", self.summary())
        self.assertNotIn("nor this", self.summary())

    def test_new_volume_opens_when_full(self):
        self.add("Long", "Keep logs for a month.", "--body", "x" * rl.MAX_VOLUME)
        self.assertIn("R-0002 to volume-02.md", self.add("Next", "Back up before a migration."))
        self.assertIn("New rules go to `volume-02.md`", self.summary())
        self.run_ok("check")

    def test_second_writer_is_stopped(self):
        (self.root / ".lock").touch()
        self.assertEqual(self.run_cmd("add", "X", "--summary", "Back up first.")[0], 1)

    def test_non_english_text(self):
        self.add("E-posta", "Onaysız e-posta gönderilmez; İstanbul saati yazılır.")
        self.assertIn("Onaysız e-posta gönderilmez; İstanbul saati yazılır.", self.summary())

    def test_unknown_replaces_is_refused(self):
        self.assertEqual(self.run_cmd("add", "X", "--summary", "Y z.", "--replaces", "R-0099")[0], 1)
        self.assertEqual(self.run_cmd("add", "X", "--summary", "Y z.", "--replaces", "old one")[0], 1)


if __name__ == "__main__":
    unittest.main()
