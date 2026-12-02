#!/usr/bin/env python3
"""neon-proxy (np): let a coding agent use a chat-only model as its model.

A coding agent (OpenCode, or the small mini_agent.py next to this file) talks
to this program as if it were an OpenAI-compatible model server. This program
forwards each request to a chat-only model and translates the answer back:

  agent  --/v1/chat/completions-->  np.py  --->  backend
                                                   api     : Gemini Enterprise StreamAssist API
                                                   browser : the chat page in the Orca built-in browser
                                                   script  : fixed replies (tests only)

The chat model has no function calling here, so tool calls are written as
plain text in a strict line format and parsed by this program.

  doctor      check what is available on this machine
  api-ids     look for project / location / app ids in the open chat tab
  api-probe   try the StreamAssist API step by step and save what works
  serve       run the model server
  selftest    run a real tool loop through the server and check the result

Python 3.8+, standard library only. Every command ends with one status line:
  NP_<STEP>_OK ...      success
  NP_<STEP>_STOP: ...   stop and report this line to the user
"""
import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "1.0.0"
DEFAULT_WORK = "/tmp/neon-proxy"
MARK = "@@@NP_"
HERE = os.path.dirname(os.path.abspath(__file__))


class Stop(Exception):
    """Ends a command with NP_<STEP>_STOP."""


class BackendError(Exception):
    """The chat model could not be reached or did not answer usefully."""


class NotSent(BackendError):
    """Failed before anything was sent, so sending again is safe."""


LAST_LINE = [""]
PRINT_LOCK = threading.Lock()


def out(msg=""):
    with PRINT_LOCK:
        if msg:
            LAST_LINE[0] = msg.splitlines()[-1]
        print(msg, flush=True)


def work_dir(args):
    d = getattr(args, "work", None) or os.environ.get("NP_WORK") or DEFAULT_WORK
    os.makedirs(d, mode=0o700, exist_ok=True)
    if hasattr(os, "getuid"):
        if os.stat(d).st_uid != os.getuid():
            raise Stop("WORK_DIR_NOT_MINE %s belongs to another user" % d)
        os.chmod(d, 0o700)  # prompts and replies are kept here
    return d


def log_status(args):
    try:
        with open(os.path.join(work_dir(args), "status.log"), "a",
                  encoding="utf-8") as f:
            f.write("%s  %-9s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"),
                                        args.cmd, LAST_LINE[0]))
    except OSError:
        pass


def config_path():
    return os.environ.get("NP_CONFIG") or os.path.join(
        os.path.expanduser("~"), ".config", "neon-proxy", "api.json")


def load_config():
    p = config_path()
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def save_config(cfg):
    p = config_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def load_nb():
    """The browser driver lives in ../../neon-bridge/scripts/nb.py."""
    d = os.environ.get("NB_SCRIPTS") or os.path.normpath(
        os.path.join(HERE, "..", "..", "neon-bridge", "scripts"))
    if not os.path.exists(os.path.join(d, "nb.py")):
        raise Stop("NB_NOT_FOUND nb.py is not in %s (keep the neon-bridge "
                   "folder next to neon-proxy, or set NB_SCRIPTS)" % d)
    if d not in sys.path:
        sys.path.insert(0, d)
    import nb  # noqa
    return nb


# ================================================================ protocol
def new_id():
    return secrets.token_hex(3)


def mk(kind, rid):
    return "%s%s_%s" % (MARK, kind, rid)


PROTOCOL = """\
You are the model behind a coding agent. A PROGRAM reads your reply, not a
person. You cannot run anything yourself in this chat. To act, you write tool
calls in the text format below; the program runs them on the user's computer
and sends you the results in the next message. Do not use this chat's own
tools (web search, canvas, code execution, file creation) and do not pretend
that a tool ran.

=== REPLY FORMAT (strict, every reply) ===
Your whole reply is ONE code block fenced with FOUR backticks, with nothing
before or after it:

````text
@@@NP_BEGIN_<ID>
(text for the user; may be empty)
@@@NP_CALL_<ID> tool_name
@@@NP_ARG_<ID> first_parameter_name
value of the first parameter
@@@NP_ARG_<ID> second_parameter_name
value of the second parameter
@@@NP_END_<ID>
@@@NP_DONE_<ID>
````

Rules:
1. Each message from the program ends with a line "Reply id: ..." that gives
   six characters. Write those six characters in place of <ID> in every
   marker of that reply. Never write the letters <ID> themselves.
2. A value starts on the line after its ARG line and ends before the next
   line that starts with @@@NP_. Text values are written RAW: no quotes, no
   escaping, real line breaks, exact indentation. Values that are not text
   (number, true/false, list, object) are written as JSON.
3. One CALL...END block per tool call. Several blocks in one reply are fine
   when the calls do not depend on each other. After the last block, write
   the DONE line and stop; wait for the results.
4. When the task is finished, or you must ask the user something, reply with
   text only (no CALL block) between BEGIN and DONE.
5. Use only the tools listed below, with exactly their parameter names, and
   give every required parameter.
6. The DONE line is always the last line inside the code block.
"""

NO_TOOLS = "No tools are available in this conversation. Reply with text only."


def flatten(content):
    """OpenAI message content (string or list of parts) -> text."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    parts = []
    for p in content:
        if isinstance(p, str):
            parts.append(p)
        elif isinstance(p, dict):
            if p.get("type") in ("text", "input_text", "output_text"):
                parts.append(p.get("text") or "")
            else:
                parts.append("[%s omitted: this bridge passes text only]"
                             % (p.get("type") or "part"))
    return "\n".join(parts)


def tool_list(body):
    tools = []
    for t in body.get("tools") or []:
        if isinstance(t, dict) and t.get("type") == "function" \
                and isinstance(t.get("function"), dict):
            tools.append(t["function"])
    return tools


def kind_of(schema):
    t = (schema or {}).get("type")
    if isinstance(t, list):
        t = [x for x in t if x != "null"]
        t = t[0] if len(t) == 1 else None
    return t


def render_tools(tools):
    if not tools:
        return NO_TOOLS
    blocks = []
    for t in tools:
        params = t.get("parameters") or {}
        props = params.get("properties") or {}
        req = set(params.get("required") or [])
        lines = ["--- tool: %s ---" % t.get("name")]
        if t.get("description"):
            lines.append(str(t["description"]).strip())
        if props:
            lines.append("parameters:")
        else:
            lines.append("parameters: none")
        for name, sch in props.items():
            sch = sch if isinstance(sch, dict) else {}
            k = kind_of(sch)
            head = "  %s (%s, %s)" % (name, "text" if k == "string" else
                                      (k or "any") + ", write as JSON",
                                      "required" if name in req else "optional")
            if sch.get("description"):
                head += ": " + str(sch["description"]).strip()
            lines.append(head)
            extra = {x: sch[x] for x in sch if x not in ("type", "description")}
            if extra:
                lines.append("    schema: " + json.dumps(extra,
                                                         ensure_ascii=False))
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


CLIP = [30000]  # longest tool result passed on, in characters (0 = no cut)


def clip(text):
    n = CLIP[0]
    if not n or len(text) <= n:
        return text
    head, tail = n * 2 // 3, n // 3
    return ("%s\n[... the bridge cut %d characters here; ask for a narrower "
            "result if you need them ...]\n%s"
            % (text[:head], len(text) - head - tail, text[-tail:]))


def render_message(m):
    role = m.get("role")
    text = flatten(m.get("content"))
    if role == "tool":
        text = clip(text)
        return "[tool result, call %s]\n%s\n[end of tool result]" % (
            m.get("tool_call_id") or "?", text)
    if role == "assistant":
        parts = ["[assistant]"]
        if text.strip():
            parts.append(text)
        for c in m.get("tool_calls") or []:
            fn = c.get("function") or {}
            parts.append("[assistant called tool %s, call %s, arguments as "
                         "JSON]\n%s" % (fn.get("name"), c.get("id") or "?",
                                        fn.get("arguments") or "{}"))
        return "\n".join(parts)
    return "[%s]\n%s" % (role or "user", text)


def render_first(messages, tools, rid):
    system = [flatten(m.get("content")) for m in messages
              if m.get("role") in ("system", "developer")]
    rest = [m for m in messages if m.get("role") not in ("system", "developer")]
    parts = [PROTOCOL, "=== TOOLS ===", render_tools(tools)]
    if system:
        parts += ["=== INSTRUCTIONS FROM THE AGENT PROGRAM ===",
                  "(Where these instructions talk about calling tools or "
                  "functions, do it with the reply format above.)",
                  "\n\n".join(system)]
    parts += ["=== CONVERSATION SO FAR ===",
              "\n\n".join(render_message(m) for m in rest),
              "=== YOUR TURN ===",
              "Answer the last message now, in the strict reply format.",
              "Reply id: %s" % rid]
    return "\n\n".join(parts) + "\n"


def render_delta(new_messages, rid):
    parts = ["\n\n".join(render_message(m) for m in new_messages),
             "Continue. Same strict reply format (one four-backtick code "
             "block, BEGIN ... DONE), with the new id in every marker.",
             "Reply id: %s" % rid]
    return "\n\n".join(parts) + "\n"


def render_repair(problems, rid):
    return ("The program could not use your last reply:\n- %s\n\n"
            "Send the COMPLETE reply again in the strict reply format (one "
            "four-backtick code block; @@@NP_BEGIN, optional @@@NP_CALL / "
            "@@@NP_ARG / @@@NP_END blocks, then @@@NP_DONE as the last line), "
            "with the new id in every marker.\n\nReply id: %s\n"
            % ("\n- ".join(problems), rid))


def strip_fence(text):
    lines = text.strip().split("\n")
    if lines and re.match(r"^`{3,}", lines[0]):
        lines = lines[1:]
    if lines and re.match(r"^`{3,}\s*$", lines[-1]):
        lines = lines[:-1]
    return "\n".join(lines).strip()


def trim_value(lines):
    while lines and not lines[-1].strip():
        lines = lines[:-1]
    return "\n".join(lines)


def coerce(name, raw, schema, problems, call):
    k = kind_of(schema)
    if k == "string":
        return raw
    text = raw.strip()
    if k in ("integer", "number", "boolean", "array", "object"):
        if k == "boolean" and text.lower() in ("true", "false"):
            return text.lower() == "true"
        try:
            return json.loads(text)
        except ValueError:
            problems.append("tool %s: parameter %s must be JSON (%s) but was: "
                            "%s" % (call, name, k, text[:80]))
            return None
    try:  # type not stated: JSON if it parses, else text
        return json.loads(text)
    except ValueError:
        return raw


def finish_call(cur, tools, problems, calls, rid):
    name = cur["name"]
    tool = tools.get(name) if tools is not None else None
    if tools is not None and tool is None:
        problems.append("unknown tool %r (available: %s)"
                        % (name, ", ".join(sorted(tools)) or "none"))
        return
    params = (tool or {}).get("parameters") or {}
    props = params.get("properties") or {}
    args = {}
    pre = "\n".join(cur["pre"]).strip()
    if pre and not cur["args"]:
        try:
            obj = json.loads(strip_fence(pre))
        except ValueError:
            obj = None
        if not isinstance(obj, dict):
            problems.append("tool %s: text after the CALL line must be "
                            "@@@NP_ARG lines" % name)
            return
        args = obj
    elif pre:
        problems.append("tool %s: unexpected text between the CALL line and "
                        "the first ARG line" % name)
        return
    else:
        for pname, lines in cur["args"].items():
            if props and pname not in props:
                problems.append("tool %s has no parameter %r (parameters: %s)"
                                % (name, pname, ", ".join(props)))
                continue
            args[pname] = coerce(pname, trim_value(lines),
                                 props.get(pname) or {}, problems, name)
    for r in params.get("required") or []:
        if r not in args:
            problems.append("tool %s: required parameter %r is missing"
                            % (name, r))
    calls.append({"id": "call_%s_%d" % (rid, len(calls) + 1),
                  "type": "function",
                  "function": {"name": name,
                               "arguments": json.dumps(args,
                                                       ensure_ascii=False)}})


def parse_reply(text, rid, tools, lenient=False):
    """Returns (content, calls, problems). tools: {name: function} or None.

    lenient: the text is exactly one reply (API). A reply without any marker
    is then taken as plain text. Otherwise (text scraped from a page) the
    BEGIN and DONE lines are needed to find the reply at all.
    """
    begin, done = mk("BEGIN", rid), mk("DONE", rid)
    call_m, arg_m, end_m = mk("CALL", rid), mk("ARG", rid), mk("END", rid)
    lines = text.replace("\r\n", "\n").replace(" ", " ").split("\n")
    dones = [i for i, l in enumerate(lines) if l.strip() == done]
    if not dones:
        if lenient and MARK not in text:
            return strip_fence(text), [], []
        if lenient and not any(mk(k, rid) in text
                               for k in ("BEGIN", "CALL", "ARG", "END")):
            return None, [], ["the markers do not carry the reply id %s" % rid]
        return None, [], ["no %s line (the reply must end with it)" % done]
    d = dones[-1]
    begins = [i for i in range(d) if lines[i].strip() == begin]
    if begins:
        seg = lines[begins[-1] + 1:d]
    elif lenient:
        seg = lines[:d]
        if seg and re.match(r"^`{3,}", seg[0]):
            seg = seg[1:]
    else:
        return None, [], ["no %s line" % begin]
    content, calls, problems = [], [], []
    cur, arg = None, None
    for l in seg:
        s = l.strip()
        if s == call_m or s.startswith(call_m + " "):
            if cur is not None:
                problems.append("tool %s: no @@@NP_END line before the next "
                                "CALL" % cur["name"])
            cur, arg = {"name": s[len(call_m):].strip(), "pre": [],
                        "args": {}}, None
            if not cur["name"]:
                problems.append("a CALL line has no tool name")
                cur = None
        elif s == arg_m or s.startswith(arg_m + " "):
            if cur is None:
                problems.append("an ARG line is outside a CALL block")
                continue
            arg = s[len(arg_m):].strip()
            if not arg:
                problems.append("tool %s: an ARG line has no parameter name"
                                % cur["name"])
                arg = None
                continue
            cur["args"][arg] = []
        elif s == end_m:
            if cur is None:
                continue  # a stray END after text is harmless
            finish_call(cur, tools, problems, calls, rid)
            cur, arg = None, None
        elif s.startswith(MARK) and (cur is None or arg is None):
            problems.append("unexpected marker line %r (wrong id or unknown "
                            "marker)" % s[:60])
        elif cur is None:
            content.append(l)
        elif arg is None:
            cur["pre"].append(l)
        else:
            cur["args"][arg].append(l)
    if cur is not None:
        problems.append("tool %s: no @@@NP_END line" % cur["name"])
    return "\n".join(content).strip(), calls, problems


# ============================================================ conversations
def fingerprint(m):
    role = m.get("role")
    if role == "assistant":
        return "assistant"
    h = hashlib.sha256()
    h.update((role or "").encode())
    h.update(b"\0" + (m.get("tool_call_id") or "").encode())
    h.update(b"\0" + flatten(m.get("content")).encode("utf-8", "replace"))
    return h.hexdigest()


class Conversations:
    """Remembers which chat holds which message history, so that only the new
    messages are sent when an agent comes back with a longer history."""

    def __init__(self, limit):
        self.limit = limit
        self.items = []  # newest last: {"seen": [...], "tools": str, "handle"}

    def match(self, messages, tools_key):
        fps = [fingerprint(m) for m in messages]
        for conv in reversed(self.items):
            n = len(conv["seen"])
            if conv["tools"] != tools_key or len(fps) < n + 2:
                continue
            if fps[:n] != conv["seen"] or fps[n] != "assistant":
                continue
            ids = [c.get("id") for c in messages[n].get("tool_calls") or []]
            if ids != conv["call_ids"]:
                continue  # another chat produced this assistant turn
            new = messages[n + 1:]
            if any(m.get("role") in ("assistant", "system", "developer")
                   for m in new):
                continue
            return conv, new
        return None, None

    def save(self, conv, messages, tools_key, handle, call_ids=()):
        if conv in self.items:
            self.items.remove(conv)
        self.items.append({"seen": [fingerprint(m) for m in messages],
                           "tools": tools_key, "handle": handle,
                           "call_ids": list(call_ids)})
        del self.items[:-self.limit]

    def clear(self):
        self.items = []


# ================================================================= backends
class ScriptBackend:
    """Fixed replies, for tests. fn(text, rid, turn) -> reply text."""
    lenient = True
    live = 8

    def __init__(self, fn):
        self.fn = fn
        self.sent = []

    def open(self):
        return {"turn": 0}

    def can_continue(self, handle):
        return True

    def send(self, handle, text, rid):
        self.sent.append(text)
        handle["turn"] += 1
        return [self.fn(text, rid, handle["turn"])]


API_HOSTS = {"global": "discoveryengine.googleapis.com",
             "us": "us-discoveryengine.googleapis.com",
             "eu": "eu-discoveryengine.googleapis.com"}


class ApiBackend:
    """Gemini Enterprise StreamAssist API."""
    lenient = True
    live = 8

    def __init__(self, cfg):
        for k in ("project", "location", "engine"):
            if not cfg.get(k):
                raise Stop("API_NOT_CONFIGURED %s is missing (run: np.py "
                           "api-probe --project .. --location .. --engine ..)"
                           % k)
        self.cfg = cfg
        self.token, self.token_at = None, 0
        host = cfg.get("host") or API_HOSTS.get(cfg["location"]) \
            or "%s-discoveryengine.googleapis.com" % cfg["location"]
        self.parent = ("projects/%s/locations/%s/collections/%s/engines/%s"
                       % (cfg["project"], cfg["location"],
                          cfg.get("collection") or "default_collection",
                          cfg["engine"]))
        self.root = host if "://" in host else "https://%s" % host
        self.version = cfg.get("api_version") or "v1"
        self.url = self.assist_url(self.version)
        self.attach_over = int(cfg.get("attach_over") or 0)
        self.dump = None  # set to a file path to keep the last raw reply

    def assist_url(self, version):
        return "%s/%s/%s/assistants/%s:streamAssist" % (
            self.root, version, self.parent,
            self.cfg.get("assistant") or "default_assistant")

    def get_token(self, fresh=False):
        env = os.environ.get("NP_TOKEN")
        if env:
            return env.strip()
        if self.token and not fresh and time.time() - self.token_at < 1500:
            return self.token
        cmd = self.cfg.get("token_cmd") or "gcloud auth print-access-token"
        try:
            p = subprocess.run(cmd, shell=True, capture_output=True, text=True,
                               timeout=60)
        except subprocess.TimeoutExpired:
            raise BackendError("TOKEN_FAILED the token command timed out")
        tok = p.stdout.strip()
        if p.returncode != 0 or not tok:
            raise BackendError("TOKEN_FAILED `%s` gave no token: %s"
                               % (cmd, (p.stderr or "").strip()[:200]))
        self.token, self.token_at = tok, time.time()
        return tok

    def post(self, url, body, timeout=900):
        last = None
        for attempt in range(2):
            headers = {"Authorization": "Bearer " + self.get_token(attempt > 0),
                       "Content-Type": "application/json"}
            if self.cfg.get("quota_project"):
                headers["X-Goog-User-Project"] = self.cfg["quota_project"]
            req = urllib.request.Request(
                url, data=json.dumps(body).encode("utf-8"), headers=headers,
                method="POST")
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    raw = r.read().decode("utf-8", "replace")
                if self.dump:
                    write_text(self.dump, raw)
                return json_stream(raw)
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "replace")
                try:
                    detail = json.loads(detail)
                    if isinstance(detail, list):
                        detail = detail[0]
                    detail = (detail.get("error") or {}).get("message") \
                        or json.dumps(detail)
                except (ValueError, AttributeError, IndexError):
                    pass
                last = BackendError("API_HTTP_%d %s" % (e.code,
                                                        str(detail)[:400]))
                if e.code == 401 and attempt == 0 \
                        and not os.environ.get("NP_TOKEN"):
                    continue
                raise last
            except (urllib.error.URLError, OSError) as e:
                raise BackendError("API_UNREACHABLE %s" % str(e)[:200])
            except ValueError:
                raise BackendError("API_BAD_JSON the reply was not JSON")
        raise BackendError("API_HTTP_401 the token was refused twice")

    def open(self):
        return {"session": None}

    def can_continue(self, handle):
        return bool(handle.get("session"))  # no session name = no memory

    def assist(self, text, session=None, model="config", attach=None):
        """One question. attach: None = by size (attach_over), True/False."""
        url = self.url
        body = {"query": {"text": text}}
        if session:
            body["session"] = session
        if attach is None:
            attach = bool(self.attach_over) and len(text) > self.attach_over
        if attach:
            # Long prompts go in as a session file (v1alpha, Preview).
            name = "np-%s.txt" % new_id()
            up = self.post("%s/v1alpha/%s:addContextFile" % (
                self.root, session or (self.parent + "/sessions/-")),
                {"fileName": name, "mimeType": "text/plain",
                 "fileContents": base64.b64encode(
                     text.encode("utf-8")).decode("ascii")}, timeout=300)
            up = up[0] if up else {}
            if not up.get("fileId") or not up.get("session"):
                raise BackendError("API_ATTACH_FAILED no fileId in the reply")
            m = re.findall(r"Reply id: ([0-9a-f]{6})", text)
            body = {"session": up["session"], "fileIds": [up["fileId"]],
                    "query": {"text": "Follow the instructions in the "
                              "attached file %s exactly.%s" % (
                                  name, " Reply id: " + m[-1] if m else "")}}
            url = self.assist_url("v1alpha")
        mid = self.cfg.get("model") if model == "config" else model
        if mid:
            body["generationSpec"] = {"modelId": mid}
        return read_assist(self.post(url, body))

    def send(self, handle, text, rid):
        res = self.assist(text, handle.get("session"))
        if res["session"]:
            handle["session"] = res["session"]
        if not res["text"].strip():
            raise BackendError("API_EMPTY_ANSWER state=%s %s"
                               % (res["state"], res["why"]))
        return [res["text"]]


def json_stream(raw):
    """A JSON array, one JSON object, or objects one after another -> list."""
    raw = raw.strip()
    try:
        data = json.loads(raw)
        return data if isinstance(data, list) else [data]
    except ValueError:
        pass
    items, dec, i = [], json.JSONDecoder(), 0
    while i < len(raw):
        if raw[i] in " \r\n\t,[]":
            i += 1
            continue
        if raw.startswith("data:", i):
            i += 5
            continue
        obj, i = dec.raw_decode(raw, i)
        items.append(obj)
    return items


def read_assist(chunks):
    """StreamAssist reply (a list of chunks) -> {text, session, state, why}."""
    text, session, state, why = [], None, None, []
    for ch in chunks:
        if not isinstance(ch, dict):
            continue
        if ch.get("error"):
            raise BackendError("API_ERROR %s" % str(
                (ch["error"] or {}).get("message") or ch["error"])[:400])
        info = ch.get("sessionInfo") or {}
        session = info.get("session") or session
        ans = ch.get("answer") or {}
        state = ans.get("state") or state
        for k in ("assistSkippedReasons", "customerPolicyEnforcementResult"):
            if ans.get(k):
                why.append("%s=%s" % (k, json.dumps(ans[k])[:200]))
        for rep in ans.get("replies") or []:
            content = ((rep or {}).get("groundedContent") or {}).get("content") \
                or {}
            if content.get("thought"):
                continue
            if isinstance(content.get("text"), str):
                text.append(content["text"])
            for part in content.get("parts") or []:  # tolerate the other shape
                if isinstance(part, dict) and not part.get("thought") \
                        and isinstance(part.get("text"), str):
                    text.append(part["text"])
    return {"text": "".join(text), "session": session, "state": state,
            "why": " ".join(why)}


class BrowserBackend:
    """The chat page in the Orca built-in browser, driven through nb.py."""
    lenient = False
    live = 1  # one tab, so one chat at a time

    def __init__(self, work, timeout, stall, load_wait=60):
        self.nb = load_nb()
        self.work, self.timeout, self.stall = work, timeout, stall
        self.load_wait = load_wait

    def call(self, fn, *a):
        try:
            return fn(*a)
        except self.nb.Stop as e:
            raise BackendError(str(e))

    def open(self):
        nb = self.nb
        self.call(nb.cmd_start, argparse.Namespace(
            work=self.work, url=None, model=None, model_menu=None,
            load_wait=self.load_wait))
        return {"page": nb.load_cfg(self.work).get("page")}

    def can_continue(self, handle):
        return True

    def send(self, handle, text, rid):
        self.submitting = False
        try:
            return self._send(text, rid)
        except self.nb.Stop as e:
            if self.submitting:
                raise BackendError(str(e))
            raise NotSent(str(e))

    def _box_name(self, page, cfg):
        """Name of the prompt box now. Chat pages often rename the box once
        a conversation has started; then the only text box on the page is
        taken instead of the saved name."""
        nb = self.nb
        items, _ = nb.snapshot_refs(page)
        boxes = [i["name"] for i in items if i["role"] == cfg["input_role"]]
        if cfg["input_name"] in boxes:
            return cfg["input_name"]
        if len(boxes) == 1:
            out("input box   : now named %r (saved name %r not on the page)"
                % (boxes[0], cfg["input_name"]))
            return boxes[0]
        raise nb.Stop("ELEMENT_NOT_UNIQUE role=%s name=%r; the page shows %d "
                      "such element(s): %s" % (cfg["input_role"],
                                               cfg["input_name"], len(boxes),
                                               boxes[:5]))

    def _send(self, text, rid):
        nb = self.nb
        cfg = dict(nb.need_cfg(self.work))
        page = cfg["page"]
        done = mk("DONE", rid)
        if nb.page_probe(page, done)["found"]:
            raise nb.Stop("MARKER_ALREADY_ON_PAGE id=%s" % rid)
        nb.check_model(cfg)
        ppath = os.path.join(self.work, "np-%s.txt" % rid)
        write_text(ppath, text)
        cfg["input_name"] = self._box_name(page, cfg)
        if cfg.get("upload_name"):
            if cfg.get("upload_menu"):
                menu = nb.find_ref(page, "button", cfg["upload_menu"])
                nb.orca(["click", "--page", page, "--element", menu])
            up = nb.find_ref(page, cfg.get("upload_role") or "any",
                             cfg["upload_name"])
            nb.orca(["upload", "--page", page, "--element", up, "--files",
                     ppath])
            typed = ("Follow the instructions in the attached file %s "
                     "exactly. Reply id: %s" % (os.path.basename(ppath), rid))
        else:
            typed = text
        box = nb.find_ref(page, cfg["input_role"], cfg["input_name"])
        nb.orca(["fill", "--page", page, "--element", box, "--value-stdin"],
                stdin_text=typed)
        self.submitting = True
        nb.do_submit(self.work, cfg, "Reply id: %s" % rid)
        # Counted after sending: the page may echo the prompt, and a prompt
        # can itself contain marker-like text from files.
        others = self._probe(page, done)["others"]
        self._wait(page, done, others, len(text))
        data = nb.page_texts(page)
        cands = ["\n".join(data.get("pre") or []), data.get("body") or "",
                 "\n".join(data.get("shadow") or [])]
        return [c for c in cands if done in c] or cands[:1]

    def _probe(self, page, done):
        """found: our DONE line is on the page. others: how many finished
        replies with any id the page shows. size: amount of page text."""
        nb = self.nb
        expr = nb.JS_DEEP % (
            "(() => { const t = pres.join('\\n') + body + shadow.join('\\n');"
            " return {found: t.includes(%s), others: (t.match("
            "/@@@NP_DONE_[0-9a-f]{6}/g) || []).length, size: t.length}; })()"
            % json.dumps(done))
        try:
            return json.loads(nb.page_eval(page, expr))
        except (TypeError, ValueError):
            raise nb.Stop("PAGE_READ_FAILED")

    def _wait(self, page, done, others, sent_chars):
        nb = self.nb
        start = time.time()
        last_size, last_change, found_size, found_polls = -1, time.time(), \
            None, 0
        while True:
            pr = self._probe(page, done)
            now = time.time()
            found_polls = found_polls + 1 if pr["found"] else 0
            if found_polls >= 5:
                return  # the page keeps ticking (a timer); the reply is in
            if (not pr["found"] and pr["others"] > others
                    and pr["size"] == last_size and now - last_change > 8):
                raise nb.Stop(
                    "WRONG_ID_REPLY the model answered with another reply id, "
                    "so it did not see the end of the prompt (%d chars). The "
                    "page probably cut the prompt; use attachment mode "
                    "(nb.py setup --upload-name ...) or a smaller agent "
                    "prompt" % sent_chars)
            if pr["size"] != last_size:
                last_size, last_change = pr["size"], now
                found_size = pr["size"] if pr["found"] else None
            elif pr["found"] and found_size == pr["size"]:
                return
            elif pr["found"]:
                found_size = pr["size"]
            if not pr["found"] and now - last_change > self.stall:
                raise nb.Stop("NO_DONE_MARKER the page stopped changing for "
                              "%d s without %s" % (self.stall, done))
            if now - start > self.timeout:
                raise nb.Stop("WAIT_TIMEOUT after %d s" % self.timeout)
            time.sleep(2)


# =================================================================== engine
class ProxyError(Exception):
    def __init__(self, status, message):
        Exception.__init__(self, message)
        self.status = status


class Engine:
    def __init__(self, backend, work, history="delta", repairs=2,
                 model_name="neon"):
        self.backend, self.work = backend, work
        self.history, self.repairs = history, repairs
        self.model_name = model_name
        self.convs = Conversations(backend.live)
        self.lock = threading.Lock()
        self.count = 0

    def complete(self, body):
        messages = body.get("messages")
        if not isinstance(messages, list) or not messages:
            raise ProxyError(400, "messages is missing or empty")
        tools = tool_list(body)
        by_name = {t.get("name"): t for t in tools}
        tools_key = hashlib.sha256(json.dumps(
            tools, sort_keys=True).encode()).hexdigest()
        with self.lock:
            try:
                return self._complete(messages, tools, by_name, tools_key)
            except ProxyError:
                raise
            except Exception as e:  # never leave a half-used chat behind
                self.convs.clear()
                out("internal error: %r" % e)
                raise ProxyError(500, "internal error: %r" % e)

    def _complete(self, messages, tools, by_name, tools_key):
        self.count += 1
        n, rid = self.count, new_id()
        conv, new = (None, None)
        if self.history == "delta":
            conv, new = self.convs.match(messages, tools_key)
        if conv is not None and not self.backend.can_continue(conv["handle"]):
            conv = None  # that chat cannot be continued: send everything
        try:
            if conv is None:
                if self.backend.live == 1:
                    self.convs.clear()
                handle = self.backend.open()
                text = render_first(messages, tools, rid)
                kind = "new chat"
            else:
                handle = conv["handle"]
                text = render_delta(new, rid)
                kind = "same chat"
            out("[%03d] %s, %d message(s), prompt %d chars, id %s"
                % (n, kind, len(messages), len(text), rid))
            content, calls, problems = None, [], []
            for attempt in range(self.repairs + 1):
                self._log(n, rid, "prompt", text)
                t0 = time.time()
                try:
                    cands = self.backend.send(handle, text, rid)
                except NotSent as e:
                    if conv is None or attempt:
                        raise
                    # The running chat no longer takes input. Nothing was
                    # sent, so open a new chat with the whole history, and
                    # stop trying to continue chats from now on.
                    out("[%03d] could not continue the chat (%s); opening a "
                        "new chat with the full history, and doing so from "
                        "now on" % (n, str(e)[:120]))
                    self.history, conv = "full", None
                    self.convs.clear()
                    handle = self.backend.open()
                    text = render_first(messages, tools, rid)
                    self._log(n, rid, "prompt", text)
                    cands = self.backend.send(handle, text, rid)
                self._log(n, rid, "reply", "\n\n=====\n\n".join(cands))
                best = None
                for c in cands:
                    got = parse_reply(c, rid, by_name, self.backend.lenient)
                    if not got[2]:
                        best = got
                        break
                    if best is None or len(got[2]) < len(best[2]):
                        best = got
                content, calls, problems = best
                out("[%03d] reply after %d s: %d chars of text, %d tool "
                    "call(s)%s" % (n, time.time() - t0, len(content or ""),
                                   len(calls), "" if not problems else
                                   ", PROBLEM: " + problems[0]))
                if not problems:
                    break
                rid = new_id()
                if self.backend.can_continue(handle):
                    text = render_repair(problems, rid)
                else:  # the model will not remember: ask again in full
                    text = ("An earlier attempt at this request could not be "
                            "used:\n- %s\n\n%s" % ("\n- ".join(problems),
                                                    render_first(messages,
                                                                 tools, rid)))
            if problems:
                self.convs.clear()
                raise ProxyError(502, "the model did not follow the reply "
                                 "format after %d tries: %s"
                                 % (self.repairs + 1, "; ".join(problems)))
        except BackendError as e:
            self.convs.clear()
            out("[%03d] backend error: %s" % (n, e))
            raise ProxyError(502, str(e))
        self.convs.save(conv, messages, tools_key, handle,
                        [c["id"] for c in calls])
        return {"content": content or "", "tool_calls": calls,
                "prompt_chars": len(text)}

    def _log(self, n, rid, kind, text):
        try:
            write_text(os.path.join(self.work, "turns", "%04d-%s.%s.txt"
                                    % (n, rid, kind)), text)
        except OSError:
            pass


# ============================================================== HTTP server
def completion_json(model, res, stream_chunk=None):
    msg = {"role": "assistant", "content": res["content"] or None}
    if res["tool_calls"]:
        msg["tool_calls"] = res["tool_calls"]
    return {"id": "chatcmpl-" + secrets.token_hex(8),
            "object": "chat.completion", "created": int(time.time()),
            "model": model,
            "choices": [{"index": 0, "message": msg, "finish_reason":
                         "tool_calls" if res["tool_calls"] else "stop"}],
            "usage": usage_of(res)}


def usage_of(res):
    p = res["prompt_chars"] // 4
    c = (len(res["content"] or "") + sum(len(t["function"]["arguments"])
                                         for t in res["tool_calls"])) // 4
    return {"prompt_tokens": p, "completion_tokens": c, "total_tokens": p + c}


def make_handler(engine, api_key):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *a):
            pass

        def _json(self, status, obj):
            data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _error(self, status, message):
            self._json(status, {"error": {"message": message,
                                          "type": "neon_proxy_error"}})

        def _auth(self):
            if not api_key:
                return True
            return self.headers.get("Authorization") == "Bearer " + api_key

        def do_GET(self):
            path = self.path.split("?")[0].rstrip("/")
            if path in ("/health", ""):
                return self._json(200, {"ok": True, "version": VERSION})
            if path.endswith("/models"):
                return self._json(200, {"object": "list", "data": [
                    {"id": engine.model_name, "object": "model",
                     "owned_by": "neon-proxy"}]})
            self._error(404, "unknown path " + self.path)

        def do_POST(self):
            path = self.path.split("?")[0].rstrip("/")
            try:
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n).decode("utf-8"))
            except ValueError:
                return self._error(400, "the request body is not JSON")
            if not isinstance(body, dict):
                return self._error(400, "the request body must be an object")
            if "json" not in (self.headers.get("Content-Type") or "").lower():
                return self._error(415, "Content-Type must be "
                                   "application/json")
            if not self._auth():
                return self._error(401, "wrong or missing API key")
            if not path.endswith("/chat/completions"):
                return self._error(404, "only /v1/chat/completions is "
                                   "supported (not %s)" % path)
            model = body.get("model") or engine.model_name
            if not body.get("stream"):
                try:
                    res = engine.complete(body)
                except ProxyError as e:
                    return self._error(e.status, str(e))
                return self._json(200, completion_json(model, res))
            self._stream(body, model)

        def _stream(self, body, model):
            box = {}

            def work():
                try:
                    box["res"] = engine.complete(body)
                except ProxyError as e:
                    box["err"] = str(e)
                except Exception as e:  # keep the server alive
                    box["err"] = "internal error: %r" % e

            th = threading.Thread(target=work, daemon=True)
            th.start()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            cid = "chatcmpl-" + secrets.token_hex(8)
            created = int(time.time())

            def chunk(delta, finish=None, extra=None):
                obj = {"id": cid, "object": "chat.completion.chunk",
                       "created": created, "model": model,
                       "choices": [{"index": 0, "delta": delta,
                                    "finish_reason": finish}]}
                if extra:
                    obj.update(extra)
                return "data: %s\n\n" % json.dumps(obj, ensure_ascii=False)

            try:
                self._w(chunk({"role": "assistant", "content": ""}))
                while th.is_alive():
                    th.join(10)
                    if th.is_alive():
                        self._w(": waiting for the chat model\n\n")
                if "err" in box:
                    self._w("data: %s\n\n" % json.dumps(
                        {"error": {"message": box["err"],
                                   "type": "neon_proxy_error"}}))
                    self._w("data: [DONE]\n\n")
                    return
                res = box["res"]
                if res["content"]:
                    self._w(chunk({"content": res["content"]}))
                for i, c in enumerate(res["tool_calls"]):
                    self._w(chunk({"tool_calls": [dict(c, index=i)]}))
                self._w(chunk({}, "tool_calls" if res["tool_calls"]
                              else "stop"))
                if (body.get("stream_options") or {}).get("include_usage"):
                    obj = {"id": cid, "object": "chat.completion.chunk",
                           "created": created, "model": model, "choices": [],
                           "usage": usage_of(res)}
                    self._w("data: %s\n\n" % json.dumps(obj))
                self._w("data: [DONE]\n\n")
            except (BrokenPipeError, ConnectionResetError):
                out("client went away before the reply was ready")

        def _w(self, s):
            self.wfile.write(s.encode("utf-8"))
            self.wfile.flush()

    return Handler


def start_server(engine, host, port, api_key=None):
    srv = ThreadingHTTPServer((host, port), make_handler(engine, api_key))
    srv.daemon_threads = True
    return srv


# ================================================================= commands
def make_backend(args, work):
    kind = args.backend
    CLIP[0] = max(0, getattr(args, "clip", CLIP[0]))
    if kind == "api":
        cfg = load_config()
        for k in ("project", "location", "engine", "model", "api_host",
                  "api_version", "token_cmd", "quota_project"):
            v = getattr(args, k, None)
            if v is not None:
                cfg["host" if k == "api_host" else k] = v
        return ApiBackend(cfg)
    if kind == "browser":
        return BrowserBackend(work, args.timeout, args.stall)
    raise Stop("UNKNOWN_BACKEND %s" % kind)


def cmd_doctor(args):
    out("np.py       : %s" % VERSION)
    out("python      : %s" % sys.version.split()[0])
    if sys.version_info < (3, 8):
        raise Stop("PYTHON_TOO_OLD need 3.8+")
    try:
        nb = load_nb()
        out("nb.py       : %s" % nb.VERSION)
        try:
            out("orca cli    : %s" % nb.orca_bin())
            browser = "yes"
        except nb.Stop as e:
            out("orca cli    : not found (%s)" % e)
            browser = "no"
        prof = nb.load_profile()
        out("chat profile: %s" % (("url=%s mode=%s model=%s" % (
            prof.get("url"), "attach" if prof.get("upload_name") else "type",
            prof.get("model_pick"))) if prof else "none yet"))
    except Stop as e:
        out("nb.py       : %s" % e)
        browser = "no"
    gcloud = shutil.which("gcloud")
    out("gcloud      : %s" % (gcloud or "not found"))
    cfg = load_config()
    out("api config  : %s" % (("%s / %s / %s model=%s" % (
        cfg.get("project"), cfg.get("location"), cfg.get("engine"),
        cfg.get("model") or "(default)")) if cfg else "none yet"))
    out("NP_DOCTOR_OK browser=%s gcloud=%s token_env=%s api_config=%s" % (
        browser, "yes" if gcloud else "no",
        "yes" if os.environ.get("NP_TOKEN") else "no",
        "yes" if cfg.get("engine") else "no"))


IDS_JS = ("JSON.stringify({href: location.href, urls: performance."
          "getEntriesByType('resource').map(e => e.name).filter(n => "
          "/engines\\/|discoveryengine|locations\\//.test(n)).slice(-200)})")
IDS_RE = re.compile(r"projects/([^/?#]+)/locations/([^/?#]+)/collections/"
                    r"([^/?#]+)/engines/([^/?#:]+)")


def cmd_api_ids(args):
    nb = load_nb()
    try:
        tabs = nb.orca(["tab", "list"]).get("tabs") or []
        found = {}
        for t in tabs:
            page = t.get("browserPageId") or t.get("id")
            if args.page and page != args.page:
                continue
            try:
                raw = nb.page_eval(page, IDS_JS)
                data = json.loads(raw or "{}")
            except (nb.Stop, ValueError):
                continue
            for u in [data.get("href") or ""] + (data.get("urls") or []):
                m = IDS_RE.search(u)
                if m:
                    found[m.groups()] = found.get(m.groups(), 0) + 1
    except nb.Stop as e:
        raise Stop(str(e))
    if not found:
        raise Stop("IDS_NOT_FOUND the open tabs show no address with "
                   "projects/../locations/../engines/.. (open the chat page, "
                   "send one message by hand, run this again; otherwise ask "
                   "the administrator for project, location and app id)")
    for (proj, loc, coll, eng), n in sorted(found.items(),
                                            key=lambda kv: -kv[1]):
        out("project=%s location=%s collection=%s engine=%s (seen %d times)"
            % (proj, loc, coll, eng, n))
    out("NP_IDS_OK found=%d" % len(found))


def cmd_api_probe(args):
    cfg = load_config()
    for k in ("project", "location", "engine", "api_host", "api_version",
              "token_cmd", "quota_project"):
        v = getattr(args, k, None)
        if v is not None:
            cfg["host" if k == "api_host" else k] = v
    cfg.pop("model", None)
    cfg.pop("attach_over", None)
    api = ApiBackend(cfg)
    api.dump = os.path.join(work_dir(args), "probe-last-reply.json")
    out("endpoint    : %s" % api.url)
    try:
        tok = api.get_token()
    except BackendError as e:
        raise Stop(str(e))
    out("P1 token    : OK (%d chars, from %s)" % (
        len(tok), "NP_TOKEN" if os.environ.get("NP_TOKEN") else "token command"))
    word = "kiwi" + secrets.token_hex(2)
    try:
        r = api.assist("Remember this word: %s. Reply with just: OK" % word)
    except BackendError as e:
        raise Stop(str(e))
    if not r["text"].strip():
        raise Stop("API_EMPTY_ANSWER state=%s %s (the raw reply is in %s; "
                   "it stays on this machine)" % (r["state"], r["why"],
                                                  api.dump))
    out("P2 basic    : OK state=%s session=%s reply=%r" % (
        r["state"], "yes" if r["session"] else "no", r["text"].strip()[:60]))
    save_config(cfg)
    res = {"session": "no", "model": "not-tested", "large": "no",
           "format": "no"}
    if r["session"]:
        try:
            r2 = api.assist("Which word did I ask you to remember? Reply "
                            "with just the word.", r["session"])
            res["session"] = "yes" if word in r2["text"] else "no"
            out("P3 session  : %s reply=%r" % (res["session"].upper(),
                                               r2["text"].strip()[:60]))
        except BackendError as e:
            out("P3 session  : FAILED %s" % e)
    else:
        out("P3 session  : NO (the reply carried no session name)")
    accepted = None
    for mid in args.model or []:
        try:
            rm = api.assist("Reply with just: OK", None, model=mid)
            ok = bool(rm["text"].strip())
            out("P4 model    : %s -> %s reply=%r" % (
                mid, "ACCEPTED" if ok else "EMPTY", rm["text"].strip()[:40]))
            if ok and accepted is None:
                accepted = mid
        except BackendError as e:
            out("P4 model    : %s -> REJECTED %s" % (mid, str(e)[:200]))
    if args.model:
        res["model"] = accepted or "rejected"
        if accepted:
            cfg["model"] = accepted
            save_config(cfg)
    tail = "pear" + secrets.token_hex(2)
    filler = "\n".join("line %05d of filler text for a size test" % i
                       for i in range(args.large_chars // 42))
    big = ("%s\n\nThe secret word is %s. Reply with just the secret word."
           % (filler, tail))
    for way, attach in (("yes", False), ("attach", True)):
        try:
            rl = api.assist(big, attach=attach)
            hit = tail in rl["text"]
            out("P5 large    : %s as %s (%d chars) reply=%r" % (
                "OK" if hit else "NO", "a file" if attach else "plain text",
                len(big), rl["text"].strip()[:40]))
            if hit:
                res["large"] = way
                break
        except BackendError as e:
            out("P5 large    : FAILED as %s: %s" % (
                "a file" if attach else "plain text", str(e)[:200]))
    if res["large"] == "attach":
        cfg["attach_over"] = 20000
        save_config(cfg)
    rid = new_id()
    tool = {"name": "read_file", "description": "Read a text file.",
            "parameters": {"type": "object", "properties": {
                "path": {"type": "string", "description": "file path"}},
                "required": ["path"]}}
    try:
        rf = api.assist(render_first([{"role": "user", "content":
                                       "Read the file notes.txt."}],
                                     [tool], rid))
        content, calls, problems = parse_reply(rf["text"], rid,
                                               {"read_file": tool}, True)
        good = (not problems and len(calls) == 1 and json.loads(
            calls[0]["function"]["arguments"]).get("path") == "notes.txt")
        res["format"] = "yes" if good else "no"
        out("P6 format   : %s%s" % (res["format"].upper(), "" if good else
                                    " problems=%s reply=%r" % (
                                        problems, rf["text"][:200])))
    except BackendError as e:
        out("P6 format   : FAILED %s" % str(e)[:200])
    out("saved       : %s" % config_path())
    out("NP_PROBE_OK basic=yes session=%s model=%s large=%s format=%s"
        % (res["session"], res["model"], res["large"], res["format"]))


def cmd_serve(args):
    work = work_dir(args)
    backend = make_backend(args, work)
    engine = Engine(backend, work, args.history, args.repairs, args.name)
    try:
        srv = start_server(engine, args.host, args.port, args.api_key)
    except OSError as e:
        raise Stop("PORT_IN_USE cannot listen on %s:%d (%s)"
                   % (args.host, args.port, e))
    write_text(os.path.join(work, "serve.pid"), "%d\n" % os.getpid())
    out("backend     : %s (history: %s)" % (args.backend, args.history))
    out("turn files  : %s/turns" % work)
    out("NP_SERVE_OK listening on http://%s:%d/v1 (model name: %s)"
        % (args.host, srv.server_address[1], args.name))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        out("stopped")


SELFTEST_FILE = "out_sample.py"
SELFTEST_CONTENT = ('def greet(name):\n'
                    '    """Say "hi" with a \\\\ backslash."""\n'
                    "    if name:\n"
                    "        return 'hi, ' + name\n"
                    "    return {'a': [1, 2], 'b': \"x\\ty\"}\n")


def cmd_selftest(args):
    sys.path.insert(0, HERE)
    import mini_agent
    work = work_dir(args)
    backend = make_backend(args, work)
    engine = Engine(backend, work, args.history, args.repairs, "neon")
    srv = start_server(engine, "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:%d/v1" % srv.server_address[1]
    repo = tempfile.mkdtemp(prefix="np-selftest-")
    word = "plum" + secrets.token_hex(3)
    write_text(os.path.join(repo, "notes.txt"), word + "\n")
    try:
        out("step 1      : read a file with a tool, answer from its content")
        final = mini_agent.run(url, "neon", repo,
                               "Read the file notes.txt with the read_file "
                               "tool. Then answer with exactly one line: "
                               "SECRET=<the word in that file>",
                               max_steps=6, stream=True, quiet=False)
        if "SECRET=" + word not in final:
            raise Stop("SELFTEST_READ_FAILED expected SECRET=%s, final "
                       "answer was: %r" % (word, final[:200]))
        if args.quick:
            out("NP_SELFTEST_OK steps=1 (quick)")
            return
        out("step 2      : write a file whose text needs exact quoting")
        mini_agent.run(url, "neon", repo,
                       "Create the file %s with the write_file tool. Its "
                       "content must be exactly these %d lines, character "
                       "for character:\n\n%s\nThen say DONE."
                       % (SELFTEST_FILE, SELFTEST_CONTENT.count("\n"),
                          SELFTEST_CONTENT),
                       max_steps=6, stream=False, quiet=False)
        path = os.path.join(repo, SELFTEST_FILE)
        got = open(path, encoding="utf-8").read() if os.path.exists(path) \
            else None
        if got is None or got.rstrip("\n") != SELFTEST_CONTENT.rstrip("\n"):
            raise Stop("SELFTEST_WRITE_FAILED the written file differs "
                       "(wrote: %r)" % (got if got is None else got[:300]))
        out("NP_SELFTEST_OK steps=2")
    except mini_agent.AgentError as e:
        raise Stop("SELFTEST_AGENT_FAILED %s" % e)
    finally:
        srv.shutdown()
        shutil.rmtree(repo, ignore_errors=True)


def build_parser():
    p = argparse.ArgumentParser(prog="np.py", description=__doc__.split(
        "\n")[0])
    p.add_argument("--work", help="work folder (default %s)" % DEFAULT_WORK)
    sub = p.add_subparsers(dest="cmd")

    def api_flags(s):
        s.add_argument("--project")
        s.add_argument("--location", help="global, us or eu")
        s.add_argument("--engine", help="the app id")
        s.add_argument("--api-host", dest="api_host",
                       help="API host name, if not the usual one")
        s.add_argument("--api-version", dest="api_version",
                       help="v1 (default) or v1alpha")
        s.add_argument("--token-cmd", dest="token_cmd",
                       help="command that prints an access token")
        s.add_argument("--quota-project", dest="quota_project")

    def run_flags(s):
        s.add_argument("--backend", required=True, choices=["api", "browser"])
        s.add_argument("--model", help="api: model id to ask for")
        s.add_argument("--history", choices=["delta", "full"],
                       default="delta", help="delta: keep one chat and send "
                       "only new messages; full: a new chat with the whole "
                       "history every time")
        s.add_argument("--repairs", type=int, default=2)
        s.add_argument("--clip", type=int, default=30000,
                       help="cut tool results longer than this many "
                       "characters (0 = never)")
        s.add_argument("--timeout", type=int, default=1200)
        s.add_argument("--stall", type=int, default=300)
        api_flags(s)

    sub.add_parser("doctor")
    s = sub.add_parser("api-ids")
    s.add_argument("--page")
    s = sub.add_parser("api-probe")
    api_flags(s)
    s.add_argument("--model", action="append",
                   help="model id to try (repeatable)")
    s.add_argument("--large-chars", dest="large_chars", type=int,
                   default=60000)
    s = sub.add_parser("serve")
    run_flags(s)
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8787)
    s.add_argument("--name", default="neon", help="model name shown to agents")
    s.add_argument("--api-key", dest="api_key")
    s = sub.add_parser("selftest")
    run_flags(s)
    s.add_argument("--quick", action="store_true", help="step 1 only")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    if not args.cmd:
        build_parser().print_help()
        return 2
    step = args.cmd.replace("api-", "").upper()
    fn = {"doctor": cmd_doctor, "api-ids": cmd_api_ids,
          "api-probe": cmd_api_probe, "serve": cmd_serve,
          "selftest": cmd_selftest}[args.cmd]
    try:
        fn(args)
        code = 0
    except Stop as e:
        out("NP_%s_STOP: %s" % (step, e))
        code = 1
    except BackendError as e:
        out("NP_%s_STOP: %s" % (step, e))
        code = 1
    log_status(args)
    return code


if __name__ == "__main__":
    sys.exit(main())
