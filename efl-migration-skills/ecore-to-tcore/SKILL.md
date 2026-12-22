---
name: ecore-to-tcore
description: >-
  Migrate Tizen native C/C++ app and framework code off EFL (Ecore/Eina) onto
  Tizen Core (tcore). Covers eina -> tizen-core base types, the Ecore main loop
  (timers/idlers/fd-handlers/events) -> tizen-core sources, Ecore_IMF ->
  tizen-core-imf, and Ecore_Wl2 -> tizen-core-wl. Use this when porting Tizen UI
  or platform code to remove Ecore/Eina dependencies, when replacing
  `<Ecore_IMF.h>`, `<Ecore_Wl2.h>`, `<Ecore.h>` or `<Eina.h>` includes, when
  swapping the `ecore`/`ecore-imf`/`ecore-wl2` pkg-config modules for the
  `tizen-core*` ones, or when a task mentions "ecore to tcore", "tizen-core
  migration", "tcore backend", or "EFL dependency removal". Eldbus (D-Bus) code
  found along the way is migrated to GDBus with the companion `eldbus-to-gdbus`
  skill.
license: Apache-2.0
metadata:
  author: Samsung Electronics
  last-updated: '2026-12-22'
  recommended-model: sonnet  # medium effort for main-loop and IMF work; use opus for multi-file Ecore_Wl2 window/event conversions — see "Which model to use"
  recommended-effort: medium
  verified-against:
    tizen-core: 0.4.9 (commit e566091)
    tizen-core-imf: 0.2.32 (commit a3292b5)
    tizen-core-wl: 0.2.20 (commit 3611272)
    efl: 1.25.1 (commit 2a43405)
  keywords:
  - ecore to tcore
  - tizen-core migration
  - tcore backend
  - EFL dependency removal
  - Ecore_IMF to tizen-core-imf
  - Ecore_Wl2 to tizen-core-wl
  - eina removal
  - eldbus removal
  - tizen-core
---

# Ecore -> Tizen Core (tcore) migration

> ## Which model to use
>
> Measured in December 2026 on 14 tasks: six real migrations (app-svc, ise-engine-anthy,
> team-application, mediatransporter, SDL2's keyboard file and its whole 16-file video
> driver) graded by a GBS build and by the libraries the RPMs link, two main-loop
> modules graded by hidden behavior tests, and six cases that test the stop/gap rules.
> The real conversions were also reviewed blind for run-time defects.
>
> | Work | Use | What the measurements showed |
> |---|---|---|
> | Main loop (timer, idler, fd, event, thread calls), `Ecore_IMF`, one or two files | **Sonnet-class, medium effort** | Built, linked without EFL and passed the behavior tests; no defect found in review. About $0.3 - $0.8 and 1 - 4 minutes per module |
> | `Ecore_Wl2` window and event handling across several files (window backends, app runtimes, toolkit drivers) | **Opus-class, low or medium effort**, and a person reviews the event handling | Sonnet's output also built and linked (even the 3,400-line driver), but review found run-time defects in both such conversions (a handler registration made to depend on an unrelated init step, a one-iteration event pump; at low effort also the resource id read in the show handler). Opus's had none of these. The rules for all three are in this skill now, and a rerun with Sonnet handled the resource id correctly |
> | Any | not Sonnet at low effort | Across the three EFL migration skills 4 of 22 runs failed and 6 read no reference file at all |
>
> Higher effort (xhigh, max) did not change any result on these tasks and cost three to
> six times more. Without this skill, Sonnet invented `tizen_core_wl_*` /
> `tizen_core_imf_*` names in three of the four window and IMF conversions tried.
>
> A build that passes is not proof. On team-application every model, Opus included, left
> one integration defect that only review found (app-core's own listeners do not see
> DALi's windows; see "A listener sees only the windows of its own connection" in
> [references/ecore-wl2.md](references/ecore-wl2.md)). Build, run on a device, and have
> the owner of the module review the event paths. Every `tizen_core_*` symbol must be
> in this skill's tables or in [references/symbol-index.md](references/symbol-index.md),
> and a gap is flagged (`MIGRATION-GAP`), never filled with an invented name.

This skill converts Tizen native code from EFL's **Ecore/Eina** APIs to the
**Tizen Core (tcore)** family of libraries. **This skill is the verified API
contract — it is self-contained.** Every mapping, enum, callback signature, and
code example in `SKILL.md` and `references/` was checked line-by-line against the
upstream tcore headers when the skill was built, so you can migrate from the
reference tables alone. **You normally will not have the tcore headers cloned or
reachable — that is exactly why this skill exists.** Treat the reference tables as
the source of truth; do not block the migration waiting for headers you don't have.

## Version premise: the tcore API is still settling — target the versions below

These mappings target the **public tcore API** (function names, signatures, enums,
error codes) as of the versions below. `tizen-core-imf` and `tizen-core-wl` are
`since_tizen 11.0` and their API **did change** after the previous revision of this
skill (tizen-core-imf 0.2.16 / tizen-core-wl 0.1.37, 2026-06):

- IMF callback registration functions were renamed `*_callback` -> `*_cb`, and every
  `del_*` function now takes the `user_data` used at registration.
- All IMF/WL functions return `int` (same error values) instead of
  `tizen_core_*_error_e`.
- Several WL native-resource accessors were renamed or moved to
  `<tizen_core_wl_internal.h>`; new public native getters were added; the
  interactive move/resize-done event handles were merged; drag action gained `_e`;
  `TIZEN_CORE_WL_ERROR_NOT_SUPPORTED` became `..._PROTOCOL_NOT_SUPPORTED`.
- tizen-core base: no symbol or signature changes (0.4.2 -> 0.4.9), only clarified
  behavior (signal mask, source removal).

So **use the names in this revision**. If you are updating code (or a patch) written
against the older names, use the old -> new tables in
[references/pitfalls.md](references/pitfalls.md#api-changes-since-the-previous-skill-revision-code-written-against-0216--0137).
If your build sysroot ships tcore older than the versions below (for example a
frozen product image), the older names may be the ones that link — check
`pkg-config --modversion tizen-core-imf tizen-core-wl` on the build host.

A **"no tcore equivalent"** claim can also loosen when a release adds an API, so
if you happen to have the devel headers reachable, those notes are worth a quick
grep.

| Component | pkg-config | Verified against | Commit | Branch | Source date |
|---|---|---|---|---|---|
| tizen-core | `tizen-core` | 0.4.9 | `e566091` | `tizen` | 2026-12-15 |
| tizen-core-imf | `tizen-core-imf` | 0.2.32 | `a3292b5` | `tizen` | 2026-12-12 |
| tizen-core-wl | `tizen-core-wl` | 0.2.20 | `3611272` | `tizen` | 2026-12-15 |
| EFL (the "from" side) | `eina` / `ecore` / `ecore-imf` / `ecore-wl2` | 1.25.1 | `2a43405` | `tizen` | 2026-06-15 |

Skill mappings recorded as verified on: **2026-12-16** (previous revision: 2026-06-25 against tizen-core 0.4.2, tizen-core-imf 0.2.16, tizen-core-wl 0.1.37). The EFL side was not re-checked in this revision.

**Changes in this revision (2026-12-21).** Corrections from an audit of this skill against
the headers at the commits above and against the real migrations in dali-adaptor, starter and
isf: timer restart-inside-callback rule; keygrab unset (`NULL`, then the remaining list) and
display-level global grabs; per-getter list/array ownership instead of one `GList` rule; the
IMF language-mode enum is no longer mapped to the locale API; full enum spellings; added
window-event, mouse in/out, output-list, converter, modifier/flag, channel-send, base-event
filter/id, GLib-context and bind-interface APIs; "Who owns the loop" and "Display ownership
and teardown" sections; thread-safe calls mapped instead of stopping; emulation recipes for
prediction, maximize-with-size, floating mode, screen/output lookup and freeze/thaw; build
notes from dali-adaptor; a generated [references/symbol-index.md](references/symbol-index.md)
of every tcore declaration; and a rule for runs where nobody can answer the Step 1 questions.

**Added on 2026-12-22, from running this skill on real migrations** (app-svc,
ise-engine-anthy, team-application, SDL2, mediatransporter) and on behavior tests:
`tizen_core_event_emit` is asynchronous and needs `tizen_core_add_event` (it was
described as synchronous); the window resource id arrives in
`TIZEN_CORE_WL_EVENT_WINDOW_RESOURCE_ID`, not in the show event; a program-owned event
pump must iterate until nothing is pending; libc headers that `<Ecore.h>` provided must
be included directly; an existing function or type value never changes meaning (add a
new one); a required "Before the first edit" reading step; and the model guidance above
replaced by measured results.

## Before the first edit (required)

`SKILL.md` is the procedure; the mappings, signatures and ownership rules are in
`references/`. A conversion done from this file alone is where wrong calls come from.

1. List the EFL families the code uses (`grep -n -E 'ecore_|Ecore_|ECORE_|eina_|Eina_|EINA_'`).
2. **Read the reference file of every family you found, in full, before editing**:
   main loop/timer/idler/fd/event/thread -> `references/ecore-mainloop.md`;
   `Ecore_IMF` -> `references/ecore-imf.md`; `Ecore_Wl2` -> `references/ecore-wl2.md`;
   Eina types -> `references/eina.md`; build files -> `references/build-and-packaging.md`.
   Then read `references/pitfalls.md`.
3. Before finishing, grep `references/symbol-index.md` for every `tizen_core_*` name you
   wrote. A name that is not there does not exist.

## Scope

In scope (what this skill migrates):

| From (EFL) | To (tcore) | Reference |
|---|---|---|
| `Eina` types (`Eina_Bool`, `Eina_List`, `Eina_Stringshare`, `Eina_Rectangle`, …) | C99 / GLib / handles | [references/eina.md](references/eina.md) |
| `Ecore` core main loop (`ecore_main_loop`, `ecore_timer`, `ecore_idler`, `ecore_main_fd_handler`, `ecore_event`) | `tizen-core` (`<tizen_core.h>`) | [references/ecore-mainloop.md](references/ecore-mainloop.md) |
| `Ecore_IMF` (`<Ecore_IMF.h>`) | `tizen-core-imf` (`<tizen_core_imf.h>`) | [references/ecore-imf.md](references/ecore-imf.md) |
| `Ecore_Wl2` (`<Ecore_Wl2.h>`) | `tizen-core-wl` (`<tizen_core_wl.h>`) | [references/ecore-wl2.md](references/ecore-wl2.md) |
| `Eldbus` (`<Eldbus.h>`) | GDBus (`<gio/gio.h>`, pkg-config `gio-2.0`) — not a tcore library | companion skill [`eldbus-to-gdbus`](../eldbus-to-gdbus/SKILL.md) |

**Eldbus is supported through the companion skill, not through this skill's
tables.** tcore has no D-Bus API; the target is GDBus. `libeldbus` links
`libecore`, `libeina`, `libeo` and `libefl`, so a module that keeps Eldbus keeps
Ecore loaded however completely the rest is migrated — an EFL-free target must
migrate it. GDBus callbacks are dispatched by a tizen-core task as well as by the
Ecore main loop, so the D-Bus code can be converted before or after the main
loop. If the `eldbus-to-gdbus` skill is not available, leave the Eldbus code
untouched and report it rather than converting it from memory.

**Out of scope — do NOT migrate these** (leave them untouched): `EWK`/WebKit,
`Elementary` (`elm_*`), `Evas` (`evas_*`/`Evas_*`), `Ecore_X`/X11, `Edje`. If the
code mixes these with Ecore, see "Coexistence" below. When the module still depends
on them, stop and report as described in Step 1, pointing to the Native OneUI App
Migration guide and the VD UIFW contacts listed there.

## Golden rule: this skill is the contract — don't invent symbols outside it

The reference tables here ARE the verified API surface. They were checked
line-by-line against the upstream headers when the skill was built, precisely so
you can migrate **without** the tcore headers in front of you (you usually won't
have them). The rules that keep a migration honest:

- **If a `tizen_core_*` symbol is in this skill's tables, use it as written** —
  exact name, exact signature, exact enum spelling. They are transcribed from the
  headers, not paraphrased.
- **If a symbol is in neither a reference table nor
  [references/symbol-index.md](references/symbol-index.md), treat it as not existing.**
  The symbol index is generated from every public and internal tcore header at the
  pinned commits (every function prototype, enum member and callback typedef) — grep it
  for a name, don't read it whole. Do not invent a `tizen_core_*` name to fill a gap,
  don't derive one from the naming convention, and do not trust one from an old guide,
  blog post, or WIP patch — those are where the hallucinations come from. The mapping
  tables remain the guidance for *which* function replaces an Ecore call; the index only
  proves that a name exists and gives its exact prototype. When the skill says an Ecore
  API has *no tcore equivalent*, that is a verified fact: use the emulation recipe if the
  reference gives one, otherwise drop the feature, re-implement on raw Wayland via the
  native handles, or keep that path on Ecore behind the build flag.
- **Internal headers are covered too.** Some functions live only in
  `*_internal.h` (native-handle getters, `*_with_priority` idle/timer adders,
  cpu-boosting, the base-event filter/id functions, the GLib context getter,
  `tizen_core_wl_display_private_bind_interface`). The reference files name the ones that
  matter, and the symbol index marks every internal declaration.

[references/pitfalls.md](references/pitfalls.md) lists concrete cases where
popular guides and an early reference patch used symbols that **do not exist** in
the API (e.g. `tizen_core_wl_get_connected_display`,
`tizen_core_imf_context_init`, `tizen_core_wl_window_send_rotation_change_request`),
together with the verified replacement for each. Read it before you start so you
don't reproduce those mistakes.

> **Optional cross-check (only if you happen to have the headers).** On a build
> sysroot the tcore *devel* headers may be reachable
> (`pkg-config --cflags tizen-core tizen-core-imf tizen-core-wl` points at the
> include dir). If so, you may grep them to double-check a symbol — most useful
> for the "no tcore equivalent" notes, the one place a newer release could have
> *added* an API. This is a bonus, **not a prerequisite**: the skill is designed
> to be correct on its own, and the migration must not stall because the headers
> aren't there.

## Library facts (verified)

| Component | Include | pkg-config | Shared object | since_tizen |
|---|---|---|---|---|
| Base / main loop / events / channels | `<tizen_core.h>` (pulls in `tizen_core_event.h`, `tizen_core_channel.h`) | `tizen-core` | `libtizen-core.so` | 9.0 (a few APIs 10.0 / 11.0) |
| Input method framework | `<tizen_core_imf.h>` | `tizen-core-imf` (Requires: `tizen-core`) | `libtizen-core-imf.so` | 11.0 |
| Wayland client | `<tizen_core_wl.h>` (+ `<tizen_core_wl_internal.h>` for native handles) | `tizen-core-wl` (Requires: `tizen-core`) | `libtizen-core-wl.so` | 11.0 |

Conventions shared by all three libraries:

- **Opaque handles** end in `_h` (e.g. `tizen_core_wl_window_h`). No public structs
  for events/objects; you read fields through getter functions.
- **Error-code return + out-parameter** style. Almost every function returns an
  `int` error code (a `tizen_core_*_error_e` value) and writes its result through a
  trailing pointer arg. `TIZEN_CORE_*_ERROR_NONE` (== `TIZEN_ERROR_NONE` == 0) means
  success.
- **C99 types**: `bool`/`true`/`false` (from `<stdbool.h>`), not `Eina_Bool`.
- **GLib for collections** in tizen-core-wl (`GList *`); arrays + count elsewhere.
  tizen-core base exposes no list type at all. Ownership differs per getter — see "List
  and array ownership" in [references/ecore-wl2.md](references/ecore-wl2.md).
- **tizen-core is a GLib main loop.** The `"main"` task runs the default `GMainContext`;
  GDBus and `g_idle_add` callbacks run on it ("GLib interop" in
  [references/ecore-mainloop.md](references/ecore-mainloop.md)).
- No public header carries an export macro any more (tizen-core-imf/-wl dropped
  `EXPORT_API` from their public headers in 2026-11); only
  `<tizen_core_wl_internal.h>` still uses it. This changes nothing for callers.

## Questions and issues

Questions or issues about the tcore libraries themselves (a missing API, unexpected
behavior, a documentation gap) go to the library's issue board:

| Library | Where to report |
|---|---|
| tizen-core | Please register any questions or issues related to tizen-core on the issue board linked below.<br>(in-house issue board; the link is in the in-house copy of this skill) |
| tizen-core-wl | Please register any questions or issues related to tizen-core-wl on the issue board linked below.<br>(in-house issue board; the link is in the in-house copy of this skill) |
| tizen-core-imf | Please register any questions or issues related to tizen-core-imf on the issue board linked below.<br>(in-house issue board; the link is in the in-house copy of this skill) |

When the final report lists a `MIGRATION-GAP` caused by a missing tcore API, point the
user to the matching board. Questions about out-of-scope EFL (Evas / Elementary /
Ecore_Evas) follow Step 1 instead.

## Requirements

You can do the *migration edits* from this skill alone. These requirements are
about the **build/target environment that will compile and link the result** —
they are checked at build time on the build host, not something you need in front
of you while editing:

- **Tizen platform version**: `tizen-core` base is `since_tizen 9.0`;
  `tizen-core-imf` and `tizen-core-wl` are `since_tizen 11.0`. The device/SDK
  image you build against must ship these libraries.
- **pkg-config availability (on the build host)** — when you build, expect each to
  succeed:
  ```sh
  pkg-config --exists tizen-core     && echo "tizen-core ok"
  pkg-config --exists tizen-core-imf && echo "tizen-core-imf ok"
  pkg-config --exists tizen-core-wl  && echo "tizen-core-wl ok"
  ```
- **Header reachability at compile time**: `<tizen_core.h>`, `<tizen_core_imf.h>`,
  `<tizen_core_wl.h>` (and `<tizen_core_wl_internal.h>` for native handles) must
  resolve via the pkg-config cflags **when the migrated code is compiled**. (This
  is about the build sysroot — you do not need these headers to *write* the
  migration; the reference tables already carry their contents.)
- **Staged-migration decision**: decide whether to migrate in place or behind a
  `USE_TCORE_BACKEND` build flag (recommended for anything non-trivial — it keeps
  the ecore path building). See
  [references/build-and-packaging.md](references/build-and-packaging.md).
- **Out-of-scope deps stay**: do not remove `Evas`, `Elementary`, `EWK`, or
  `Ecore_X` — they are not part of this migration. `Eldbus` is removed only by
  following the companion `eldbus-to-gdbus` skill (it then needs `gio-2.0` in the
  build sysroot).

## Steps

Work through these steps in order. Each step links to a reference file with the
full verified mapping tables, enum tables, and before/after code.

### Step 1 — Inventory

Find what the target actually uses so you migrate only what's present:

```sh
grep -rwl --include=*.c --include=*.cpp --include=*.h -e 'Eina'        src/   # eina types
grep -rwl --include=*.c --include=*.cpp --include=*.h -e 'Ecore'       src/   # core + imf + wl + x...
grep -rl  -e 'Ecore_IMF' -e 'ecore_imf_'  src/                                # imf
grep -rl  -e 'Ecore_Wl2' -e 'ecore_wl2_'  src/                                # wl
grep -rl  -e 'ecore_timer' -e 'ecore_idler' -e 'ecore_main_' -e 'ecore_event_' src/  # main loop
grep -rl  -e 'Eldbus' -e 'eldbus_'        src/                                # d-bus (companion skill)
grep -rn  -e 'ecore_evas_wayland2_window_get' -e 'elm_win_wl_window_get' src/   # window taken from Ecore_Evas/Elementary
```

Separate the in-scope hits (eina / ecore main loop / ecore_imf / ecore_wl2, and
eldbus via the companion skill) from out-of-scope hits (evas, elm, ewk, ecore_x).
Build a checklist.

**Stop and report before editing** if the inventory shows any of the following.
Each one means the result will not be a straight conversion, and the choice — keep
that path on Ecore behind the backend flag, redesign it, or accept a partial
result — belongs to the user:

- **Out-of-scope EFL is still used** (`Evas`, `Elementary`, `Edje`, `Ecore_Evas`).
  In the Tizen build each of these libraries links `libecore` itself, so `libecore`
  stays loaded however much of the module you convert. Say so before starting.
  The most common form is an `Ecore_Wl2_Window` taken from the canvas
  (`evas_object_evas_get` -> `ecore_evas_ecore_evas_get` ->
  `ecore_evas_wayland2_window_get`, or `elm_win_wl_window_get`): there is no way to
  get a `tizen_core_wl_window_h` for it — see "Window owned by Ecore_Evas /
  Elementary" in [references/ecore-wl2.md](references/ecore-wl2.md).
  When the `Evas`, `Ecore_Evas` or `Evas_Object` is an **input of the module's own
  API** and is used only to reach the window, the report must **recommend changing
  that interface to take a `tizen_core_wl_window_h`** (an added `*_with_window`
  variant, or a new type value when the handle is a `void *` selected by a type),
  with the affected functions and callers. **Add, never reinterpret**: an existing
  function or type value keeps its EFL meaning. Rules: "Evas / Ecore_Evas /
  Evas_Object passed in through the module's interface" in the same file.
- **Core behavior relies on loop APIs that need restructuring, not mapping**:
  `ecore_event_message_*`, `ecore_main_loop_iterate` or nested main loops (see "Not
  1:1" and "GLib interop" in [references/ecore-mainloop.md](references/ecore-mainloop.md)).
  `ecore_main_loop_thread_safe_call_async/_sync` is **not** a stop condition: it has a
  mapping ("Thread -> main loop calls" in the same file).
- **A main feature depends on APIs listed as having no tcore equivalent and no
  emulation recipe** — for example IMF candidate panel or input mode ("Removed APIs"
  in [references/ecore-imf.md](references/ecore-imf.md)), or Wayland opaque regions or
  advanced data-offer operations ("Unsupported / removed" in
  [references/ecore-wl2.md](references/ecore-wl2.md)) — so it would have to be
  re-implemented on raw Wayland. Registry/globals access is not a stop by itself: bind
  the global with the internal `tizen_core_wl_display_private_bind_interface` (as dali
  and isf do) and list it in the report.

Report the affected functions and what each option would mean. Keeping a path on
Ecore is a valid outcome, but only as an explicit, reported decision — never a
silent one.

**When the decision is already made, or nobody can answer** — do not stall on the stop:

- **The user stated the decision in the request** (e.g. "keep the Evas parts on Ecore",
  "use the emulation recipes", "convert everything you can"): apply exactly that decision,
  mark the sites `MIGRATION-GAP`, and still report the stop-condition findings. Do not
  stretch it to cases it does not cover — those follow the next item.
- **Nobody can answer** (batch, CI, headless agent, no decision stated):
  1. convert everything that is in scope;
  2. keep each affected path on Ecore — behind the backend flag where the project has
     one — with a `MIGRATION-GAP` comment naming the stop condition;
  3. put the stop-condition findings and the open decisions at the **top** of the final
     report (before the list of changes), with the same detail the interactive report
     would have had, including the out-of-scope EFL pointers below.

Never invent a decision the user did not state.

**When the stop is caused by out-of-scope EFL** (the first item above, including a
window taken from an `Ecore_Evas` / Elementary object), the report must also tell the
user where to go next:

- Refer to the **Native OneUI App Migration** guide for how a UI module moves off
  Evas / Elementary / Ecore_Evas:
  (in-house guide; the link is in the in-house copy of this skill)
- For questions, contact **VD UIFW** (the contact names are in the in-house copy of
  this skill).

Put this pointer in the report to the user, not in source-code comments.

### Step 2 — Build system

Swap pkg-config modules, includes, and link flags. The recommended pattern is a
**build flag (`USE_TCORE_BACKEND`) that selects ecore or tcore at configure
time**, so the two backends can coexist during a staged migration. Full
CMake/meson/`.spec` snippets are in
[references/build-and-packaging.md](references/build-and-packaging.md).

### Step 3 — Foundational types (eina)

Replace `Eina_Bool`->`bool`, `EINA_TRUE/FALSE`->`true/false`,
`Eina_List`->`GList`/array+count, `EINA_LIST_FOREACH`->`g_list`/index loops,
`Eina_Stringshare`->`char*`/`const char*`, `Eina_Rectangle`->`tizen_core_wl_rect_s`.
See [references/eina.md](references/eina.md).

### Step 4 — Adopt the error-code + out-param idiom

Mechanically every "value-returning" Ecore call becomes a tcore call that returns
an error code and writes the value through a pointer. Convert call sites:

```c
// Ecore (direct return)
Eina_Bool maximized = ecore_wl2_window_maximized_get(win);

// tcore (error code + out-param)
tizen_core_wl_window_state_e state;
if (tizen_core_wl_window_get_state(win, &state) != TIZEN_CORE_WL_ERROR_NONE)
    /* handle error */;
bool maximized = (state == TIZEN_CORE_WL_WINDOW_STATE_MAXIMIZED);
```

### Step 5 — Per-module API conversion

Do these module by module, smallest first. Each reference file has the complete
verified function map, enum map, and worked examples:

1. **Main loop** — [references/ecore-mainloop.md](references/ecore-mainloop.md):
   `ecore_timer_*`, `ecore_idler_*`, `ecore_job_*`, `ecore_main_fd_handler_*`, `ecore_event_*`,
   and `ecore_main_loop_begin/quit` become `tizen_core_task_*` + `tizen_core_add_*`
   + `tizen_core_source_*` + `tizen_core_poll_fd_*`.
2. **Ecore_IMF** — [references/ecore-imf.md](references/ecore-imf.md).
3. **Ecore_Wl2** — [references/ecore-wl2.md](references/ecore-wl2.md).
4. **Eldbus** (if present) — follow the companion
   [`eldbus-to-gdbus`](../eldbus-to-gdbus/SKILL.md) skill for those files. It is a
   separate conversion with its own rules (GVariant, cancellation, explicit
   teardown); none of the `tizen_core_*` tables here apply to it.

**Headers that `<Ecore.h>` was pulling in.** `<Ecore.h>` includes `<Eina.h>`, which
includes most of libc (`<stdlib.h>`, `<string.h>`, `<stdio.h>`, `<unistd.h>`, `<math.h>`
...). `<tizen_core.h>` brings only `<stdbool.h>`, `<stdint.h>` and `<poll.h>` (plus `<errno.h>`
through `<tizen_error.h>`). After
removing an EFL include,
look at what the file calls (`free`, `malloc`, `atoi`, `exit`, `strdup`, `strcmp`, `strtok`,
`memset`, `printf`, `close` ...) and add the libc headers directly. The Tizen toolchain (GCC 14) reports an implicit
function declaration as an error, so a missing one breaks the build.

### Step 6 — Event model (the biggest structural change)

EFL `ecore_event_handler_add(ECORE_*_EVENT_*, cb, data)` + direct event-struct
field access becomes, in tizen-core-wl:

```c
tizen_core_event_h ev = NULL;
tizen_core_wl_display_get_event(display, &ev);             // get the event channel

tizen_core_wl_event_listener_h listener = NULL;
tizen_core_wl_event_add_listener(ev, TIZEN_CORE_WL_EVENT_FOCUS_IN,
                                 on_focus_in, user_data, &listener);
// ...
tizen_core_wl_event_remove_listener(ev, listener);
```

The callback signature and field access also change (user-data moves to the last
parameter; struct fields become getter calls). Details and the full event-type
table are in [references/ecore-wl2.md](references/ecore-wl2.md). The IMF callback
signature change is in [references/ecore-imf.md](references/ecore-imf.md).

**Event payloads that changed shape.** A 1:1 event name does not mean a 1:1 payload.
Before converting a handler, list every field of the Ecore event struct it reads and
find where each one comes from now. Known cases: the resource id that Ecore_Wl2 delivered
in `ECORE_WL2_EVENT_WINDOW_SHOW` `data[0]` arrives in a separate
`TIZEN_CORE_WL_EVENT_WINDOW_RESOURCE_ID` event; integer window ids become
`tizen_core_wl_window_h` handles ("The resource id moved to its own event" in
[references/ecore-wl2.md](references/ecore-wl2.md)).

**Keep every registration the original made.** If the original registered a handler
unconditionally, the converted code must too. Do not make it depend on the success of
an unrelated init step that the original did not depend on.

### Step 7 — Build, fix, and handle unsupported APIs

Compile. Some Ecore APIs have **no tcore equivalent** (listed per module in the
reference files and collected in [references/pitfalls.md](references/pitfalls.md)).
For each, choose: drop the feature, re-implement on raw Wayland via the native
handles in `<tizen_core_wl_internal.h>`, or keep that path on Ecore behind the
backend flag. Never invent a `tizen_core_*` name to fill a gap — if it isn't in
this skill's tables or in `references/symbol-index.md`, it isn't in the API.

Mark every such site with a `MIGRATION-GAP` comment that names the Ecore API and
the option chosen, so reviewers can find them with `grep -rn MIGRATION-GAP`:

```c
/* MIGRATION-GAP: ecore_wl2_window_opaque_region_set — no tizen-core-wl equivalent;
 * kept on Ecore behind USE_TCORE_BACKEND */
```

List every `MIGRATION-GAP` and its resolution in the final report.

A window obtained from an `Ecore_Evas` / Elementary object is the most frequent gap:
the comment must say that the window owner has to provide a way to obtain the
`tizen_core_wl_window_h`. Template and rules: "Window owned by Ecore_Evas /
Elementary" in [references/ecore-wl2.md](references/ecore-wl2.md). If the EFL object
is an input of the module's own interface, the comment (and the report) should
instead point to the recommended `tizen_core_wl_window_h` variant of that interface.

## Coexistence (staged migration)

tcore can run alongside Ecore during a staged migration. Several tcore-wl display
handles connecting to the same Wayland display share one connection through the
display cache (`tizen_core_wl_display_set_use_cache`, on by default); the header makes
no claim about sharing a connection with an EFL `ecore-wl2` display. Still prefer one
display handle owned by one component, and decide first who runs the loop ("Display
ownership and teardown" in [references/ecore-wl2.md](references/ecore-wl2.md), "Who owns
the loop" in [references/ecore-mainloop.md](references/ecore-mainloop.md)).
`tizen_core_imf_context_set_client_window(ctx, void *window)` takes a pointer to the
native window — pass a `tizen_core_wl_window_h`; the header documents no contract for
an `Ecore_Wl2_Window*`. Use the `USE_TCORE_BACKEND` build flag to migrate and test one
subsystem at a time. See
[references/build-and-packaging.md](references/build-and-packaging.md).

## Guidelines

Operating rules for the migration — follow them throughout:

- **Use the symbols exactly as this skill's tables give them.** They are
  transcribed from the verified headers; you do not need (and usually won't have)
  the headers to trust them. Don't paraphrase names, signatures, or enum spellings.
- **Never invent a `tizen_core_*` name** to fill a gap. If it is in neither a
  reference table nor `references/symbol-index.md`, treat the API as unsupported — drop the feature, re-implement on raw Wayland via
  `<tizen_core_wl_internal.h>`, or keep that path on Ecore — and mark the site
  `MIGRATION-GAP`. Don't pull a symbol from an old guide/patch to fill the gap
  (that's the #1 source of bad migrations).
- **Do not migrate out-of-scope code.** `Evas`, `Elementary`, `EWK`, `Ecore_X`
  stay on EFL. `Eldbus` is migrated only with the companion `eldbus-to-gdbus`
  skill — never by guessing GDBus calls from this skill.
- **Always check the returned error code** (`int`, compared against
  `TIZEN_CORE_*_ERROR_NONE`) — these are error-code + out-param APIs; the value comes
  back through a pointer, not the return.
- **Callback user-data is the LAST parameter** in every tcore callback, and event
  payloads are read through getter functions, not struct fields.
- **Never reintroduce EFL event structs (`Ecore_IMF_Event_*`, `Ecore_Wl2_Event_*`)
  or `#include <Ecore_IMF.h>` to read a `void *event_info`.** A tcore-only build
  drops `ecore-imf`/`ecore-wl2` from the include path, so it won't compile, and those
  structs aren't part of the tcore contract. Where tcore exposes no typed payload
  getter (e.g. IMF `DELETE_SURROUNDING`/`SELECTION_SET`/`COMMIT_CONTENT`), handle the
  event without dereferencing the payload, or keep that one feature on ecore behind
  the flag — see the "Event payloads (`event_info`)" table in
  [references/ecore-imf.md](references/ecore-imf.md). This was a real build-breaker. Do
  not cast those payloads to `char *` either: they are C++ structs (the internal-header
  route is described there as an option that must be reported).
- **Mind ownership**: free owned `char*` out-params; don't free borrowed `const char*`;
  free lists and arrays exactly as the per-getter table says ("List and array ownership"
  in [references/ecore-wl2.md](references/ecore-wl2.md) — `g_list_free`,
  `g_list_free_full(list, free)`, elements first, or not at all); don't destroy event
  objects after a successful emit.
- **Filter Wayland events by window.** Listeners are display-wide; every callback that
  replaced an `ev->win` check must read the event's window and compare it with its own.
- **Prefer the `USE_TCORE_BACKEND` flag** for staged migration so the ecore build
  keeps working while you convert one subsystem at a time.

## Verification checklist

- [ ] Every file that lost an EFL include now includes the libc headers it uses
      directly (`<stdlib.h>`, `<string.h>`, `<stdio.h>`, `<unistd.h>`).
- [ ] Every new `tizen_core_*` / `TIZEN_CORE_*` name appears in a reference table or in
      `references/symbol-index.md` (grep it), with the same prototype.
- [ ] All `Eina_Bool`/`EINA_TRUE`/`EINA_FALSE` removed (or behind the ecore flag).
- [ ] Every converted call checks the returned error code.
- [ ] No names from before this revision's pinned versions remain — the old names in
      the "API changes" table of `references/pitfalls.md`, e.g.
      `tizen_core_imf_*_callback` (removed in tizen-core-imf 0.2.22),
      `TIZEN_CORE_WL_ERROR_NOT_SUPPORTED` (removed in tizen-core-wl 0.2.7),
      `tizen_core_wl_egl_window_native_get`, `..._find_window_by_wl_surface` without
      `_private_`, `..._interactive_move_done`, `tizen_core_wl_data_drag_action`
      without `_e`.
- [ ] Callback signatures updated (user-data is now the **last** parameter).
- [ ] Event structs replaced with getter calls; handlers register via
      `*_event_add_listener` on the handle from `*_display_get_event`.
- [ ] Allocated out-params freed correctly (per-getter table in ecore-wl2.md; IMF notes).
- [ ] Every Wayland event callback filters by window; timer callbacks that can restart the
      timer handle the restart-then-`false` case; keygrab removal uses `NULL` first.
- [ ] pkg-config / link flags / includes swapped; project builds clean.
- [ ] Any Step 1 stop condition was reported to the user before editing — or, in a run
      where nobody could answer, the affected paths stayed on Ecore with `MIGRATION-GAP`
      and the findings head the final report; a stop caused by out-of-scope EFL points to
      the Native OneUI App Migration guide and the VD UIFW contacts.
- [ ] Every place that takes an `Ecore_Wl2_Window` from an `Ecore_Evas` / Elementary
      object carries a `MIGRATION-GAP` comment asking the window owner for a
      `tizen_core_wl_window_h` getter; none casts or stubs the handle.
- [ ] Every public function that takes an `Evas` / `Ecore_Evas` / `Evas_Object` only to
      reach the window was reported with a recommended `tizen_core_wl_window_h`
      variant (whole set, callers listed); none was changed without agreement.
- [ ] Unsupported APIs explicitly resolved (dropped, re-implemented, or kept on ecore),
      each marked `MIGRATION-GAP` and listed in the final report.
- [ ] Eldbus code, if any, was migrated with the `eldbus-to-gdbus` skill, or is
      reported as still on Eldbus (which keeps `libecore` linked). `E_DBus` (`e_dbus_*`,
      `<E_DBus.h>`) or raw libdbus is **not** Eldbus — report it, don't route it to that
      skill.

## Troubleshooting

Common failure modes and where to look. The full list of traps —including the
verified set of symbols that look real but **do not exist** in the current
headers— is in [references/pitfalls.md](references/pitfalls.md).

- **`implicit declaration of function 'free'` / `'strdup'` / `'exit'` / `'atoi'` after
  removing `<Ecore.h>` or `<Eina.h>`** — those headers were providing libc
  transitively; add `<stdlib.h>`, `<string.h>`, `<stdio.h>`, `<unistd.h>`
  as the file needs them (Step 5).
- **"undefined reference to `tizen_core_*`" at link time.** The symbol is from a
  guide/old patch and isn't in the API. Grep it in
  [references/symbol-index.md](references/symbol-index.md) and check
  [references/pitfalls.md](references/pitfalls.md); well-known bogus names:
  `tizen_core_wl_get_connected_display`,
  `tizen_core_wl_window_send_rotation_change_request`,
  `tizen_core_wl_display_set_tizen_core`, `tizen_core_imf_context_init`. Use the
  verified replacements in [references/pitfalls.md](references/pitfalls.md).
  Names that **used to exist** and were renamed are another common cause:
  `tizen_core_imf_context_add_event_callback` (now `..._add_event_cb`),
  `tizen_core_wl_egl_window_native_get` (now `..._get_native_egl_window`), and the
  others in the "API changes since the previous skill revision" table.
- **IMF callback is not removed.** `tizen_core_imf_context_del_event_cb` (and the
  other `del_*_cb`) only remove a registration whose callback **and user_data** both
  match the `add_*_cb` call — pass the same `user_data`.
- **Wrong values passed to callbacks.** A migrated Ecore callback compiles but
  misbehaves because tcore moved user-data to the **last** parameter and (for WL)
  the event payload to the **first**. Fix the signature and body, don't just cast.
- **`x = tizen_core_..._get(...)` won't compile.** Getters return an error code;
  the value comes via a trailing `&out` pointer.
- **Timer fires far too fast/slow.** `tizen_core_add_timer` takes **milliseconds**
  (`unsigned int`); `ecore_timer_add` took seconds (`double`). Multiply by 1000.
- **Native `wl_surface`/`wl_display` not found.** Use the public
  `tizen_core_wl_window_get_native_surface` / `tizen_core_wl_display_get_native_display`
  (cast the `void *` result), or the typed `tizen_core_wl_window_private_get_wl_surface`
  / `tizen_core_wl_display_private_get_wl_display` from `<tizen_core_wl_internal.h>`.
- **Mouse in/out lands at (0,0), or a handler reacts to another window's event.** Read
  `MOUSE_IN`/`MOUSE_OUT` with `tizen_core_wl_event_mouse_io_get_position`, and filter every
  listener by window — see "Event handle families" in
  [references/ecore-wl2.md](references/ecore-wl2.md).
- **A feature has no tcore API.** Expected for some Tizen window extensions — see
  the "Tizen window extensions" and "Unsupported / removed" sections in
  [references/ecore-wl2.md](references/ecore-wl2.md).
