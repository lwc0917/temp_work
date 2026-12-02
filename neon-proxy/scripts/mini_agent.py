#!/usr/bin/env python3
"""mini_agent: a very small coding agent for any OpenAI-compatible server.

It exists to check neon-proxy end to end, and as a fallback when no bigger
agent (OpenCode) is installed. It gives the model six tools that work inside
ONE folder (--repo) and loops until the model answers without a tool call.

  python3 mini_agent.py --repo /path/to/repo --task "..." \
      [--url http://127.0.0.1:8787/v1] [--allow-run] [--max-steps 30]

Python 3.8+, standard library only. Last line: NP_AGENT_OK or NP_AGENT_STOP.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request


class AgentError(Exception):
    pass


SYSTEM = """\
You are a careful coding agent working inside one project folder.
Use the tools to look at files before changing them. Paths are relative to
the project folder. Make the smallest change that does the task. When you are
done, answer in plain text with what you changed and what you checked."""


def S(desc):
    return {"type": "string", "description": desc}


def tool(name, desc, props, required):
    return {"type": "function", "function": {
        "name": name, "description": desc,
        "parameters": {"type": "object", "properties": props,
                       "required": required}}}


TOOLS = [
    tool("list_dir", "List the files and folders in a folder.",
         {"path": S("folder, '.' for the project folder")}, ["path"]),
    tool("read_file", "Read a text file. Returns its lines with numbers.",
         {"path": S("file path"),
          "start": {"type": "integer", "description": "first line, from 1"},
          "count": {"type": "integer", "description": "how many lines "
                    "(default 400)"}}, ["path"]),
    tool("search", "Search file contents with a regular expression.",
         {"pattern": S("Python regular expression"),
          "path": S("folder or file to search, default '.'")}, ["pattern"]),
    tool("write_file", "Create a file or replace its whole content.",
         {"path": S("file path"), "content": S("the complete new content")},
         ["path", "content"]),
    tool("edit_file", "Replace one exact piece of text in a file. old_text "
         "must occur exactly once.",
         {"path": S("file path"), "old_text": S("exact text to replace"),
          "new_text": S("text to put in its place")},
         ["path", "old_text", "new_text"]),
    tool("run_command", "Run a shell command in the project folder and "
         "return its output (for example the tests).",
         {"command": S("the command line")}, ["command"]),
]

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "build", "dist"}


def inside(repo, path):
    full = os.path.realpath(os.path.join(repo, path or "."))
    root = os.path.realpath(repo)
    if full != root and not full.startswith(root + os.sep):
        raise ValueError("path is outside the project folder: %s" % path)
    if ".git" in os.path.relpath(full, root).split(os.sep):
        raise ValueError("the .git folder is off limits")
    return full


def clip(text, limit=30000):
    if len(text) <= limit:
        return text
    return text[:limit] + "\n[... %d more characters cut ...]" % (len(text)
                                                                  - limit)


def run_tool(repo, name, a, allow_run):
    if name == "list_dir":
        full = inside(repo, a.get("path"))
        rows = []
        for n in sorted(os.listdir(full)):
            rows.append(n + ("/" if os.path.isdir(os.path.join(full, n))
                             else ""))
        return "\n".join(rows) or "(empty)"
    if name == "read_file":
        full = inside(repo, a["path"])
        with open(full, encoding="utf-8", errors="replace") as f:
            lines = f.read().split("\n")
        start = max(1, int(a.get("start") or 1))
        count = int(a.get("count") or 400)
        part = lines[start - 1:start - 1 + count]
        body = "\n".join("%5d  %s" % (start + i, l)
                         for i, l in enumerate(part))
        return clip("%s (lines %d-%d of %d)\n%s" % (
            a["path"], start, start + len(part) - 1, len(lines), body))
    if name == "search":
        full = inside(repo, a.get("path") or ".")
        rx = re.compile(a["pattern"])
        hits = []
        files = [full] if os.path.isfile(full) else []
        if not files:
            for d, dirs, names in os.walk(full):
                dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
                files += [os.path.join(d, n) for n in names]
        for fp in sorted(files):
            try:
                inside(repo, os.path.relpath(fp, repo))  # no links out
                with open(fp, encoding="utf-8") as f:
                    for i, l in enumerate(f, 1):
                        if rx.search(l):
                            hits.append("%s:%d: %s" % (
                                os.path.relpath(fp, repo), i, l.rstrip()[:200]))
                            if len(hits) >= 200:
                                return "\n".join(hits) + "\n[more hits cut]"
            except (UnicodeDecodeError, OSError, ValueError):
                continue
        return "\n".join(hits) or "(no match)"
    if name == "write_file":
        full = inside(repo, a["path"])
        os.makedirs(os.path.dirname(full), exist_ok=True)
        text = a["content"]
        if text and not text.endswith("\n"):
            text += "\n"
        with open(full, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        return "wrote %s (%d lines)" % (a["path"], text.count("\n"))
    if name == "edit_file":
        full = inside(repo, a["path"])
        with open(full, encoding="utf-8", newline="") as f:
            old = f.read()
        if old.count(a["old_text"]) == 0 and "\r\n" in old:
            # the file uses CRLF line ends; the model writes LF
            a = dict(a, old_text=a["old_text"].replace("\n", "\r\n"),
                     new_text=a["new_text"].replace("\n", "\r\n"))
        n = old.count(a["old_text"])
        if n != 1:
            return ("ERROR: old_text occurs %d times in %s; it must occur "
                    "exactly once. Read the file again and give more "
                    "surrounding lines." % (n, a["path"]))
        with open(full, "w", encoding="utf-8", newline="") as f:
            f.write(old.replace(a["old_text"], a["new_text"]))
        return "edited %s" % a["path"]
    if name == "run_command":
        if not allow_run:
            return ("ERROR: running commands is switched off for this "
                    "session. Finish without it and tell the user which "
                    "command to run.")
        try:
            p = subprocess.run(a["command"], shell=True, cwd=repo,
                               capture_output=True, text=True, timeout=600,
                               errors="replace")
        except subprocess.TimeoutExpired:
            return "ERROR: the command ran longer than 600 s and was stopped"
        return clip("exit code %d\n%s%s" % (p.returncode, p.stdout, p.stderr))
    return "ERROR: unknown tool %s" % name


def post(url, body, stream, timeout=1800):
    req = urllib.request.Request(
        url.rstrip("/") + "/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + (os.environ.get("NP_API_KEY")
                                               or "none")}, method="POST")
    try:
        r = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        raise AgentError("server said %d: %s" % (
            e.code, e.read().decode("utf-8", "replace")[:500]))
    except (urllib.error.URLError, OSError) as e:
        raise AgentError("cannot reach %s: %s" % (url, e))
    with r:
        if not stream:
            msg = json.loads(r.read().decode("utf-8"))["choices"][0]["message"]
            return msg.get("content") or "", msg.get("tool_calls") or []
        content, calls, ended = [], {}, False
        for raw in r:
            line = raw.decode("utf-8").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                ended = True
                break
            obj = json.loads(data)
            if obj.get("error"):
                raise AgentError(obj["error"].get("message") or "error")
            for ch in obj.get("choices") or []:
                ended = ended or bool(ch.get("finish_reason"))
                d = ch.get("delta") or {}
                if d.get("content"):
                    content.append(d["content"])
                for tc in d.get("tool_calls") or []:
                    c = calls.setdefault(tc.get("index", 0), {
                        "id": None, "type": "function",
                        "function": {"name": "", "arguments": ""}})
                    c["id"] = tc.get("id") or c["id"]
                    fn = tc.get("function") or {}
                    c["function"]["name"] += fn.get("name") or ""
                    c["function"]["arguments"] += fn.get("arguments") or ""
        if not ended:
            raise AgentError("the server closed the stream before the reply "
                             "was complete")
        return "".join(content), [calls[i] for i in sorted(calls)]


def run(url, model, repo, task, max_steps=30, stream=True, allow_run=False,
        quiet=True):
    def say(s):
        if not quiet:
            print(s, flush=True)

    tools = [t for t in TOOLS
             if allow_run or t["function"]["name"] != "run_command"]
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": task}]
    for step in range(1, max_steps + 1):
        content, calls = post(url, {"model": model, "messages": messages,
                                    "tools": tools, "stream": stream}, stream)
        msg = {"role": "assistant", "content": content}
        if calls:
            msg["tool_calls"] = calls
        messages.append(msg)
        if content.strip():
            say("  model: " + content.strip().replace("\n", "\n         "))
        if not calls:
            return content
        for c in calls:
            name = c["function"]["name"]
            try:
                a = json.loads(c["function"]["arguments"] or "{}")
                result = run_tool(repo, name, a, allow_run)
            except (ValueError, KeyError, OSError, TypeError, re.error) as e:
                a, result = {}, "ERROR: %s: %s" % (type(e).__name__, e)
            shown = {k: (v if len(str(v)) < 60 else str(v)[:57] + "...")
                     for k, v in a.items()}
            say("  step %d: %s %s -> %s" % (
                step, name, json.dumps(shown, ensure_ascii=False),
                result.split("\n")[0][:80]))
            messages.append({"role": "tool", "tool_call_id": c["id"],
                             "content": result})
    raise AgentError("no final answer after %d steps" % max_steps)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--url", default="http://127.0.0.1:8787/v1")
    p.add_argument("--model", default="neon")
    p.add_argument("--repo", required=True)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--task")
    g.add_argument("--task-file")
    p.add_argument("--max-steps", type=int, default=30)
    p.add_argument("--allow-run", action="store_true",
                   help="let the model run shell commands in the repo")
    p.add_argument("--no-stream", action="store_true")
    a = p.parse_args()
    if not os.path.isdir(a.repo):
        print("NP_AGENT_STOP: REPO_NOT_FOUND %s" % a.repo)
        return 1
    task = a.task
    if a.task_file:
        with open(a.task_file, encoding="utf-8") as f:
            task = f.read()
    try:
        final = run(a.url, a.model, a.repo, task, a.max_steps,
                    not a.no_stream, a.allow_run, quiet=False)
    except AgentError as e:
        print("NP_AGENT_STOP: %s" % e)
        return 1
    print("\n=== final answer ===\n%s\n" % final.strip())
    print("NP_AGENT_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
