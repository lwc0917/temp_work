"""Offline tests for nb.py (no browser needed).  Run:  python3 tests/test_nb.py"""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NB = os.path.join(HERE, "..", "scripts", "nb.py")
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import nb  # noqa: E402


def run(work, *argv):
    p = subprocess.run([sys.executable, NB] + list(argv) + ["--work", work],
                       capture_output=True, text=True)
    return p.returncode, p.stdout


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = os.path.join(self.tmp.name, "repo")
        self.work = os.path.join(self.tmp.name, "work")
        os.makedirs(os.path.join(self.repo, "src"))
        self.big = "".join("line %d\n" % i for i in range(100))
        self.write("src/a.txt", "one\ntwo\nthree\n")
        self.write("src/big.txt", self.big)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        with open(os.path.join(self.repo, rel), "w", newline="") as f:
            f.write(text)

    def read(self, rel):
        with open(os.path.join(self.repo, rel), newline="") as f:
            return f.read()

    def pack(self, *files, rid="abc123"):
        rc, out = run(self.work, "pack", "--repo", self.repo, "--task", "t",
                      "--id", rid, "--files", *files)
        self.assertEqual(rc, 0, out)
        return rid

    def reply(self, text, rid="abc123"):
        path = os.path.join(self.tmp.name, "reply.txt")
        with open(path, "w") as f:
            f.write(text.replace("<ID>", rid))
        return path


class PackTest(Base):
    def test_pack_writes_prompt(self):
        self.pack("src/a.txt")
        text = open(os.path.join(self.work, "req-abc123.prompt.txt")).read()
        self.assertIn("REQUEST ID: abc123", text)
        self.assertIn("@@@NB_SRC src/a.txt\none\ntwo\nthree\n@@@NB_SRC_END", text)
        # the finished markers must not appear literally in the prompt
        self.assertNotIn("@@@NB_DONE_abc123", text)
        self.assertNotIn("@@@NB_FILE_abc123", text)

    def test_pack_rejects_outside_and_missing(self):
        rc, out = run(self.work, "pack", "--repo", self.repo, "--task", "t",
                      "--files", "../x")
        self.assertEqual(rc, 1)
        self.assertIn("NB_PACK_STOP: BAD_PATH", out)
        rc, out = run(self.work, "pack", "--repo", self.repo, "--task", "t",
                      "--files", "src/none.txt")
        self.assertIn("NB_PACK_STOP: FILE_NOT_FOUND", out)

    def test_pack_too_big(self):
        rc, out = run(self.work, "pack", "--repo", self.repo, "--task", "t",
                      "--files", "src/big.txt", "--max-chars", "500")
        self.assertIn("NB_PACK_STOP: TOO_BIG", out)


class ApplyTest(Base):
    def test_whole_file_with_markdown_fences(self):
        self.pack("src/a.txt")
        r = self.reply("Here you go:\n````text\n@@@NB_NOTE_<ID>\nchanged\n"
                       "@@@NB_END_<ID>\n@@@NB_FILE_<ID> src/a.txt\none\n2\n"
                       "three\n@@@NB_END_<ID>\n@@@NB_FILE_<ID> src/new.txt\n"
                       "hello\n@@@NB_END_<ID>\n@@@NB_DONE_<ID>\n````\n")
        rc, out = run(self.work, "check", "--reply", r)
        self.assertEqual(rc, 0, out)
        self.assertIn("NB_CHECK_OK id=abc123 changes=2", out)
        self.assertEqual(self.read("src/a.txt"), "one\ntwo\nthree\n")
        rc, out = run(self.work, "apply", "--reply", r)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.read("src/a.txt"), "one\n2\nthree\n")
        self.assertEqual(self.read("src/new.txt"), "hello\n")
        rc, out = run(self.work, "apply", "--reply", r)
        self.assertIn("NB_APPLY_STOP: ALREADY_APPLIED", out)
        rc, out = run(self.work, "restore")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.read("src/a.txt"), "one\ntwo\nthree\n")
        self.assertFalse(os.path.exists(os.path.join(self.repo, "src/new.txt")))

    def test_edit_blocks(self):
        self.pack("src/big.txt")
        r = self.reply("@@@NB_EDIT_<ID> src/big.txt\n@@@NB_FIND_<ID>\n"
                       "line 10\nline 11\n@@@NB_WITH_<ID>\nline ten\n"
                       "@@@NB_FIND_<ID>\nline 50\n@@@NB_WITH_<ID>\n"
                       "@@@NB_END_<ID>\n@@@NB_DONE_<ID>\n")
        rc, out = run(self.work, "apply", "--reply", r)
        self.assertEqual(rc, 0, out)
        lines = self.read("src/big.txt").split("\n")
        self.assertIn("line ten", lines)
        self.assertNotIn("line 11", lines)
        self.assertNotIn("line 50", lines)
        self.assertEqual(len(lines), 100 - 2 + 1)

    def test_edit_no_match_and_ambiguous(self):
        self.write("src/dup.txt", "x\ny\nx\n")
        self.pack("src/big.txt", "src/dup.txt")
        r = self.reply("@@@NB_EDIT_<ID> src/big.txt\n@@@NB_FIND_<ID>\n"
                       "no such line\n@@@NB_WITH_<ID>\nz\n@@@NB_END_<ID>\n"
                       "@@@NB_EDIT_<ID> src/dup.txt\n@@@NB_FIND_<ID>\nx\n"
                       "@@@NB_WITH_<ID>\nz\n@@@NB_END_<ID>\n@@@NB_DONE_<ID>\n")
        rc, out = run(self.work, "apply", "--reply", r)
        self.assertEqual(rc, 1)
        self.assertIn("EDIT_NO_MATCH src/big.txt", out)
        self.assertIn("EDIT_AMBIGUOUS src/dup.txt", out)
        self.assertIn("retry_task=", out)
        self.assertEqual(self.read("src/big.txt"), self.big)
        self.assertTrue(os.path.exists(
            os.path.join(self.work, "retry-abc123.task.txt")))

    def test_truncated_file_is_refused(self):
        self.pack("src/big.txt")
        cut = "".join("line %d\n" % i for i in range(70))
        r = self.reply("@@@NB_FILE_<ID> src/big.txt\n" + cut +
                       "@@@NB_END_<ID>\n@@@NB_DONE_<ID>\n")
        rc, out = run(self.work, "apply", "--reply", r)
        self.assertEqual(rc, 1)
        self.assertIn("TAIL_CUT src/big.txt", out)
        self.assertEqual(self.read("src/big.txt"), self.big)

    def test_elision_is_refused(self):
        self.pack("src/a.txt")
        r = self.reply("@@@NB_FILE_<ID> src/a.txt\none\n# ... rest of the "
                       "file unchanged ...\n@@@NB_END_<ID>\n@@@NB_DONE_<ID>\n")
        rc, out = run(self.work, "apply", "--reply", r)
        self.assertEqual(rc, 1)
        self.assertIn("ELISION src/a.txt", out)

    def test_incomplete_and_wrong_id(self):
        self.pack("src/a.txt")
        r = self.reply("@@@NB_FILE_<ID> src/a.txt\none\n@@@NB_END_<ID>\n")
        rc, out = run(self.work, "check", "--reply", r)
        self.assertIn("NB_CHECK_STOP: INCOMPLETE_REPLY", out)
        r = self.reply("@@@NB_FILE_<ID> src/a.txt\nx\n@@@NB_END_<ID>\n"
                       "@@@NB_DONE_<ID>\n", rid="ffff00")
        rc, out = run(self.work, "check", "--reply", r)
        self.assertIn("NB_CHECK_STOP: INCOMPLETE_REPLY", out)

    def test_unsafe_paths_refused(self):
        self.pack("src/a.txt")
        for bad in ("../evil.txt", "/etc/passwd", ".git/config"):
            r = self.reply("@@@NB_FILE_<ID> %s\nx\n@@@NB_END_<ID>\n"
                           "@@@NB_DONE_<ID>\n" % bad)
            rc, out = run(self.work, "apply", "--reply", r)
            self.assertEqual(rc, 1, bad)
            self.assertIn("BAD_PATH", out)

    def test_need_and_delete(self):
        self.pack("src/a.txt")
        r = self.reply("@@@NB_NEED_<ID> src/big.txt\n@@@NB_DONE_<ID>\n")
        rc, out = run(self.work, "check", "--reply", r)
        self.assertEqual(rc, 0)
        self.assertIn("NB_CHECK_NEED id=abc123", out)
        need = open(os.path.join(self.work, "need-abc123.txt")).read()
        self.assertEqual(need, "src/big.txt\n")
        r = self.reply("@@@NB_DELETE_<ID> src/a.txt\n@@@NB_DONE_<ID>\n")
        rc, out = run(self.work, "apply", "--reply", r)
        self.assertEqual(rc, 0, out)
        self.assertFalse(os.path.exists(os.path.join(self.repo, "src/a.txt")))
        run(self.work, "restore")
        self.assertEqual(self.read("src/a.txt"), "one\ntwo\nthree\n")

    def test_crlf_is_kept(self):
        self.write("src/w.txt", "a\r\nb\r\nc\r\n")
        self.pack("src/w.txt")
        r = self.reply("@@@NB_EDIT_<ID> src/w.txt\n@@@NB_FIND_<ID>\nb\n"
                       "@@@NB_WITH_<ID>\nB\n@@@NB_END_<ID>\n@@@NB_DONE_<ID>\n")
        rc, out = run(self.work, "apply", "--reply", r)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.read("src/w.txt"), "a\r\nB\r\nc\r\n")

    def test_repeated_reply_must_agree(self):
        one = ("@@@NB_FILE_<ID> src/a.txt\nnew\n@@@NB_END_<ID>\n"
               "@@@NB_DONE_<ID>\n").replace("<ID>", "abc123")
        parsed = nb.parse_reply(one + "label\n" + one, "abc123")
        self.assertEqual(parsed["files"], {"src/a.txt": "new\n"})
        with self.assertRaises(nb.Stop):
            nb.parse_reply(one + one.replace("new", "other"), "abc123")

    def test_cut_in_the_middle_keeping_last_line(self):
        self.pack("src/big.txt")
        kept = "".join("line %d\n" % i for i in range(60)) + "line 99\n"
        r = self.reply("@@@NB_FILE_<ID> src/big.txt\n" + kept +
                       "@@@NB_END_<ID>\n@@@NB_DONE_<ID>\n")
        rc, out = run(self.work, "apply", "--reply", r)
        self.assertEqual(rc, 1)
        self.assertIn("TAIL_CUT src/big.txt", out)
        self.assertEqual(self.read("src/big.txt"), self.big)

    def test_need_mixed_with_changes_is_refused(self):
        self.pack("src/a.txt")
        r = self.reply("@@@NB_NEED_<ID> src/big.txt\n@@@NB_FILE_<ID> "
                       "src/a.txt\nx\n@@@NB_END_<ID>\n@@@NB_DONE_<ID>\n")
        rc, out = run(self.work, "apply", "--reply", r)
        self.assertIn("BAD_REPLY NEED mixed", out)
        self.assertEqual(self.read("src/a.txt"), "one\ntwo\nthree\n")

    def test_git_paths_and_symlink_refused(self):
        os.makedirs(os.path.join(self.repo, ".git", "hooks"))
        os.symlink(".git", os.path.join(self.repo, "meta"))
        self.pack("src/a.txt")
        for bad in ("meta/hooks/pre-commit", "sub/.git/config", ".GIT/x",
                    "src/a.txt/x.txt"):
            r = self.reply("@@@NB_FILE_<ID> %s\nx\n@@@NB_END_<ID>\n"
                           "@@@NB_DONE_<ID>\n" % bad)
            rc, out = run(self.work, "apply", "--reply", r)
            self.assertEqual(rc, 1, bad)
            self.assertIn("BAD_PATH", out, bad)

    def test_blank_edges_and_empty_results(self):
        self.write("src/b.txt", "a\n\nb\n")
        self.pack("src/b.txt", "src/a.txt")
        r = self.reply("@@@NB_EDIT_<ID> src/b.txt\n@@@NB_FIND_<ID>\na\n\n"
                       "@@@NB_WITH_<ID>\na\n@@@NB_END_<ID>\n"
                       "@@@NB_DONE_<ID>\n")
        rc, out = run(self.work, "apply", "--reply", r)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.read("src/b.txt"), "a\nb\n")
        self.pack("src/a.txt", rid="abc124")
        r = self.reply("@@@NB_FILE_<ID> src/a.txt\n@@@NB_END_<ID>\n"
                       "@@@NB_DONE_<ID>\n", rid="abc124")
        rc, out = run(self.work, "apply", "--reply", r)
        self.assertIn("EMPTY_FILE src/a.txt", out)

    def test_restore_order_and_reapply(self):
        self.pack("src/a.txt", rid="aaa111")
        ra = self.reply("@@@NB_EDIT_<ID> src/a.txt\n@@@NB_FIND_<ID>\ntwo\n"
                        "@@@NB_WITH_<ID>\n2\n@@@NB_END_<ID>\n"
                        "@@@NB_DONE_<ID>\n", rid="aaa111")
        rc, out = run(self.work, "apply", "--reply", ra)
        self.assertEqual(rc, 0, out)
        rc, out = run(self.work, "apply", "--id", "aaa111", "--reply", ra)
        self.assertIn("NB_APPLY_STOP: ALREADY_APPLIED", out)
        self.pack("src/a.txt", rid="bbb222")
        rc, out = run(self.work, "restore")  # last packed is bbb222
        self.assertEqual(rc, 0, out)
        self.assertIn("NB_RESTORE_OK id=aaa111", out)
        self.assertEqual(self.read("src/a.txt"), "one\ntwo\nthree\n")
        rc, out = run(self.work, "restore")
        self.assertIn("NB_RESTORE_STOP: NO_BACKUP", out)

    def test_restore_refuses_older_apply(self):
        for rid, old, new in (("aaa111", "two", "2"), ("bbb222", "three", "3")):
            self.pack("src/a.txt", rid=rid)
            r = self.reply("@@@NB_EDIT_<ID> src/a.txt\n@@@NB_FIND_<ID>\n%s\n"
                           "@@@NB_WITH_<ID>\n%s\n@@@NB_END_<ID>\n"
                           "@@@NB_DONE_<ID>\n" % (old, new), rid=rid)
            rc, out = run(self.work, "apply", "--id", rid, "--reply", r)
            self.assertEqual(rc, 0, out)
        rc, out = run(self.work, "restore", "--id", "aaa111")
        self.assertIn("RESTORE_OUT_OF_ORDER", out)
        self.assertEqual(self.read("src/a.txt"), "one\n2\n3\n")

    def test_files_from_twice_and_missing_warning(self):
        l1 = os.path.join(self.tmp.name, "l1.txt")
        l2 = os.path.join(self.tmp.name, "l2.txt")
        with open(l1, "w") as f:
            f.write("src/a.txt")  # no trailing newline
        with open(l2, "w") as f:
            f.write("src/big.txt\nsrc/none.txt\n")
        rc, out = run(self.work, "pack", "--repo", self.repo, "--task", "t",
                      "--files-from", l1, "--files-from", l2,
                      "--allow-missing")
        self.assertEqual(rc, 0, out)
        self.assertIn("WARNING     : src/none.txt", out)
        self.assertIn("2 files", out)

    def test_box_text_from_snapshot(self):
        snap = ('- heading "x" [level=1, ref=e2]\n'
                '- textbox "Ask" [ref=e24]: hello REQUEST ID: ab12\n\n'
                'second line\n'
                '- button "Send message" [ref=e5]\n'
                '  - generic "REQUEST ID: zz99" [ref=e9] clickable')
        self.assertEqual(nb.box_text(snap, "Ask"),
                         "hello REQUEST ID: ab12\n\nsecond line")
        self.assertEqual(nb.box_text('- textbox "Ask" [ref=e1]', "Ask"), "")
        self.assertIsNone(nb.box_text(snap, "Other"))

    def test_read_only_files_and_restore_all(self):
        rc, out = run(self.work, "pack", "--repo", self.repo, "--task", "t",
                      "--id", "aaa111", "--files", "src/a.txt", "src/big.txt",
                      "--ref-files", "src/big.txt")
        self.assertEqual(rc, 0, out)
        self.assertIn("2 files (1 read-only)", out)
        text = open(os.path.join(self.work, "req-aaa111.prompt.txt")).read()
        self.assertLess(text.index("@@@NB_SRC src/a.txt"),
                        text.index("Reference files (READ ONLY)"))
        self.assertLess(text.index("Reference files (READ ONLY)"),
                        text.index("@@@NB_SRC src/big.txt"))
        bad = self.reply("@@@NB_EDIT_<ID> src/big.txt\n@@@NB_FIND_<ID>\n"
                         "line 5\n@@@NB_WITH_<ID>\nx\n@@@NB_END_<ID>\n"
                         "@@@NB_FILE_<ID> src/a.txt\nnew\n@@@NB_END_<ID>\n"
                         "@@@NB_DONE_<ID>\n", rid="aaa111")
        rc, out = run(self.work, "apply", "--reply", bad)
        self.assertEqual(rc, 1)
        self.assertIn("READ_ONLY src/big.txt", out)
        self.assertIn("retry_task=", out)
        self.assertEqual(self.read("src/a.txt"), "one\ntwo\nthree\n")
        for rid, old, new in (("aaa111", "two", "2"), ("bbb222", "three", "3")):
            if rid != "aaa111":
                self.pack("src/a.txt", rid=rid)
            r = self.reply("@@@NB_EDIT_<ID> src/a.txt\n@@@NB_FIND_<ID>\n%s\n"
                           "@@@NB_WITH_<ID>\n%s\n@@@NB_END_<ID>\n"
                           "@@@NB_DONE_<ID>\n" % (old, new), rid=rid)
            rc, out = run(self.work, "apply", "--id", rid, "--reply", r)
            self.assertEqual(rc, 0, out)
        self.assertEqual(self.read("src/a.txt"), "one\n2\n3\n")
        rc, out = run(self.work, "restore", "--all")
        self.assertIn("NB_RESTORE_OK all=2", out)
        self.assertEqual(self.read("src/a.txt"), "one\ntwo\nthree\n")

    def test_model_word_match(self):
        self.assertTrue(nb.has_word("current mode Neon 4", "neon"))
        self.assertFalse(nb.has_word("current mode Neonlite", "neon"))

    def test_manual_selftest(self):
        rc, out = run(self.work, "selftest", "--manual")
        self.assertEqual(rc, 0, out)
        rid = out.strip().split("id=")[-1]
        good = ("````\n@@@NB_FILE_%s %s\n%s@@@NB_END_%s\n@@@NB_DONE_%s\n````\n"
                % (rid, nb.SELFTEST_FILE, nb.SELFTEST_CONTENT, rid, rid))
        r = os.path.join(self.tmp.name, "st.txt")
        open(r, "w").write(good)
        rc, out = run(self.work, "selftest-verify", "--id", rid, "--reply", r)
        self.assertIn("NB_SELFTEST_OK", out)
        open(r, "w").write(good.replace("\t", "    "))
        rc, out = run(self.work, "selftest-verify", "--id", rid, "--reply", r)
        self.assertIn("NB_SELFTEST_STOP: SELFTEST_MISMATCH tabs lost", out)


if __name__ == "__main__":
    unittest.main(warnings="ignore")
