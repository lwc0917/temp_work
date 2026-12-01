#!/usr/bin/env python3
"""neon-bridge (nb): use a chat-only LLM as the "brain" of a local coding loop.

The chat model (for example Gemini 4 Neon in Gemini Enterprise chat) cannot
touch files. This tool does the mechanical parts around it:

  pack    build one prompt text from a task + source files
  send    put the prompt into the chat page (Orca built-in browser)
  wait    wait until the reply is complete
  read    save the reply text
  ask     send + wait + read in one command
  check   parse the reply and show what would change (writes nothing)
  apply   write the files from the reply into the repo (with backup)
  restore undo one apply
  model   choose a model in the page's model picker
  start   open/reuse the chat tab, fresh chat, saved setup, model -> ready
  run     pack + ask + check in one command (--apply also writes)
  setup / pages / inputs / doctor / selftest   helpers

Python 3.8+, standard library only. Every command ends with one status line:
  NB_<STEP>_OK ...      success
  NB_<STEP>_STOP: ...   stop and report this line to the user
  NB_<STEP>_NEED ...    (check/apply) the model asked for more files
  NB_SELFTEST_PACKED    (selftest --manual) waiting for a pasted reply
"""
import argparse
import difflib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time

VERSION = "1.0.0"
DEFAULT_WORK = "/tmp/neon-bridge"
MARK = "@@@NB_"
MAX_CHARS_DEFAULT = 300000
SELFTEST_FILE = "nb_selftest_sample.txt"
SELFTEST_CONTENT = (
    "def f(a, b):\n"
    "    if a < b and b > 0:\n"
    "\treturn a * b  # tab-indented line\n"
    "    s = \"<b>bold</b> & 'quote' _under_ *star* `tick`\"\n"
    "\n"
    "        return s  # 8 spaces before return\n"
    "```\n"
    "three backticks above and below\n"
    "```\n"
    "한글 줄 = OK\n"
    "last line\n"
)


class Stop(Exception):
    """Raised to end a command with NB_<STEP>_STOP."""


LAST_LINE = [""]


def out(msg=""):
    if msg:
        LAST_LINE[0] = msg.splitlines()[-1]
    print(msg, flush=True)


def log_status(args):
    """Append the final status line to <work>/status.log (no file contents)."""
    try:
        d = getattr(args, "work", None) or os.environ.get("NB_WORK") \
            or DEFAULT_WORK
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "status.log"), "a", encoding="utf-8") as f:
            f.write("%s  %-9s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"),
                                        args.cmd, LAST_LINE[0]))
    except OSError:
        pass


# ----------------------------------------------------------------- work dir
def work_dir(args):
    d = args.work or os.environ.get("NB_WORK") or DEFAULT_WORK
    os.makedirs(d, exist_ok=True)
    return d


def cfg_path(work):
    return os.path.join(work, "config.json")


def load_cfg(work):
    p = cfg_path(work)
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def save_cfg(work, cfg):
    with open(cfg_path(work), "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def profile_path():
    return os.environ.get("NB_PROFILE") or os.path.join(
        os.path.expanduser("~"), ".config", "neon-bridge", "profile.json")


def load_profile():
    p = profile_path()
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def update_profile(**kv):
    """Remember how this chat site is driven, for `nb.py start`."""
    try:
        prof = load_profile()
        prof.update(kv)
        p = profile_path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(prof, f, ensure_ascii=False, indent=2)
    except (OSError, ValueError):
        pass


def read_text(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write_text(path, text):
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


# --------------------------------------------------------------- orca calls
def orca_bin():
    cmd = os.environ.get("ORCA_CLI_COMMAND")
    if cmd:
        return cmd
    if sys.platform.startswith("linux"):
        # Bare `orca` on Linux is usually the GNOME screen reader. Never run it.
        ide = shutil.which("orca-ide")
        if ide:
            return ide
        raise Stop("ORCA_CLI_NOT_FOUND (run this inside an Orca terminal, "
                   "or set ORCA_CLI_COMMAND)")
    found = shutil.which("orca")
    if found:
        return found
    raise Stop("ORCA_CLI_NOT_FOUND (run this inside an Orca terminal, "
               "or set ORCA_CLI_COMMAND)")


def orca(argv, stdin_text=None, timeout=120):
    """Run one orca command with --json. Returns the `result` dict."""
    cmd = [orca_bin()] + argv + ["--json"]
    last = None
    for attempt in range(4):
        try:
            p = subprocess.run(cmd, input=stdin_text, capture_output=True,
                               text=True, timeout=timeout, encoding="utf-8")
        except subprocess.TimeoutExpired:
            raise Stop("ORCA_TIMEOUT (%s)" % " ".join(argv[:2]))
        raw = p.stdout.strip() or p.stderr.strip()
        try:
            data = json.loads(raw)
        except ValueError:
            raise Stop("ORCA_BAD_OUTPUT (%s): %s" % (argv[0], raw[:300]))
        if data.get("ok"):
            return data.get("result") or {}
        err = data.get("error") or {}
        last = "%s: %s" % (err.get("code"), (err.get("message") or "")[:300])
        retryable = err.get("code") in ("runtime_unavailable",
                                         "browser_focus_guard_unavailable",
                                         "browser_user_composing")
        # Only side-effect-free or single-step commands are retried.
        if retryable and argv[0] in ("eval", "snapshot", "tab", "fill",
                                     "click", "focus", "status"):
            time.sleep(3)
            continue
        break
    raise Stop("ORCA_ERROR (%s) %s" % (argv[0], last))


def page_eval(page, expr):
    res = orca(["eval", "--page", page, "--expression", expr])
    return res.get("result")


# JS that reads text through open shadow roots (plain innerText does not).
JS_DEEP = r"""
(() => {
  const pres = [];
  const shadow = [];
  const seen = new Set();
  const walk = (root) => {
    if (seen.has(root)) return;
    seen.add(root);
    for (const p of root.querySelectorAll('pre')) pres.push(p.innerText);
    for (const el of root.querySelectorAll('*')) {
      if (el.shadowRoot) {
        for (const c of el.shadowRoot.children) {
          if (c.innerText) shadow.push(c.innerText);
        }
        walk(el.shadowRoot);
      }
    }
  };
  walk(document);
  const body = document.body ? document.body.innerText : '';
  return JSON.stringify(%s);
})()
"""


def page_texts(page):
    """Returns dict {pre: [..], body: str, shadow: [..]} of visible text."""
    raw = page_eval(page, JS_DEEP % "{pre: pres, body: body, shadow: shadow}")
    try:
        data = json.loads(raw or "")
    except (TypeError, ValueError):
        raise Stop("PAGE_READ_FAILED: %r" % (raw if raw is None else raw[:200]))
    return data


def page_probe(page, marker):
    """Cheap poll: is marker on the page, and how much text is there."""
    expr = JS_DEEP % ("{found: (pres.join('\\n') + body + shadow.join('\\n'))"
                      ".includes(%s), size: pres.join('').length + body.length"
                      " + shadow.join('').length}" % json.dumps(marker))
    raw = page_eval(page, expr)
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        raise Stop("PAGE_READ_FAILED: %r" % (raw if raw is None else raw[:200]))


def snapshot_refs(page):
    res = orca(["snapshot", "--page", page, "--interactive"])
    refs = res.get("refs") or {}
    items = []
    for ref, info in refs.items():
        items.append({"ref": "@" + ref.lstrip("@"),
                      "role": (info or {}).get("role") or "",
                      "name": (info or {}).get("name") or ""})
    return items, res


def find_ref(page, role, name):
    """Find exactly one element by role and (substring of) accessible name."""
    items, _ = snapshot_refs(page)
    hits = [i for i in items if (role == "any" or i["role"] == role) and
            (name is None or name.lower() in i["name"].lower())]
    exact = [i for i in hits if name is not None and
             i["name"].lower() == name.lower()]
    if len(exact) == 1:
        return exact[0]["ref"]
    if len(hits) == 1:
        return hits[0]["ref"]
    raise Stop("ELEMENT_NOT_UNIQUE role=%s name=%r matches=%d "
               "(run: nb.py inputs)" % (role, name, len(hits)))


# ------------------------------------------------------------------ markers
def new_id():
    return secrets.token_hex(3)


def marker(kind, rid):
    return "%s%s_%s" % (MARK, kind, rid)


PROMPT_HEAD = """\
You are the senior engineer on this task. You cannot run tools, open files,
or browse. A local helper applies your reply to the repository mechanically,
so the reply format below is strict.

REQUEST ID: {rid}
{mode_line}
## Task
{task}

## Reply format (strict)
Reply with exactly ONE fenced code block and no text outside it.
Open and close that block with FOUR backticks (````), so that triple
backticks inside file contents do not end it.
Inside the block use these marker lines. Every marker ends with an
underscore and the request id shown above. In the examples below the
request id is written as <ID>; write the real id instead.

  @@@NB_NOTE_<ID>
  (a short plain-text summary of what you changed and why; optional)
  @@@NB_END_<ID>
  @@@NB_FILE_<ID> relative/path/of/file
  (the COMPLETE new content of that file, every line, exactly as it must
   be saved; no line numbers, no "..." or "rest unchanged" placeholders)
  @@@NB_END_<ID>
  @@@NB_EDIT_<ID> relative/path/of/file
  @@@NB_FIND_<ID>
  (lines copied EXACTLY from the current file, enough of them to occur
   only once in that file)
  @@@NB_WITH_<ID>
  (the lines that replace them; leave empty to delete the found lines)
  @@@NB_END_<ID>
  @@@NB_DELETE_<ID> relative/path/of/file
  @@@NB_NEED_<ID> relative/path/of/file
  @@@NB_DONE_<ID>

Rules:
- New file, or a file you change in many places: one @@@NB_FILE block
  with the complete content.
- Existing file where you change only some parts (always do this when
  the file is longer than 150 lines): one @@@NB_EDIT block. It may hold
  several FIND/WITH pairs, one after another, before its single END line.
  FIND text must match the current file character for character,
  including indentation.
- Use either FILE or EDIT for a path, never both. Do not include files
  you did not change. Never send a unified diff.
- Never shorten a FILE block. If a complete file would be too long to
  send, use an EDIT block instead.
- Change only what the task needs. Files listed under "Reference files
  (READ ONLY)" must not be changed at all.
- Marker lines start at column 1 and contain nothing else.
- If you cannot do the task without seeing another file, send only
  @@@NB_NEED lines (one per file) and the DONE marker. You will get them.
- The very last line inside the block must be the DONE marker.
"""

FOLLOWUP_NOTE = """\
This is a follow-up in the same conversation. It has a NEW request id.
Use the new id in every marker. The files below show the CURRENT state of
the repository after your previous reply was applied.
"""


def is_probably_binary(data):
    return b"\0" in data[:8000]


def git_ls_files(repo):
    try:
        p = subprocess.run(["git", "-C", repo, "ls-files"], capture_output=True,
                           text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if p.returncode != 0:
        return None
    return [l for l in p.stdout.splitlines() if l.strip()]


def safe_rel(repo, path):
    """Normalise a path to a repo-relative posix path, or raise Stop."""
    p = path.strip().strip('"').strip("'").replace("\\", "/")
    if not p or p.startswith("/") or re.match(r"^[A-Za-z]:", p):
        raise Stop("BAD_PATH %r (absolute or empty)" % path)
    norm = os.path.normpath(p).replace("\\", "/")
    if norm.startswith("../") or norm == ".." or norm == ".":
        raise Stop("BAD_PATH %r (outside the repo)" % path)
    if any(c.lower() == ".git" for c in norm.split("/")):
        raise Stop("BAD_PATH %r (.git is not allowed)" % path)
    full = os.path.realpath(os.path.join(repo, norm))
    root = os.path.realpath(repo)
    if not (full == root or full.startswith(root + os.sep)):
        raise Stop("BAD_PATH %r (resolves outside the repo)" % path)
    inside = os.path.relpath(full, root).replace("\\", "/")
    if any(c.lower() == ".git" for c in inside.split("/")):
        raise Stop("BAD_PATH %r (resolves into .git)" % path)
    # a parent that is a regular file cannot hold this path
    parent = os.path.dirname(full)
    while parent and parent != root and not os.path.isdir(parent):
        if os.path.exists(parent):
            raise Stop("BAD_PATH %r (%s is a file, not a folder)"
                       % (path, os.path.relpath(parent, root)))
        parent = os.path.dirname(parent)
    return norm


# --------------------------------------------------------------------- pack
def cmd_pack(args):
    work = work_dir(args)
    repo = os.path.abspath(args.repo)
    if not os.path.isdir(repo):
        raise Stop("REPO_NOT_FOUND %s" % repo)
    if args.task_file:
        task = read_text(args.task_file).strip()
    elif args.task:
        task = args.task.strip()
    else:
        raise Stop("NO_TASK (give --task or --task-file)")
    if not task:
        raise Stop("NO_TASK (task text is empty)")

    files = list(args.files or [])
    for listing in (args.files_from or []):
        for line in read_text(listing).splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                files.append(line)
    rels = []
    for f in files:
        rel = safe_rel(repo, f)
        if rel not in rels:
            rels.append(rel)

    rid = args.id or new_id()
    if not re.match(r"^[0-9a-f]{4,16}$", rid):
        raise Stop("BAD_ID %r (use 4-16 lowercase hex characters)" % rid)

    mode_line = "NB_MODE: ECHO\n" if args.echo else ""
    parts = [PROMPT_HEAD.format(rid=rid, task=task, mode_line=mode_line)]
    if args.followup:
        parts.append("\n## Follow-up\n" + FOLLOWUP_NOTE)
    if args.log_file:
        log = read_text(args.log_file).splitlines()
        if len(log) > args.log_lines:
            log = ["(... first %d lines cut ...)" % (len(log) - args.log_lines)
                   ] + log[-args.log_lines:]
        parts.append("\n## Command output (build / test log)\n"
                     "@@@NB_LOG\n" + "\n".join(log) + "\n@@@NB_LOG_END\n")
    if args.tree:
        listing = git_ls_files(repo)
        if listing is None:
            raise Stop("TREE_FAILED (not a git repo, or git missing)")
        cut = listing[:args.tree_max]
        more = len(listing) - len(cut)
        parts.append("\n## Repository file list (%d files%s)\n%s\n" % (
            len(listing), ", first %d shown" % len(cut) if more > 0 else "",
            "\n".join(cut)))

    # read-only reference files: shown to the model, never written back
    refs = list(getattr(args, "ref_files", None) or [])
    for listing in (getattr(args, "refs_from", None) or []):
        for line in read_text(listing).splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                refs.append(line)
    ref_rels = []
    for f in refs:
        rel = safe_rel(repo, f)
        if rel not in ref_rels:
            ref_rels.append(rel)
    rels = [r for r in rels if r not in ref_rels]  # read-only wins

    parts.append("\n## Files (current content)\n"
                 "Each file is between an @@@NB_SRC line and an "
                 "@@@NB_SRC_END line.\n")
    missing = []
    for rel in rels + ref_rels:
        if ref_rels and rel == ref_rels[0]:
            parts.append("\n## Reference files (READ ONLY)\n"
                         "These are shown so you understand the task. Never "
                         "send FILE, EDIT or DELETE for them; a reply that "
                         "changes one is rejected.\n")
        full = os.path.join(repo, rel)
        if not os.path.isfile(full):
            missing.append(rel)
            continue
        with open(full, "rb") as f:
            data = f.read()
        if is_probably_binary(data):
            raise Stop("BINARY_FILE %s (text files only)" % rel)
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise Stop("NOT_UTF8 %s" % rel)
        text = text.replace("\r\n", "\n")
        if any(l.startswith(MARK) for l in text.split("\n")):
            raise Stop("MARKER_IN_SOURCE %s (a line starts with %s)"
                       % (rel, MARK))
        if text and not text.endswith("\n"):
            text += "\n"
        parts.append("@@@NB_SRC %s\n%s@@@NB_SRC_END\n" % (rel, text))
    if missing and not args.allow_missing:
        raise Stop("FILE_NOT_FOUND %s" % ", ".join(missing))
    for rel in missing:
        out("WARNING     : %s does not exist; the model is told so" % rel)
        parts.append("(file %s does not exist yet)\n" % rel)

    prompt = "".join(parts)
    if len(prompt) > args.max_chars:
        raise Stop("TOO_BIG %d chars > limit %d (send fewer files, or raise "
                   "--max-chars)" % (len(prompt), args.max_chars))
    path = os.path.join(work, "req-%s.prompt.txt" % rid)
    write_text(path, prompt)
    meta = {"id": rid, "repo": repo, "files": rels, "readonly": ref_rels,
            "task": task,
            "echo": bool(args.echo),
            "followup": bool(args.followup), "chars": len(prompt)}
    write_text(os.path.join(work, "req-%s.meta.json" % rid),
               json.dumps(meta, ensure_ascii=False, indent=2))
    cfg = load_cfg(work)
    cfg["last_id"] = rid
    save_cfg(work, cfg)
    out("prompt file : %s" % path)
    out("request id  : %s" % rid)
    out("size        : %d chars, %d files (%d read-only)" % (
        len(prompt), len(rels) + len(ref_rels) - len(missing), len(ref_rels)))
    out("NB_PACK_OK id=%s" % rid)


def last_id(args, work):
    rid = getattr(args, "id", None) or load_cfg(work).get("last_id")
    if not rid:
        raise Stop("NO_ID (run pack first, or give --id)")
    return rid


def load_meta(work, rid):
    p = os.path.join(work, "req-%s.meta.json" % rid)
    if not os.path.exists(p):
        raise Stop("UNKNOWN_ID %s (no %s)" % (rid, p))
    return json.loads(read_text(p))


# ------------------------------------------------------------ browser steps
def cmd_doctor(args):
    work = work_dir(args)
    out("nb.py %s, python %s" % (VERSION, sys.version.split()[0]))
    out("work dir : %s" % work)
    if sys.version_info < (3, 8):
        raise Stop("PYTHON_TOO_OLD (need 3.8+)")
    git = shutil.which("git")
    out("git      : %s" % (git or "NOT FOUND"))
    try:
        ob = orca_bin()
    except Stop as e:
        out("orca cli : NOT FOUND")
        out("NB_DOCTOR_OK browser=no  (manual mode only: %s)" % e)
        return
    out("orca cli : %s" % ob)
    try:
        orca(["status"])
    except Stop as e:
        out("orca app : not reachable (%s)" % e)
        out("NB_DOCTOR_OK browser=no  (manual mode only)")
        return
    out("orca app : reachable")
    out("NB_DOCTOR_OK browser=yes")


def cmd_pages(args):
    res = orca(["tab", "list"])
    tabs = res.get("tabs") or res.get("pages") or []
    if not tabs:
        raise Stop("NO_BROWSER_TAB (open the chat page in an Orca browser tab)")
    for t in tabs:
        out("%s  %s  %s" % (t.get("browserPageId") or t.get("id"),
                            (t.get("url") or "")[:90],
                            (t.get("title") or "")[:50]))
    out("NB_PAGES_OK count=%d" % len(tabs))


def cmd_inputs(args):
    work = work_dir(args)
    page = args.page or load_cfg(work).get("page")
    if not page:
        raise Stop("NO_PAGE (give --page)")
    items, _ = snapshot_refs(page)
    wanted = ("textbox", "searchbox", "combobox", "button")
    shown = [i for i in items if i["role"] in wanted]
    for i in shown:
        out("%-9s %-6s %s" % (i["role"], i["ref"], i["name"]))
    out("NB_INPUTS_OK textbox=%d button=%d" % (
        len([i for i in shown if i["role"] == "textbox"]),
        len([i for i in shown if i["role"] == "button"])))


def cmd_setup(args):
    work = work_dir(args)
    cfg = load_cfg(work)
    page = args.page or cfg.get("page")
    if not page:
        raise Stop("NO_PAGE (give --page; list pages with: nb.py pages)")
    items, snap = snapshot_refs(page)
    role = args.input_role
    boxes = [i for i in items if i["role"] == role]
    same_page = cfg.get("page") == page
    kept = cfg.get("input_name") if same_page else None
    if args.input_name is not None:
        find_ref(page, role, args.input_name)
        input_name = args.input_name
    elif kept is not None and [b for b in boxes if b["name"] == kept]:
        input_name = kept
    elif len(boxes) == 1:
        input_name = boxes[0]["name"]
    else:
        for i in boxes:
            out("%-9s %-6s %s" % (i["role"], i["ref"], i["name"]))
        raise Stop("INPUT_NOT_UNIQUE found %d elements with role %s "
                   "(give --input-name)" % (len(boxes), role))
    submit = args.submit or (cfg.get("submit") if same_page else None) \
        or "enter"
    if submit != "enter":
        find_ref(page, "button", submit)
    if args.no_upload:
        args.upload_name = args.upload_menu = None
    elif args.upload_name is None and same_page:
        # keep the attachment mode chosen earlier for this page
        args.upload_name = cfg.get("upload_name")
        args.upload_menu = args.upload_menu or cfg.get("upload_menu")
    if not same_page:
        cfg.pop("model_verified", None)
    upload = args.upload_name
    if upload and args.upload_menu:
        find_ref(page, "button", args.upload_menu)
    elif upload:
        find_ref(page, args.upload_role, upload)
    cfg.update({"page": page, "input_role": role, "input_name": input_name,
                "submit": submit, "upload_name": upload,
                "upload_role": args.upload_role,
                "upload_menu": args.upload_menu,
                "url": snap.get("url") or ""})
    save_cfg(work, cfg)
    update_profile(input_role=role, input_name=input_name, submit=submit,
                   upload_name=upload, upload_role=args.upload_role,
                   upload_menu=args.upload_menu if upload else None)
    out("page        : %s" % page)
    out("url         : %s" % cfg["url"])
    out("input       : %s %r" % (role, input_name))
    out("submit      : %s" % submit)
    out("upload      : %s%s" % (upload or "(not used)", " (after opening "
        "menu %r)" % args.upload_menu if upload and args.upload_menu else ""))
    out("NB_SETUP_OK")


def has_word(name, word):
    """True if `word` is in `name` as whole word(s), ignoring case."""
    return re.search(r"(?<!\w)" + re.escape(word.lower()) + r"(?!\w)",
                     name.lower()) is not None


def cmd_model(args):
    """Open the model picker and choose the entry whose name contains --pick."""
    work = work_dir(args)
    cfg = load_cfg(work)
    page = args.page or cfg.get("page")
    if not page:
        raise Stop("NO_PAGE (run setup first, or give --page)")
    pick = args.pick.lower()
    items, _ = snapshot_refs(page)
    menus = [i for i in items if i["role"] == "button"
             and args.menu.lower() in i["name"].lower()]
    if len(menus) != 1:
        for i in items:
            if i["role"] == "button":
                out("button    %-6s %s" % (i["ref"], i["name"]))
        raise Stop("MODEL_MENU_NOT_FOUND %d buttons contain %r"
                   % (len(menus), args.menu))
    if has_word(menus[0]["name"], pick):
        cfg.update({"model_menu": args.menu, "model_pick": args.pick,
                    "model_verified": True})
        save_cfg(work, cfg)
        update_profile(model_menu=args.menu, model_pick=args.pick)
        out("already selected: %s" % menus[0]["name"])
        out("NB_MODEL_OK verified=yes")
        return
    before = set((i["role"], i["name"]) for i in items)
    orca(["click", "--page", page, "--element", menus[0]["ref"]])
    time.sleep(1)
    items2, _ = snapshot_refs(page)
    fresh = [i for i in items2 if (i["role"], i["name"]) not in before]
    if not fresh:
        # The picker was already open and this click closed it: open it again.
        orca(["click", "--page", page, "--element", menus[0]["ref"]])
        time.sleep(1)
        items2, _ = snapshot_refs(page)
        fresh = [i for i in items2 if i["ref"] != menus[0]["ref"]
                 and i["role"] in ("menuitem", "menuitemradio", "option",
                                   "radio")]
    hits = [i for i in fresh if has_word(i["name"], pick)]
    exact = [i for i in hits if i["name"].strip().lower() == pick]
    if len(exact) == 1:
        hits = exact
    if len(hits) != 1:
        for i in fresh:
            out("%-9s %-6s %s" % (i["role"], i["ref"], i["name"]))
        try:
            orca(["keypress", "--page", page, "--key", "Escape"])
        except Stop:
            pass
        raise Stop("MODEL_NOT_FOUND %d menu entries contain %r (entries "
                   "that appeared are listed above)" % (len(hits), args.pick))
    orca(["click", "--page", page, "--element", hits[0]["ref"]])
    time.sleep(1)
    items3, _ = snapshot_refs(page)
    shown = [i for i in items3 if i["role"] == "button"
             and args.menu.lower() in i["name"].lower()
             and has_word(i["name"], pick)]
    verified = len(shown) == 1
    cfg.update({"model_menu": args.menu, "model_pick": args.pick,
                "model_verified": verified})
    save_cfg(work, cfg)
    update_profile(model_menu=args.menu, model_pick=args.pick)
    out("picked      : %s" % hits[0]["name"])
    out("NB_MODEL_OK verified=%s" % ("yes" if verified else "no"))


def check_model(cfg):
    """Before sending: the picker button must still show the chosen model."""
    if not cfg.get("model_verified"):
        return
    items, _ = snapshot_refs(cfg["page"])
    menu, pick = cfg["model_menu"].lower(), cfg["model_pick"].lower()
    ok = [i for i in items if i["role"] == "button"
          and menu in i["name"].lower() and has_word(i["name"], pick)]
    if not ok:
        raise Stop("MODEL_CHANGED the model picker no longer shows %r "
                   "(run: nb.py model again)" % cfg["model_pick"])


def origin_of(url):
    m = re.match(r"^([a-z]+://[^/?#]*)", url or "")
    return m.group(1) if m else (url or "")


def cmd_start(args):
    """Open (or reuse) the chat tab, start a fresh chat, set it up, pick the
    model. Everything it needs comes from the saved profile."""
    work = work_dir(args)
    prof = load_profile()
    old = load_cfg(work)
    for k in ("input_role", "input_name", "submit", "upload_name",
              "upload_role", "upload_menu", "model_menu", "model_pick"):
        if k not in prof and old.get(k) is not None:
            prof[k] = old[k]  # adopt what an earlier manual setup learned
    url = args.url or prof.get("url") or old.get("url")
    if not url:
        raise Stop("NO_URL (first time: nb.py start --url <new-chat address>)")
    tabs = orca(["tab", "list"]).get("tabs") or []
    mine = [t for t in tabs if (t.get("url") or "").startswith(origin_of(url))]
    if mine:
        page = mine[0].get("browserPageId") or mine[0].get("id")
        orca(["goto", "--page", page, "--url", url])
        out("tab         : reused %s" % page)
    else:
        page = orca(["tab", "create", "--url", url]).get("browserPageId")
        out("tab         : opened %s" % page)
    if not page:
        raise Stop("TAB_FAILED could not open %s" % url)
    role = prof.get("input_role") or "textbox"
    name, end = prof.get("input_name"), time.time() + args.load_wait
    while True:
        items, snap = snapshot_refs(page)
        boxes = [i for i in items if i["role"] == role]
        if name is not None and [b for b in boxes if b["name"] == name]:
            break
        if name is None and len(boxes) == 1:
            break
        if time.time() >= end:
            raise Stop("LOGIN_NEEDED the prompt box did not appear at %s "
                       "(now at %s). Ask the user to log in inside this Orca "
                       "browser tab, then run start again"
                       % (url, snap.get("url") or "?"))
        time.sleep(3)
    cmd_setup(argparse.Namespace(
        work=work, page=page, input_name=name, input_role=role,
        submit=prof.get("submit"), upload_name=prof.get("upload_name"),
        upload_role=prof.get("upload_role") or "any",
        upload_menu=prof.get("upload_menu"), no_upload=False))
    update_profile(url=url)
    pick = args.model or prof.get("model_pick")
    menu = args.model_menu or prof.get("model_menu")
    model = "(not set; using the page default)"
    if pick and menu:
        cmd_model(argparse.Namespace(work=work, page=page, menu=menu,
                                     pick=pick))
        model = pick
    elif pick:
        raise Stop("MODEL_MENU_UNKNOWN give --model-menu once (part of the "
                   "name of the button that opens the model picker)")
    cfg = load_cfg(work)
    out("NB_START_OK page=%s mode=%s model=%s" % (
        page, "attach" if cfg.get("upload_name") else "type", model))


def cmd_run(args):
    """pack + ask + check (+ apply with --apply): one round with the model."""
    cmd_pack(args)
    work = work_dir(args)
    rid = load_cfg(work)["last_id"]
    do_send(work, rid)
    do_wait(work, rid, args.timeout, args.stall)
    do_read(work, rid)
    args.id, args.reply, args.diff = rid, None, True
    if args.apply:
        cmd_apply(args)
    else:
        cmd_check_cmd(args)


def need_cfg(work):
    cfg = load_cfg(work)
    if not cfg.get("page") or cfg.get("input_name") is None:
        raise Stop("NOT_SET_UP (run: nb.py setup --page <id>)")
    return cfg


SEND_WORDS = ("send", "submit", "보내기", "전송", "제출")


def box_text(snapshot, name):
    """Text currently inside the text box, read from an Orca snapshot."""
    lines = (snapshot or "").split("\n")
    head = re.compile(r'^\s*- textbox "%s" \[[^\]]*\](?:: ?(.*))?$'
                      % re.escape(name))
    other = re.compile(r'^\s*- \S.*\[[^\]]*ref=e\d+[^\]]*\]')
    for i, line in enumerate(lines):
        m = head.match(line)
        if not m:
            continue
        got = [m.group(1) or ""]
        for nxt in lines[i + 1:]:
            if other.match(nxt):
                break
            got.append(nxt)
        return "\n".join(got)
    return None


def box_state(page, cfg, token):
    """(held, url). held: True/False = box holds token, None = cannot tell."""
    res = orca(["snapshot", "--page", page, "--interactive"])
    text = box_text(res.get("snapshot"), cfg["input_name"])
    return (None if text is None else token in text), res.get("url") or ""


def sent_sign(page, cfg, token, base):
    """Why we believe the message was sent, or None.

    One sign is enough: the prompt left the input box, the page address
    changed (a new chat got its id), or the page text grew (the model is
    answering). A page that renames or hides its input box while it answers
    makes the first sign unreadable, so the others matter.
    """
    held, url = box_state(page, cfg, token)
    if held is False:
        return "prompt left the input box"
    if base["url"] and url and url != base["url"]:
        return "page address changed"
    size = page_probe(page, "\x00never")["size"]
    if size - base["size"] >= 150:
        return "page text grew"
    if held is None and size != base["size"]:
        return "input box changed and page text changed"
    return None


def wait_sent(page, cfg, token, base, seconds):
    end = time.time() + seconds
    while True:
        why = sent_sign(page, cfg, token, base)
        if why or time.time() >= end:
            return why
        time.sleep(2)


def do_submit(work, cfg, token):
    """Press send and make sure the message really went out.

    After a file is attached, many chat pages ignore Enter or keep the send
    button disabled until the upload has finished. So: try, look, try again,
    then fall back to the other way of sending. Pressing again is harmless
    once the box is empty, so a missed sign cannot send the prompt twice.
    """
    page = cfg["page"]
    held, url = box_state(page, cfg, token)
    base = {"url": url, "size": page_probe(page, "\x00never")["size"]}
    ways = [cfg["submit"]]
    items, _ = snapshot_refs(page)
    if cfg["submit"] == "enter":
        named = [i["name"] for i in items if i["role"] == "button" and
                 any(w in i["name"].lower() for w in SEND_WORDS)]
        if len(named) == 1:
            ways.append(named[0])
    else:
        ways.append("enter")
    pressed = 0
    for way in ways:
        for attempt in range(4):
            try:
                press(page, cfg, way)
                pressed += 1
            except Stop as e:
                # A send button that is gone or disabled after we pressed
                # usually means the page is busy answering.
                why = sent_sign(page, cfg, token, base) if pressed else None
                if why:
                    out("submit      : %s (%s)" % (way, why))
                    return
                out("submit      : %s not possible (%s)" % (way, str(e)[:70]))
                time.sleep(5)
                continue
            why = wait_sent(page, cfg, token, base, 8)
            if why:
                out("submit      : %s, attempt %d (%s)" % (way, attempt + 1,
                                                           why))
                if way != cfg["submit"]:
                    cfg["submit"] = way
                    save_cfg(work, cfg)
                    update_profile(submit=way)
                    out("submit way saved for next time: %s" % way)
                return
            time.sleep(5)  # an upload may still be running
    why = wait_sent(page, cfg, token, base, 20)
    if why:
        out("submit      : confirmed late (%s)" % why)
        return
    raise Stop("NOT_SUBMITTED no sign that the prompt was sent after trying "
               "%s (look at the chat tab; if the prompt is still in the box, "
               "press send by hand; then run: nb.py wait)" % " and ".join(ways))


def press(page, cfg, way):
    if way == "enter":
        box = find_ref(page, cfg["input_role"], cfg["input_name"])
        orca(["focus", "--page", page, "--element", box])
        orca(["keypress", "--page", page, "--key", "Enter"])
    else:
        btn = find_ref(page, "button", way)
        orca(["click", "--page", page, "--element", btn])


def do_send(work, rid):
    cfg = need_cfg(work)
    page = cfg["page"]
    ppath = os.path.join(work, "req-%s.prompt.txt" % rid)
    if not os.path.exists(ppath):
        raise Stop("UNKNOWN_ID %s (no prompt file)" % rid)
    sent_flag = os.path.join(work, "req-%s.sent" % rid)
    if os.path.exists(sent_flag):
        raise Stop("ALREADY_SENT id=%s (sending twice would duplicate the "
                   "request; make a new one with pack)" % rid)
    done = marker("DONE", rid)
    if page_probe(page, done)["found"]:
        raise Stop("MARKER_ALREADY_ON_PAGE id=%s" % rid)
    check_model(cfg)
    prompt = read_text(ppath)
    find_ref(page, cfg["input_role"], cfg["input_name"])  # fail before upload
    if cfg.get("upload_name"):
        if cfg.get("upload_menu"):
            menu = find_ref(page, "button", cfg["upload_menu"])
            orca(["click", "--page", page, "--element", menu])
        up = find_ref(page, cfg.get("upload_role") or "any",
                      cfg["upload_name"])
        orca(["upload", "--page", page, "--element", up, "--files", ppath])
        text = ("Follow the instructions in the attached file %s exactly. "
                "REQUEST ID: %s" % (os.path.basename(ppath), rid))
    else:
        text = prompt
    box = find_ref(page, cfg["input_role"], cfg["input_name"])
    orca(["fill", "--page", page, "--element", box, "--value-stdin"],
         stdin_text=text)
    # Mark as sent BEFORE submitting: after this point a retry could post twice.
    write_text(sent_flag, time.strftime("%Y-%m-%d %H:%M:%S") + "\n")
    do_submit(work, cfg, "REQUEST ID: %s" % rid)
    out("sent request %s (%d chars) to page %s" % (rid, len(text), page))


def do_wait(work, rid, timeout, stall):
    cfg = need_cfg(work)
    page = cfg["page"]
    done = marker("DONE", rid)
    start = time.time()
    last_size, last_change = -1, time.time()
    found_at_size = None
    while True:
        pr = page_probe(page, done)
        now = time.time()
        if pr["size"] != last_size:
            last_size, last_change = pr["size"], now
            if pr["found"]:
                found_at_size = pr["size"]
        elif pr["found"] and found_at_size == pr["size"]:
            # marker present and the page text did not change for one poll
            out("reply complete after %d s" % int(now - start))
            return
        elif pr["found"]:
            found_at_size = pr["size"]
        if not pr["found"] and now - last_change > stall:
            raise Stop("NO_DONE_MARKER page stopped changing for %d s without "
                       "%s (reply cut off, or the model ignored the format)"
                       % (stall, done))
        if now - start > timeout:
            raise Stop("WAIT_TIMEOUT after %d s" % timeout)
        time.sleep(3)


def do_read(work, rid):
    cfg = need_cfg(work)
    data = page_texts(cfg["page"])
    write_text(os.path.join(work, "reply-%s.page.json" % rid),
               json.dumps(data, ensure_ascii=False))
    done = marker("DONE", rid)
    sources = [("pre", "\n".join(data.get("pre") or [])),
               ("body", data.get("body") or ""),
               ("shadow", "\n".join(data.get("shadow") or []))]
    chosen = None
    for name, text in sources:
        if done in text:
            try:
                parse_reply(text, rid)
            except Stop:
                continue
            chosen = (name, text)
            break
    if chosen is None:
        for name, text in sources:
            if done in text:
                chosen = (name, text)
                break
    if chosen is None:
        raise Stop("REPLY_NOT_FOUND no %s in the page text" % done)
    rpath = os.path.join(work, "reply-%s.txt" % rid)
    write_text(rpath, chosen[1])
    out("reply file  : %s (source: %s, %d chars)" % (rpath, chosen[0],
                                                     len(chosen[1])))
    return rpath


def cmd_send(args):
    work = work_dir(args)
    rid = last_id(args, work)
    do_send(work, rid)
    out("NB_SEND_OK id=%s" % rid)


def cmd_wait(args):
    work = work_dir(args)
    rid = last_id(args, work)
    do_wait(work, rid, args.timeout, args.stall)
    out("NB_WAIT_OK id=%s" % rid)


def cmd_read(args):
    work = work_dir(args)
    rid = last_id(args, work)
    do_read(work, rid)
    out("NB_READ_OK id=%s" % rid)


def cmd_ask(args):
    work = work_dir(args)
    rid = last_id(args, work)
    do_send(work, rid)
    do_wait(work, rid, args.timeout, args.stall)
    do_read(work, rid)
    out("NB_ASK_OK id=%s" % rid)


# ------------------------------------------------------------- reply parser
def parse_reply(text, rid):
    """Parse a reply. Returns dict(note, files, edits, delete[], need[]).

    The page can show the same reply more than once (code block + page text).
    Every copy is parsed; they must all say the same thing.
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    done = re.compile(r"^[ \t]*" + re.escape(marker("DONE", rid)) + r"[ \t]*$")
    lines = text.split("\n")
    cuts = [i for i, l in enumerate(lines) if done.match(l)]
    if not cuts:
        raise Stop("INCOMPLETE_REPLY no %s (reply was cut off)"
                   % marker("DONE", rid))
    results, start = [], 0
    for c in cuts:
        seg = lines[start:c + 1]
        start = c + 1
        if any(marker(k, rid) in l for l in seg[:-1]
               for k in ("FILE", "EDIT", "DELETE", "NEED", "NOTE")):
            results.append(parse_segment("\n".join(seg), rid))
    if not results:
        raise Stop("EMPTY_REPLY no FILE, EDIT, DELETE or NEED marker for id %s"
                   % rid)
    first = dict(results[0], note="")
    for other in results[1:]:
        if dict(other, note="") != first:
            raise Stop("BAD_REPLY the page shows %d different answers for id "
                       "%s" % (len(results), rid))
    res = results[0]
    if res["need"] and (res["files"] or res["edits"] or res["delete"]):
        raise Stop("BAD_REPLY NEED mixed with file changes")
    return res


def parse_segment(text, rid):
    """Parse one answer (text ending with its DONE marker)."""
    pat = re.compile(r"^[ \t]*" + re.escape(MARK) +
                     r"(NOTE|FILE|EDIT|FIND|WITH|DELETE|NEED|END|DONE)_" + re.escape(rid) +
                     r"(?:[ \t]+(.*?))?[ \t]*$")
    lines = text.split("\n")
    start, end = 0, len(lines) - 1
    while end > 0 and not pat.match(lines[end]):
        end -= 1
    res = {"note": "", "files": {}, "edits": {}, "delete": [], "need": []}
    cur_kind, cur_arg, buf = None, None, []
    pairs, part, find_buf = [], None, []

    def close_pair():
        # called when a WITH section ends (at the next FIND or at END)
        if not any(l.strip() for l in find_buf):
            raise Stop("BAD_REPLY empty FIND section in EDIT %s" % cur_arg)
        pairs.append((list(find_buf), list(buf)))

    for line in lines[start:end]:
        m = pat.match(line)
        if cur_kind == "EDIT":
            kind = m.group(1) if m else None
            if kind == "FIND":
                if part == "FIND":
                    raise Stop("BAD_REPLY FIND twice without WITH in EDIT %s"
                               % cur_arg)
                if part == "WITH":
                    close_pair()
                part, buf = "FIND", []
            elif kind == "WITH":
                if part != "FIND":
                    raise Stop("BAD_REPLY WITH without FIND in EDIT %s"
                               % cur_arg)
                find_buf, part, buf = list(buf), "WITH", []
            elif kind == "END":
                if part != "WITH":
                    raise Stop("BAD_REPLY EDIT %s closed without a complete "
                               "FIND/WITH pair" % cur_arg)
                close_pair()
                if cur_arg in res["edits"] or cur_arg in res["files"]:
                    raise Stop("BAD_REPLY file given twice: %s" % cur_arg)
                res["edits"][cur_arg] = list(pairs)
                cur_kind, cur_arg, buf, part = None, None, [], None
            elif kind:
                raise Stop("BAD_REPLY %s marker inside an open EDIT block"
                           % kind)
            elif part is None:
                if line.strip():
                    raise Stop("BAD_REPLY text before the first FIND in EDIT "
                               "%s" % cur_arg)
            else:
                buf.append(line)
            continue
        if cur_kind is None:
            if not m:
                continue  # text outside blocks (fences, labels) is ignored
            kind, arg = m.group(1), (m.group(2) or "").strip()
            if kind in ("FILE", "NOTE", "EDIT"):
                if kind != "NOTE" and not arg:
                    raise Stop("BAD_REPLY %s marker without a path" % kind)
                cur_kind, cur_arg, buf = kind, arg, []
                pairs, part, find_buf = [], None, []
            elif kind in ("FIND", "WITH"):
                raise Stop("BAD_REPLY %s marker outside an EDIT block" % kind)
            elif kind == "DELETE":
                if not arg:
                    raise Stop("BAD_REPLY DELETE marker without a path")
                res["delete"].append(arg)
            elif kind == "NEED":
                if not arg:
                    raise Stop("BAD_REPLY NEED marker without a path")
                res["need"].append(arg)
            elif kind == "END":
                raise Stop("BAD_REPLY END marker without an open block")
        else:
            if m and m.group(1) == "END":
                if cur_kind == "NOTE":
                    res["note"] = "\n".join(buf).strip()
                else:
                    if cur_arg in res["files"] or cur_arg in res["edits"]:
                        raise Stop("BAD_REPLY file given twice: %s" % cur_arg)
                    body = "\n".join(buf)
                    res["files"][cur_arg] = body + "\n" if body else ""
                cur_kind, cur_arg, buf = None, None, []
            elif m:
                raise Stop("BAD_REPLY %s marker inside an open %s block"
                           % (m.group(1), cur_kind))
            else:
                buf.append(line)
    if cur_kind is not None:
        raise Stop("BAD_REPLY %s block is not closed with %s"
                   % (cur_kind, marker("END", rid)))
    if not (res["files"] or res["edits"] or res["delete"] or res["need"]):
        raise Stop("EMPTY_REPLY no FILE, EDIT, DELETE or NEED marker for id %s"
                   % rid)
    return res


ELISION = re.compile(
    r"^\s*(//|#|/\*|\*|<!--|--|;)?\s*(\.\.\.|…)\s*"
    r"(rest|remaining|existing|unchanged|same as|omitted|생략|나머지|기존)", re.I)
ELISION2 = re.compile(
    r"(rest of (the )?(file|code)|existing code|unchanged code|"
    r"same as before|code omitted|이하 생략|나머지 동일|기존 코드)"
    r".{0,20}(\.\.\.|…)|(\.\.\.|…).{0,20}(rest of (the )?(file|code)|"
    r"existing code|unchanged|omitted|이하 생략|나머지 동일|기존 코드)", re.I)


def find_block(lines, block):
    """Start indexes where `block` occurs in `lines` (exact, then loose)."""
    n = len(block)
    hits = [i for i in range(len(lines) - n + 1) if lines[i:i + n] == block]
    if hits:
        return hits
    loose = [b.rstrip() for b in block]
    stripped = [l.rstrip() for l in lines]
    return [i for i in range(len(lines) - n + 1)
            if stripped[i:i + n] == loose]


def apply_edits(rel, old, pairs):
    """Apply FIND/WITH pairs to text. Returns (new_text, problems)."""
    problems = []
    crlf = "\r\n" in old
    if crlf and old.count("\r\n") != old.count("\n"):
        return old, ["MIXED_EOL %s: the file mixes CRLF and LF line endings; "
                     "edit it by hand" % rel]
    text = old.replace("\r\n", "\n")
    ends_nl = text.endswith("\n")
    lines = text.split("\n")
    if ends_nl:
        lines = lines[:-1]
    for n, (find, repl) in enumerate(pairs, 1):
        hits = find_block(lines, find)
        if len(hits) == 0:
            # retry without blank lines at the edges, on both sides alike
            def trim(block):
                block = list(block)
                while block and not block[0].strip():
                    block = block[1:]
                while block and not block[-1].strip():
                    block = block[:-1]
                return block
            if trim(find) != find:
                find, repl = trim(find), trim(repl)
                hits = find_block(lines, find)
        if len(hits) == 0:
            problems.append("EDIT_NO_MATCH %s pair %d: FIND text is not in "
                            "the file (first line: %r)"
                            % (rel, n, find[0].strip()[:60]))
            continue
        if len(hits) > 1:
            problems.append("EDIT_AMBIGUOUS %s pair %d: FIND text occurs %d "
                            "times (first line: %r)"
                            % (rel, n, len(hits), find[0].strip()[:60]))
            continue
        i = hits[0]
        lines[i:i + len(find)] = repl
    new = "\n".join(lines) + ("\n" if ends_nl and lines else "")
    if crlf:
        new = new.replace("\n", "\r\n")
    return new, problems


def tail_cut(old, new):
    """Largest run of old lines that a whole-file reply dropped (0 if < 15).

    A model that shortens a long file removes one big block, at the end or
    in the middle. Real edits rarely delete 15+ lines in one place; when they
    do, the user confirms with --allow-shrink.
    """
    ol, nl = old.split("\n"), new.split("\n")
    ops = difflib.SequenceMatcher(None, ol, nl, autojunk=False).get_opcodes()
    worst = 0
    for tag, i1, i2, j1, j2 in ops:
        if tag in ("delete", "replace"):
            worst = max(worst, (i2 - i1) - (j2 - j1))
    return worst if worst >= 15 else 0


RETRY_TASK = """\
Your previous reply could not be applied. Nothing from it was saved.
Problems found by the helper:
{problems}

Send the whole answer again for the original task, following the reply
format exactly. Copy FIND text exactly from the files shown below. Do not
shorten any file: for long files use EDIT blocks.

Original task:
{task}
"""


def plan_changes(repo, parsed, allow_shrink, allow_elision, readonly=()):
    """Validate a parsed reply against the repo. Returns list of changes."""
    changes, problems = [], []
    seen = set()
    touched = list(parsed.get("edits", {})) + list(parsed["files"]) + \
        list(parsed["delete"])
    for raw_path in touched:
        if safe_rel(repo, raw_path) in readonly:
            problems.append("READ_ONLY %s: this file was given for reference "
                            "only and must not be changed"
                            % safe_rel(repo, raw_path))
    if problems:
        return [], problems
    for raw_path, pairs in parsed.get("edits", {}).items():
        rel = safe_rel(repo, raw_path)
        if rel in seen:
            raise Stop("BAD_REPLY path listed twice: %s" % rel)
        seen.add(rel)
        full = os.path.join(repo, rel)
        if not os.path.isfile(full):
            problems.append("EDIT_NO_FILE %s: EDIT block for a file that "
                            "does not exist" % rel)
            continue
        with open(full, "rb") as f:
            data = f.read()
        try:
            old = data.decode("utf-8")
        except UnicodeDecodeError:
            raise Stop("NOT_UTF8 %s (will not overwrite)" % rel)
        new, probs = apply_edits(rel, old, pairs)
        problems.extend(probs)
        if "\u00a0" in new and "\u00a0" not in old:
            problems.append("NBSP %s: non-breaking spaces appeared (the page "
                            "changed the text)" % rel)
        for find, repl in pairs:
            for line in repl:
                if (ELISION.search(line) or ELISION2.search(line)) and \
                        not allow_elision:
                    problems.append("ELISION %s: %r (the model skipped part "
                                    "of the code)" % (rel, line.strip()[:80]))
                    break
        if not probs:
            changes.append({"path": rel, "kind": "same" if old == new
                            else "edit", "old": old, "new": new})
    for raw_path, content in parsed["files"].items():
        rel = safe_rel(repo, raw_path)
        if rel in seen:
            raise Stop("BAD_REPLY path listed twice: %s" % rel)
        seen.add(rel)
        full = os.path.join(repo, rel)
        if os.path.isdir(full):
            raise Stop("BAD_PATH %s is a directory" % rel)
        old = None
        if os.path.isfile(full):
            with open(full, "rb") as f:
                data = f.read()
            try:
                old = data.decode("utf-8")
            except UnicodeDecodeError:
                raise Stop("NOT_UTF8 %s (will not overwrite)" % rel)
        new = content
        if " " in new and (old is None or " " not in old):
            problems.append("NBSP %s: non-breaking spaces appeared (the page "
                            "changed the text)" % rel)
        if old is not None and "\r\n" in old:
            new = new.replace("\n", "\r\n")
        if old is not None and old and not old.endswith("\n") and \
                new.endswith("\n"):
            pass  # a final newline gets added; harmless
        for n, line in enumerate(content.split("\n"), 1):
            if ELISION.search(line) or ELISION2.search(line):
                if not allow_elision:
                    problems.append("ELISION %s line %d: %r (the model "
                                    "skipped part of the file)"
                                    % (rel, n, line.strip()[:80]))
                break
        if old is not None and old.strip() and not new.strip() \
                and not allow_shrink:
            problems.append("EMPTY_FILE %s: the reply empties the file" % rel)
        if old is not None:
            ol, nl = old.count("\n"), new.count("\n")
            cut = tail_cut(old.replace("\r\n", "\n"),
                           new.replace("\r\n", "\n"))
            if cut and not allow_shrink:
                problems.append("TAIL_CUT %s: a block of %d lines is gone "
                                "(the reply was shortened)" % (rel, cut))
            elif ol >= 20 and nl < ol * 0.5 and not allow_shrink:
                problems.append("SHRINK %s: %d -> %d lines (more than half "
                                "removed)" % (rel, ol, nl))
        kind = "new" if old is None else ("same" if old == new else "edit")
        changes.append({"path": rel, "kind": kind, "old": old, "new": new})
    for raw_path in parsed["delete"]:
        rel = safe_rel(repo, raw_path)
        if rel in seen:
            raise Stop("BAD_REPLY path both written and deleted: %s" % rel)
        seen.add(rel)
        full = os.path.join(repo, rel)
        if os.path.isfile(full):
            with open(full, "rb") as f:
                data = f.read()
            changes.append({"path": rel, "kind": "delete",
                            "old": data.decode("utf-8", "replace"),
                            "new": None})
        else:
            changes.append({"path": rel, "kind": "delete-missing",
                            "old": None, "new": None})
    return changes, problems


def show_changes(changes, full_diff):
    for c in changes:
        if c["kind"] == "edit":
            diff = list(difflib.unified_diff(
                c["old"].splitlines(), c["new"].splitlines(),
                "a/" + c["path"], "b/" + c["path"], lineterm=""))
            add = len([d for d in diff if d.startswith("+")
                       and not d.startswith("+++")])
            rem = len([d for d in diff if d.startswith("-")
                       and not d.startswith("---")])
            out("EDIT    %s  (+%d -%d)" % (c["path"], add, rem))
            if full_diff:
                out("\n".join(diff))
        elif c["kind"] == "new":
            out("NEW     %s  (%d lines)" % (c["path"], c["new"].count("\n")))
            if full_diff:
                out("\n".join("+" + l for l in c["new"].splitlines()))
        elif c["kind"] == "same":
            out("SAME    %s  (no change)" % c["path"])
        elif c["kind"] == "delete":
            out("DELETE  %s" % c["path"])
        else:
            out("DELETE  %s  (already missing)" % c["path"])


def load_reply(args, work, rid):
    path = args.reply or os.path.join(work, "reply-%s.txt" % rid)
    if not os.path.exists(path):
        raise Stop("NO_REPLY_FILE %s" % path)
    return parse_reply(read_text(path), rid)


def cmd_check(args, step="CHECK"):
    work = work_dir(args)
    rid = last_id(args, work)
    meta = load_meta(work, rid)
    repo = os.path.abspath(args.repo or meta["repo"])
    parsed = load_reply(args, work, rid)
    if parsed["note"]:
        out("--- note from the model ---")
        out(parsed["note"])
        out("---------------------------")
    if parsed["need"] and not (parsed["files"] or parsed["delete"]):
        needs = [safe_rel(repo, p) for p in parsed["need"]]
        tracked = git_ls_files(repo)
        if tracked is not None:
            refused = [n for n in needs if n not in tracked
                       and os.path.exists(os.path.join(repo, n))]
            for n in refused:
                out("REFUSED     : %s is not tracked by git; not offered" % n)
            needs = [n for n in needs if n not in refused]
            if not needs:
                raise Stop("NEED_REFUSED the model asked only for files that "
                           "git does not track")
        write_text(os.path.join(work, "need-%s.txt" % rid),
                   "\n".join(needs) + "\n")
        out("the model asks for %d more file(s):" % len(needs))
        for n in needs:
            out("  " + n)
        out("NB_%s_NEED id=%s list=%s" % (step, rid, os.path.join(
            work, "need-%s.txt" % rid)))
        return None, None, None, None
    changes, problems = plan_changes(repo, parsed, args.allow_shrink,
                                     args.allow_elision,
                                     meta.get("readonly") or ())
    show_changes(changes, getattr(args, "diff", False))
    if problems:
        for p in problems:
            out("PROBLEM " + p)
        rpath = os.path.join(work, "retry-%s.task.txt" % rid)
        write_text(rpath, RETRY_TASK.format(
            problems="\n".join("- " + p for p in problems),
            task=meta.get("task") or "(see the earlier request)"))
        raise Stop("SUSPICIOUS_REPLY %d problem(s); nothing was written; "
                   "retry_task=%s" % (len(problems), rpath))
    return work, rid, repo, changes


def cmd_check_cmd(args):
    work, rid, repo, changes = cmd_check(args)
    if work is None:
        return
    real = [c for c in changes if c["kind"] in ("edit", "new", "delete")]
    out("NB_CHECK_OK id=%s changes=%d" % (rid, len(real)))


def cmd_apply(args):
    work0 = work_dir(args)
    rid0 = last_id(args, work0)
    if os.path.exists(os.path.join(work0, "backup-%s" % rid0,
                                   "manifest.json")):
        raise Stop("ALREADY_APPLIED id=%s (undo with: nb.py restore)" % rid0)
    work, rid, repo, changes = cmd_check(args, step="APPLY")
    if work is None:
        return
    applied_flag = os.path.join(work, "backup-%s" % rid, "manifest.json")
    real = [c for c in changes if c["kind"] in ("edit", "new", "delete")]
    bdir = os.path.join(work, "backup-%s" % rid)
    manifest = {"repo": repo, "entries": []}
    for c in real:
        full = os.path.join(repo, c["path"])
        existed = os.path.isfile(full)
        if existed:
            dst = os.path.join(bdir, "files", c["path"])
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(full, dst)
        manifest["entries"].append({"path": c["path"], "existed": existed})
    os.makedirs(bdir, exist_ok=True)
    write_text(applied_flag, json.dumps(manifest, ensure_ascii=False, indent=2))
    try:
        for c in real:
            full = os.path.join(repo, c["path"])
            if c["kind"] == "delete":
                os.remove(full)
            else:
                write_text(full, c["new"])
    except OSError as e:
        undo_from_backup(bdir, manifest)
        os.rename(applied_flag, os.path.join(bdir, "manifest.failed.json"))
        raise Stop("WRITE_FAILED %s; every file was put back" % e)
    cfg = load_cfg(work)
    cfg["applied"] = (cfg.get("applied") or []) + [rid]
    save_cfg(work, cfg)
    out("backup      : %s" % bdir)
    out("NB_APPLY_OK id=%s changes=%d" % (rid, len(real)))


def undo_from_backup(bdir, manifest):
    repo = manifest["repo"]
    for e in manifest["entries"]:
        full = os.path.join(repo, e["path"])
        if e["existed"]:
            os.makedirs(os.path.dirname(full) or ".", exist_ok=True)
            shutil.copy2(os.path.join(bdir, "files", e["path"]), full)
        elif os.path.isfile(full):
            os.remove(full)


def cmd_restore(args):
    """Undo the most recent apply. Older ones only after the newer ones."""
    work = work_dir(args)
    cfg = load_cfg(work)
    applied = cfg.get("applied") or []
    if not applied:
        raise Stop("NO_BACKUP nothing applied is left to undo")
    if getattr(args, "all", False):
        n = 0
        for rid in reversed(list(applied)):
            bdir = os.path.join(work, "backup-%s" % rid)
            mpath = os.path.join(bdir, "manifest.json")
            if not os.path.exists(mpath):
                raise Stop("NO_BACKUP for id %s (undone so far: %d)" % (rid, n))
            undo_from_backup(bdir, json.loads(read_text(mpath)))
            os.rename(mpath, os.path.join(bdir, "manifest.restored.json"))
            cfg["applied"] = cfg["applied"][:-1]
            save_cfg(work, cfg)
            out("undone      : %s" % rid)
            n += 1
        out("NB_RESTORE_OK all=%d" % n)
        return
    rid = args.id or applied[-1]
    if rid != applied[-1]:
        raise Stop("RESTORE_OUT_OF_ORDER id %s is not the latest apply "
                   "(latest is %s; undo that one first)" % (rid, applied[-1]))
    bdir = os.path.join(work, "backup-%s" % rid)
    mpath = os.path.join(bdir, "manifest.json")
    if not os.path.exists(mpath):
        raise Stop("NO_BACKUP for id %s" % rid)
    manifest = json.loads(read_text(mpath))
    undo_from_backup(bdir, manifest)
    for e in manifest["entries"]:
        out("restored %s" % e["path"])
    os.rename(mpath, os.path.join(bdir, "manifest.restored.json"))
    cfg["applied"] = applied[:-1]
    save_cfg(work, cfg)
    out("NB_RESTORE_OK id=%s files=%d" % (rid, len(manifest["entries"])))


# ----------------------------------------------------------------- selftest
def selftest_compare(work, rid, tmp_repo):
    parsed = parse_reply(read_text(os.path.join(work, "reply-%s.txt" % rid)),
                         rid)
    got = parsed["files"].get(SELFTEST_FILE)
    if got is None:
        raise Stop("SELFTEST_FILE_MISSING the reply has no %s" % SELFTEST_FILE)
    if got == SELFTEST_CONTENT:
        return
    exp_l, got_l = SELFTEST_CONTENT.split("\n"), got.split("\n")
    for d in difflib.unified_diff(exp_l, got_l, "sent", "received",
                                  lineterm=""):
        out(repr(d))
    reasons = []
    if "\t" not in got:
        reasons.append("tabs lost")
    if " " in got:
        reasons.append("non-breaking spaces added")
    if "<b>" not in got:
        reasons.append("angle brackets lost")
    if "*star*" not in got or "_under_" not in got:
        reasons.append("markdown characters lost")
    if got.count("```") != SELFTEST_CONTENT.count("```"):
        reasons.append("backtick lines lost")
    if "        return s" not in got:
        reasons.append("indentation changed")
    raise Stop("SELFTEST_MISMATCH %s" % (", ".join(reasons) or "see diff"))


def cmd_selftest(args):
    work = work_dir(args)
    tmp_repo = os.path.join(work, "selftest-repo")
    os.makedirs(tmp_repo, exist_ok=True)
    write_text(os.path.join(tmp_repo, SELFTEST_FILE), SELFTEST_CONTENT)
    rid = new_id()
    task = ("This is a connection test. Do not change anything. Return the "
            "file below with exactly the same content, character for "
            "character, using the reply format.")
    pargs = argparse.Namespace(
        work=work, repo=tmp_repo, task=task, task_file=None,
        files=[SELFTEST_FILE], files_from=[], ref_files=[], refs_from=[], id=rid, echo=True,
        followup=False, log_file=None, log_lines=300, tree=False,
        tree_max=2000, allow_missing=False, max_chars=MAX_CHARS_DEFAULT)
    cmd_pack(pargs)
    if args.reply:
        shutil.copy(args.reply, os.path.join(work, "reply-%s.txt" % rid))
    elif args.manual:
        out("")
        out("Manual self-test: paste the prompt file into the chat, save the "
            "reply to a text file, then run:")
        out("  nb.py selftest-verify --id %s --reply <reply file>" % rid)
        out("NB_SELFTEST_PACKED id=%s" % rid)
        return
    else:
        do_send(work, rid)
        do_wait(work, rid, args.timeout, args.stall)
        do_read(work, rid)
    selftest_compare(work, rid, tmp_repo)
    out("NB_SELFTEST_OK id=%s (text round trip is exact)" % rid)


def cmd_selftest_verify(args):
    work = work_dir(args)
    rid = last_id(args, work)
    if args.reply:
        shutil.copy(args.reply, os.path.join(work, "reply-%s.txt" % rid))
    selftest_compare(work, rid, os.path.join(work, "selftest-repo"))
    out("NB_SELFTEST_OK id=%s (text round trip is exact)" % rid)


# --------------------------------------------------------------------- main
def build_parser():
    ap = argparse.ArgumentParser(prog="nb.py", description=__doc__,
                                 formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--version", action="version", version=VERSION)
    sub = ap.add_subparsers(dest="cmd")

    def add(name, fn, help_):
        p = sub.add_parser(name, help=help_)
        p.add_argument("--work", help="state folder (default: $NB_WORK or %s)"
                       % DEFAULT_WORK)
        p.set_defaults(fn=fn, step=name.upper().replace("-", "_"))
        return p

    add("doctor", cmd_doctor, "check python, git and the Orca CLI")
    add("pages", cmd_pages, "list Orca browser tabs")
    p = add("inputs", cmd_inputs, "list text boxes and buttons on the page")
    p.add_argument("--page")

    p = add("setup", cmd_setup, "remember the chat page and its input box")
    p.add_argument("--page")
    p.add_argument("--input-name", help="accessible name of the prompt box")
    p.add_argument("--input-role", default="textbox")
    p.add_argument("--submit", help='"enter" (default) or the send button name')
    p.add_argument("--upload-name", help="name of the attach-file control; "
                   "when set, the prompt is sent as an attached file")
    p.add_argument("--no-upload", action="store_true",
                   help="go back to typing the prompt into the input box")
    p.add_argument("--upload-role", default="any")
    p.add_argument("--upload-menu", help="button that must be clicked first "
                   "to make the attach-file control visible")

    p = add("model", cmd_model, "choose a model in the chat page's picker")
    p.add_argument("--page")
    p.add_argument("--menu", required=True,
                   help="part of the name of the button that opens the picker")
    p.add_argument("--pick", required=True,
                   help="part of the name of the model entry to choose")

    p = add("start", cmd_start, "open the chat tab, new chat, model: ready")
    p.add_argument("--url", help="address that opens a NEW chat (saved)")
    p.add_argument("--model", help="model name part to pick (saved)")
    p.add_argument("--model-menu", help="model picker button name part")
    p.add_argument("--load-wait", type=int, default=45)

    p = add("pack", cmd_pack, "build a prompt file")
    p.add_argument("--repo", required=True)
    p.add_argument("--task")
    p.add_argument("--task-file")
    p.add_argument("--files", nargs="*")
    p.add_argument("--files-from", action="append",
                   help="text file with one path per line (may be repeated)")
    p.add_argument("--ref-files", nargs="*",
                   help="files the model may read but must not change")
    p.add_argument("--refs-from", action="append",
                   help="text file listing read-only files, one per line")
    p.add_argument("--id")
    p.add_argument("--followup", action="store_true")
    p.add_argument("--log-file", help="build/test output to include")
    p.add_argument("--log-lines", type=int, default=300)
    p.add_argument("--tree", action="store_true", help="add the git file list")
    p.add_argument("--tree-max", type=int, default=2000)
    p.add_argument("--allow-missing", action="store_true")
    p.add_argument("--max-chars", type=int, default=MAX_CHARS_DEFAULT)
    p.add_argument("--echo", action="store_true", help=argparse.SUPPRESS)

    r = add("run", cmd_run, "pack + ask + check in one go (--apply to write)")
    for act in p._actions:
        if act.option_strings and act.dest not in ("help", "work"):
            r._add_action(act)
    r.add_argument("--apply", action="store_true")
    r.add_argument("--timeout", type=int, default=1200)
    r.add_argument("--stall", type=int, default=600)
    r.add_argument("--allow-shrink", action="store_true")
    r.add_argument("--allow-elision", action="store_true")

    for name, fn, h in (("send", cmd_send, "send the prompt to the chat page"),
                        ("wait", cmd_wait, "wait for the complete reply"),
                        ("read", cmd_read, "save the reply text"),
                        ("ask", cmd_ask, "send + wait + read")):
        p = add(name, fn, h)
        p.add_argument("--id")
        if name in ("wait", "ask"):
            p.add_argument("--timeout", type=int, default=1200)
            p.add_argument("--stall", type=int, default=600)

    for name, fn, h in (("check", cmd_check_cmd, "show what the reply changes"),
                        ("apply", cmd_apply, "write the reply into the repo")):
        p = add(name, fn, h)
        p.add_argument("--id")
        p.add_argument("--repo")
        p.add_argument("--reply", help="reply text file (manual mode)")
        p.add_argument("--allow-shrink", action="store_true")
        p.add_argument("--allow-elision", action="store_true")
        if name == "check":
            p.add_argument("--diff", action="store_true",
                           help="print the full diff")

    p = add("restore", cmd_restore, "undo the latest apply (--all: every one)")
    p.add_argument("--id")
    p.add_argument("--all", action="store_true",
                   help="undo every apply of this work folder, newest first")

    p = add("selftest", cmd_selftest, "round-trip test through the chat page")
    p.add_argument("--manual", action="store_true")
    p.add_argument("--reply")
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--stall", type=int, default=300)
    p = add("selftest-verify", cmd_selftest_verify,
            "compare a manual self-test reply")
    p.add_argument("--id")
    p.add_argument("--reply")
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    if not getattr(args, "fn", None):
        ap.print_help()
        return 2
    step = "SELFTEST" if args.step.startswith("SELFTEST") else args.step
    try:
        args.fn(args)
    except Stop as e:
        out("NB_%s_STOP: %s" % (step, e))
        log_status(args)
        return 1
    except OSError as e:
        out("NB_%s_STOP: IO_ERROR %s" % (step, e))
        log_status(args)
        return 1
    except KeyboardInterrupt:
        out("NB_%s_STOP: INTERRUPTED" % step)
        return 130
    log_status(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
