#!/usr/bin/env python3
"""Offline tests for np.py and mini_agent.py. Run: python3 tests/test_np.py"""
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import mini_agent  # noqa: E402
import np  # noqa: E402

np.out = lambda msg="": None

READ = {"name": "read_file", "description": "Read a file.",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"}, "start": {"type": "integer"}},
            "required": ["path"]}}
WRITE = {"name": "write_file", "description": "Write a file.",
         "parameters": {"type": "object", "properties": {
             "path": {"type": "string"}, "content": {"type": "string"},
             "flags": {"type": "array", "items": {"type": "string"}},
             "force": {"type": "boolean"}},
             "required": ["path", "content"]}}
TOOLS = {"read_file": READ, "write_file": WRITE}


def reply(rid, *body, fence=True):
    lines = ["@@@NP_BEGIN_" + rid] + list(body) + ["@@@NP_DONE_" + rid]
    text = "\n".join(lines)
    return "````text\n%s\n````" % text if fence else text


def call(rid, name, **args):
    rows = ["@@@NP_CALL_%s %s" % (rid, name)]
    for k, v in args.items():
        rows += ["@@@NP_ARG_%s %s" % (rid, k), v]
    return rows + ["@@@NP_END_" + rid]


def args_of(c):
    return json.loads(c["function"]["arguments"])


class ParseTest(unittest.TestCase):
    def test_text_only(self):
        c, calls, p = np.parse_reply(reply("abc123", "All done.", "Bye."),
                                     "abc123", TOOLS)
        self.assertEqual((c, calls, p), ("All done.\nBye.", [], []))

    def test_raw_multiline_value_keeps_quotes_and_indent(self):
        code = 'def f():\n    return "a\\\\b" + \'c\'\n\n# end'
        text = reply("abc123", "Writing.", *call(
            "abc123", "write_file", path="a/b.py", content=code + "\n\n"))
        c, calls, p = np.parse_reply(text, "abc123", TOOLS)
        self.assertEqual(p, [])
        self.assertEqual(c, "Writing.")
        self.assertEqual(args_of(calls[0]), {"path": "a/b.py",
                                             "content": code})
        self.assertEqual(calls[0]["function"]["name"], "write_file")

    def test_json_values_for_non_text(self):
        text = reply("abc123", *call("abc123", "write_file", path="x",
                                     content="y", flags='["a", "b"]',
                                     force="True"))
        _, calls, p = np.parse_reply(text, "abc123", TOOLS)
        self.assertEqual(p, [])
        self.assertEqual(args_of(calls[0])["flags"], ["a", "b"])
        self.assertIs(args_of(calls[0])["force"], True)

    def test_bad_json_value_is_a_problem(self):
        text = reply("abc123", *call("abc123", "read_file", path="x",
                                     start="ten"))
        _, _, p = np.parse_reply(text, "abc123", TOOLS)
        self.assertTrue(p and "must be JSON" in p[0])

    def test_two_calls(self):
        text = reply("abc123", *(call("abc123", "read_file", path="a")
                                 + call("abc123", "read_file", path="b",
                                        start="5")))
        _, calls, p = np.parse_reply(text, "abc123", TOOLS)
        self.assertEqual(p, [])
        self.assertEqual([args_of(c) for c in calls],
                         [{"path": "a"}, {"path": "b", "start": 5}])
        self.assertNotEqual(calls[0]["id"], calls[1]["id"])

    def test_missing_required_unknown_tool_unknown_param(self):
        for body, word in (
                (call("abc123", "write_file", path="x"), "required"),
                (call("abc123", "delete_all", path="x"), "unknown tool"),
                (call("abc123", "read_file", path="x", nope="1"),
                 "no parameter")):
            _, _, p = np.parse_reply(reply("abc123", *body), "abc123", TOOLS)
            self.assertTrue(p and word in p[0], (word, p))

    def test_missing_end_and_wrong_id(self):
        body = call("abc123", "read_file", path="x")[:-1]
        _, _, p = np.parse_reply(reply("abc123", *body), "abc123", TOOLS)
        self.assertTrue(p and "NP_END" in p[0])
        body = ["@@@NP_CALL_ffffff read_file"]
        _, _, p = np.parse_reply(reply("abc123", *body), "abc123", TOOLS)
        self.assertTrue(p and "unexpected marker" in p[0])

    def test_no_done_strict_and_lenient(self):
        self.assertTrue(np.parse_reply("just prose", "abc123", TOOLS)[2])
        c, calls, p = np.parse_reply("```\njust prose\n```", "abc123", TOOLS,
                                     lenient=True)
        self.assertEqual((c, calls, p), ("just prose", [], []))
        cut = "@@@NP_BEGIN_abc123\nhalf"
        self.assertTrue(np.parse_reply(cut, "abc123", TOOLS, True)[2])
        other = reply("zzzzzz", "x")
        self.assertTrue(np.parse_reply(other, "abc123", TOOLS, True)[2])

    def test_json_object_after_call_line_is_accepted(self):
        body = ["@@@NP_CALL_abc123 read_file", '{"path": "q.txt"}',
                "@@@NP_END_abc123"]
        _, calls, p = np.parse_reply(reply("abc123", *body), "abc123", TOOLS)
        self.assertEqual(p, [])
        self.assertEqual(args_of(calls[0]), {"path": "q.txt"})

    def test_last_reply_on_a_page_wins(self):
        page = "\n".join(["chat page", reply("abc123", "first", fence=False),
                          "something", reply("abc123", "second", fence=False),
                          "footer"])
        self.assertEqual(np.parse_reply(page, "abc123", TOOLS)[0], "second")

    def test_prompt_never_holds_a_finished_marker(self):
        msgs = [{"role": "system", "content": "sys"},
                {"role": "user", "content": "do it"}]
        text = np.render_first(msgs, [READ], "abc123")
        self.assertNotIn("@@@NP_DONE_abc123", text)
        self.assertTrue(text.rstrip().endswith("Reply id: abc123"))
        self.assertIn("read_file", text)
        self.assertIn("path (text, required)", text)
        self.assertIn("No tools are available",
                      np.render_first(msgs, [], "abc123"))
        self.assertNotIn("@@@NP_DONE_abc123",
                         np.render_repair(["x"], "abc123"))


def u(text):
    return {"role": "user", "content": text}


def a(text, calls=None):
    m = {"role": "assistant", "content": text}
    if calls:
        m["tool_calls"] = calls
    return m


def t(cid, text):
    return {"role": "tool", "tool_call_id": cid, "content": text}


class ConversationTest(unittest.TestCase):
    def test_longer_history_continues_the_same_chat(self):
        cv = np.Conversations(4)
        first = [u("task")]
        cv.save(None, first, "k", {"h": 1})
        nxt = first + [a("", [{"id": "c1"}]), t("c1", "result")]
        self.assertEqual(cv.match(nxt, "k"), (None, None))  # not our call
        cv.save(None, first, "k", {"h": 1}, ["c1"])
        conv, new = cv.match(nxt, "k")
        self.assertEqual(conv["handle"], {"h": 1})
        self.assertEqual(new, [t("c1", "result")])

    def test_changed_history_or_tools_starts_over(self):
        cv = np.Conversations(4)
        cv.save(None, [u("task")], "k", {"h": 1})
        self.assertEqual(cv.match([u("task")], "k"), (None, None))
        self.assertEqual(cv.match([u("other"), a("x"), u("y")], "k"),
                         (None, None))
        self.assertEqual(cv.match([u("task"), a("x"), u("y")], "k2"),
                         (None, None))
        self.assertEqual(cv.match([u("task"), u("x"), u("y")], "k"),
                         (None, None))

    def test_limit_drops_the_oldest(self):
        cv = np.Conversations(1)
        cv.save(None, [u("one")], "k", 1)
        cv.save(None, [u("two")], "k", 2)
        self.assertEqual(cv.match([u("one"), a("x"), u("y")], "k"),
                         (None, None))
        self.assertEqual(cv.match([u("two"), a("x"), u("y")], "k")[0]
                         ["handle"], 2)


def rid_of(text):
    import re
    return re.findall(r"Reply id: ([0-9a-f]{6})", text)[-1]


class EngineTest(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.mkdtemp(prefix="np-test-")
        self.addCleanup(shutil.rmtree, self.work, True)

    def body(self, messages):
        return {"messages": messages, "tools": [
            {"type": "function", "function": READ}]}

    def test_delta_and_repair(self):
        def model(text, rid, turn):
            if turn == 1:
                return reply(rid, *call(rid, "read_file", path="n.txt"))
            if turn == 2:
                return "sorry, here is prose with @@@NP_BEGIN_%s only" % rid
            return reply(rid, "The word is kiwi.")

        be = np.ScriptBackend(model)
        eng = np.Engine(be, self.work)
        msgs = [u("read n.txt")]
        r1 = eng.complete(self.body(msgs))
        self.assertEqual(len(r1["tool_calls"]), 1)
        msgs += [a("", r1["tool_calls"]), t(r1["tool_calls"][0]["id"], "kiwi")]
        r2 = eng.complete(self.body(msgs))
        self.assertEqual(r2["content"], "The word is kiwi.")
        self.assertEqual(len(be.sent), 3)
        self.assertIn("REPLY FORMAT", be.sent[0])
        self.assertNotIn("REPLY FORMAT", be.sent[1])   # only the new part
        self.assertIn("kiwi", be.sent[1])
        self.assertIn("could not use your last reply", be.sent[2])
        self.assertTrue(os.listdir(os.path.join(self.work, "turns")))

    def test_gives_up_after_repairs(self):
        eng = np.Engine(np.ScriptBackend(
            lambda text, rid, turn: "@@@NP_BEGIN_%s cut" % rid), self.work,
            repairs=1)
        with self.assertRaises(np.ProxyError):
            eng.complete(self.body([u("x")]))

    def test_long_tool_result_is_cut_in_the_middle(self):
        old = np.CLIP[0]
        self.addCleanup(np.CLIP.__setitem__, 0, old)
        np.CLIP[0] = 300
        text = np.render_delta([t("c1", "HEAD" + "x" * 5000 + "TAIL")],
                               "abc123")
        self.assertIn("HEAD", text)
        self.assertIn("TAIL", text)
        self.assertIn("the bridge cut 4708 characters", text)
        self.assertLess(len(text), 900)

    def test_marker_like_lines_inside_a_value_are_content(self):
        text = reply("abc123", *call(
            "abc123", "write_file", path="doc.md",
            content="see:\n  @@@NP_BEGIN_<ID>\n@@@NP_DONE_ffffff\nend"))
        _, calls, p = np.parse_reply(text, "abc123", TOOLS)
        self.assertEqual(p, [])
        self.assertIn("@@@NP_DONE_ffffff", args_of(calls[0])["content"])

    def test_chat_without_memory_gets_everything_again(self):
        class NoMemory(np.ScriptBackend):
            def can_continue(self, handle):
                return False

        def model(text, rid, turn):
            if len(be.sent) == 2:
                return "@@@NP_BEGIN_%s broken" % rid
            return reply(rid, "ok")

        be = NoMemory(model)
        eng = np.Engine(be, self.work)
        eng.complete(self.body([u("one")]))
        eng.complete(self.body([u("one"), a("ok"), u("two")]))
        self.assertEqual(len(be.sent), 3)
        self.assertIn("REPLY FORMAT", be.sent[1])   # not a bare delta
        self.assertIn("REPLY FORMAT", be.sent[2])   # repair repeats it all
        self.assertIn("earlier attempt", be.sent[2])

    def test_follow_up_that_cannot_be_sent_moves_to_a_new_chat(self):
        class Fussy(np.ScriptBackend):
            def send(self, handle, text, rid):
                if handle["turn"] >= 1:
                    raise np.NotSent("ELEMENT_NOT_UNIQUE")
                return np.ScriptBackend.send(self, handle, text, rid)

        be = Fussy(lambda text, rid, turn: reply(rid, "ok"))
        eng = np.Engine(be, self.work)
        eng.complete(self.body([u("one")]))
        r = eng.complete(self.body([u("one"), a("ok"), u("two")]))
        self.assertEqual(r["content"], "ok")
        self.assertIn("REPLY FORMAT", be.sent[1])
        self.assertIn("[assistant]\nok", be.sent[1])
        self.assertEqual(eng.history, "full")
        eng.complete(self.body([u("one"), a("ok"), u("two"), a("ok"),
                                u("three")]))
        self.assertEqual(len(be.sent), 3)

    def test_full_history_mode_always_opens_a_new_chat(self):
        be = np.ScriptBackend(lambda text, rid, turn: reply(rid, "ok"))
        eng = np.Engine(be, self.work, history="full")
        eng.complete(self.body([u("one")]))
        eng.complete(self.body([u("one"), a("ok"), u("two")]))
        self.assertIn("REPLY FORMAT", be.sent[1])
        self.assertIn("[assistant]\nok", be.sent[1])


class ServerAgentTest(unittest.TestCase):
    """mini_agent -> HTTP -> np server -> scripted model, with real files."""

    def setUp(self):
        self.work = tempfile.mkdtemp(prefix="np-test-")
        self.repo = tempfile.mkdtemp(prefix="np-repo-")
        self.addCleanup(shutil.rmtree, self.work, True)
        self.addCleanup(shutil.rmtree, self.repo, True)
        with open(os.path.join(self.repo, "notes.txt"), "w") as f:
            f.write("mango\n")

        def model(text, rid, turn):
            if turn == 1:
                return reply(rid, "Looking.", *call(rid, "read_file",
                                                    path="notes.txt"))
            if turn == 2:
                assert "mango" in text, text
                return reply(rid, *call(rid, "write_file", path="sub/o.py",
                                        content='x = "mango"\nif x:\n    y = 1'))
            return reply(rid, "SECRET=mango")

        eng = np.Engine(np.ScriptBackend(model), self.work)
        self.srv = np.start_server(eng, "127.0.0.1", 0, api_key=None)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.url = "http://127.0.0.1:%d/v1" % self.srv.server_address[1]

    def check(self, stream):
        final = mini_agent.run(self.url, "neon", self.repo, "go",
                               stream=stream)
        self.assertEqual(final, "SECRET=mango")
        with open(os.path.join(self.repo, "sub", "o.py")) as f:
            self.assertEqual(f.read(), 'x = "mango"\nif x:\n    y = 1\n')

    def test_stream(self):
        self.check(True)

    def test_no_stream(self):
        self.check(False)

    def test_agent_stays_inside_the_repo(self):
        for bad in ("../x", "/etc/passwd", ".git/config"):
            with self.assertRaises(ValueError):
                mini_agent.inside(self.repo, bad)
        self.assertIn("switched off", mini_agent.run_tool(
            self.repo, "run_command", {"command": "id"}, False))


class FakeAssist(BaseHTTPRequestHandler):
    seen = []
    mode = "array"

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeAssist.seen.append((self.path, body, dict(self.headers)))
        if self.path.endswith(":addContextFile"):
            data = {"session": "projects/p/locations/global/collections/"
                    "default_collection/engines/e/sessions/777",
                    "fileId": "f1"}
        elif (body.get("generationSpec") or {}).get("modelId") == "bad":
            self.send_response(400)
            self.end_headers()
            self.wfile.write(json.dumps([{"error": {
                "message": "Model bad is not supported"}}]).encode())
            return
        else:
            def part(text, thought=False):
                c = {"role": "model", "text": text}
                if thought:
                    c["thought"] = True
                return {"answer": {"state": "IN_PROGRESS", "replies": [
                    {"groundedContent": {"content": c}}]}}
            data = [part("thinking...", True), part("Hel"), part("lo"),
                    {"answer": {"state": "SUCCEEDED"}, "sessionInfo": {
                        "session": body.get("session") or "projects/p/"
                        "locations/global/collections/default_collection/"
                        "engines/e/sessions/123"}}]
        raw = json.dumps(data)
        if FakeAssist.mode == "lines" and isinstance(data, list):
            raw = "\n".join(json.dumps(d) for d in data)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(raw.encode())


class ApiTest(unittest.TestCase):
    def setUp(self):
        FakeAssist.seen, FakeAssist.mode = [], "array"
        self.srv = HTTPServer(("127.0.0.1", 0), FakeAssist)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        os.environ["NP_TOKEN"] = "tok"
        self.addCleanup(os.environ.pop, "NP_TOKEN", None)
        self.cfg = {"project": "p", "location": "global", "engine": "e",
                    "host": "http://127.0.0.1:%d" % self.srv.server_address[1]}

    def test_text_session_model_and_thoughts(self):
        api = np.ApiBackend(dict(self.cfg, model="neon-x"))
        h = api.open()
        self.assertEqual(api.send(h, "hi", "abc123"), ["Hello"])
        self.assertTrue(h["session"].endswith("/sessions/123"))
        api.send(h, "again", "abc124")
        path, body, headers = FakeAssist.seen[0]
        self.assertEqual(path, "/v1/projects/p/locations/global/collections/"
                         "default_collection/engines/e/assistants/"
                         "default_assistant:streamAssist")
        self.assertEqual(body, {"query": {"text": "hi"},
                                "generationSpec": {"modelId": "neon-x"}})
        self.assertEqual(headers["Authorization"], "Bearer tok")
        self.assertTrue(FakeAssist.seen[1][1]["session"].endswith("/123"))

    def test_objects_one_after_another(self):
        FakeAssist.mode = "lines"
        api = np.ApiBackend(self.cfg)
        self.assertEqual(api.assist("hi")["text"], "Hello")

    def test_rejected_model_is_reported(self):
        api = np.ApiBackend(self.cfg)
        with self.assertRaises(np.BackendError) as cm:
            api.assist("hi", model="bad")
        self.assertIn("API_HTTP_400", str(cm.exception))
        self.assertIn("not supported", str(cm.exception))

    def test_long_prompt_goes_in_as_a_file(self):
        api = np.ApiBackend(dict(self.cfg, attach_over=50))
        h = api.open()
        api.send(h, "x" * 100 + "\nReply id: abc123\n", "abc123")
        (p1, b1, _), (p2, b2, _) = FakeAssist.seen
        self.assertTrue(p1.startswith("/v1alpha/") and
                        p1.endswith("/sessions/-:addContextFile"))
        self.assertEqual(b1["mimeType"], "text/plain")
        self.assertTrue(p2.startswith("/v1alpha/"))
        self.assertEqual(b2["fileIds"], ["f1"])
        self.assertTrue(b2["session"].endswith("/sessions/777"))
        self.assertIn("Reply id: abc123", b2["query"]["text"])
        self.assertTrue(h["session"].endswith("/sessions/777"))


if __name__ == "__main__":
    unittest.main()
