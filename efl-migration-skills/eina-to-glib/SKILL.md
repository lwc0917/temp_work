---
name: eina-to-glib
description: >-
  Migrate Tizen native C/C++ code off EFL's Eina library onto GLib (glib-2.0),
  with libc/pthread and dlog where GLib has no counterpart. Covers Eina_Bool and
  macros, Eina_List/Inlist/Array/Inarray/Hash -> GList/GQueue/GPtrArray/GArray/
  GHashTable, Eina_Stringshare/Strbuf/Binbuf and eina_str_* -> g_strdup/
  GRefString/GString/GByteArray, Eina_Lock/Thread/Thread_Queue -> GMutex/GThread/
  GAsyncQueue, eina_file/module/mempool, eina_log and EINA_SAFETY_* checks, and
  the Eina modules that have no GLib equivalent. Use this when removing the
  `eina` pkg-config module or `<Eina.h>` include, when a task mentions "eina to
  glib", "eina removal", "replace Eina_List with GList", "EFL dependency
  removal", or as the companion to the ecore-to-tcore migration when the target
  must end up with no EFL library at all.
license: Apache-2.0
metadata:
  author: Samsung Electronics
  last-updated: '2026-12-22'
  recommended-model: sonnet  # Sonnet at medium effort passed every evaluation task; see "Which model to use"
  recommended-effort: medium
  verified-against:
    efl: 1.25.1 (src/lib/eina, Tizen fork; first written against commit b0f61b1, re-checked on the public tizen branch at 7e565520e4)
    glib: 2.80.5 (Tizen build sysroot, armv7l)
  keywords:
  - eina to glib
  - eina removal
  - EFL dependency removal
  - Eina_List to GList
  - Eina_Hash to GHashTable
  - Eina_Stringshare
  - glib-2.0
  - tizen
---

# Eina -> GLib migration

This skill converts Tizen native code from EFL's **Eina** data-type library to
**GLib** (`glib-2.0`). It is the companion to the `ecore-to-tcore` skill: that one
removes the Ecore main loop / IMF / Wayland layers, this one removes the Eina
layer underneath so the binary can end up with **no EFL library at all**.

The mapping tables in `references/` were checked symbol-by-symbol against the Eina
sources and the GLib headers listed below. Use them as the contract: they are
meant to be sufficient without either source tree in front of you.

| Side | Library | pkg-config | Verified against |
|---|---|---|---|
| from | Eina (`libeina.so`) | `eina` | efl 1.25.1, `src/lib/eina`, Tizen fork (public `tizen` branch, commit `7e565520e4`) |
| to | GLib (`libglib-2.0.so`) | `glib-2.0` | 2.80.5 (Tizen build sysroot) |

Mappings recorded as verified on **2026-12-18** and corrected on **2026-12-21**
(see [Changes in this revision](#changes-in-this-revision)). Every GLib symbol
introduced after 2.58 is tagged "since 2.xx" in the tables. Tizen ships 2.80; on
an older sysroot check `pkg-config --modversion glib-2.0` and use the fallback
given in the same row where there is one, otherwise write the equivalent by hand.

## What Eina is, and why this is not a rename

Eina sits at the bottom of the EFL stack and depends on nothing but libc, so it
is main-loop neutral: nothing here touches the event loop. What makes the
migration non-mechanical is that the Eina containers and strings **behave
differently** from the GLib types with similar names:

- `Eina_List` caches its tail and count (append/count/last are O(1)); `GList` does
  not.
- `Eina_Hash` copies keys (except in stringshared tables) and takes pointer/int
  keys **by address**; `GHashTable`
  stores the key pointer and takes direct keys **by value**.
- `g_hash_table_insert` frees a replaced value; `eina_hash_set` returns it.
- `Eina_Stringshare` values with equal content are the same pointer; `g_strdup`
  results are not.
- `Eina_Bool` is a 1-byte integer that can hold flag bits; `bool` holds only 0/1
  and `gboolean` is 4 bytes.
- Eina defers list-node frees and tags nodes with a magic number, which masked
  use-after-free bugs that now read freed memory (a crash, or silently wrong
  results).

Each of these compiles cleanly when converted naively.
[references/pitfalls.md](references/pitfalls.md) lists them with before/after
code — **read it before editing**.

## Which model to use

Measured in December 2026 on seven tasks: three real Eina removals (download-provider,
e-mod-tizen-effect, e-mod-tizen-wl-textinput) graded by a GBS build and the libraries the
RPMs link, three modules graded by hidden behavior tests under ASan, and one boundary
case; some results were also reviewed blind for run-time defects.

| Model, effort | Result | Cost per module |
|---|---|---|
| Sonnet-class, **medium** (recommended) | 7 of 7 passed; no defect found in review | about $0.1 - $1.1, 1 - 4 min |
| Opus-class, low | 7 of 7 passed; one low-severity defect found in review (duplicate hash keys) | about twice the cost |
| Sonnet-class, low | not recommended: 6 of 7 runs passed, one did not build; it reads fewer reference files | |

Higher effort levels did not change the outcome on these tasks. Whatever the model,
build the result and read the diff against `references/pitfalls.md`.

## Before the first edit (required)

`SKILL.md` is the procedure; the mappings and the behavior differences are in
`references/`. A conversion done from this file alone is where wrong calls come from.

1. List the Eina modules the code uses (`grep -n -E 'eina_|Eina_|EINA_'`).
2. **Read the reference file of every module you found, in full, before editing** (the
   Scope table below maps module -> file), then read `references/pitfalls.md`.
3. Keep documented behavior identical: return values, ownership of returned strings and
   containers, ordering, and what happens on duplicate keys and on removal while iterating.

## Scope

In scope:

| From (Eina) | To | Reference |
|---|---|---|
| `Eina_Bool`, attribute/helper macros, `EINA_SAFETY_*`, `eina_log_*`, `eina_init`, `Eina_Error`, magic, refcount | C99 `bool`, `G_*` macros, `g_return_*`, dlog or `g_log`, nothing, errno/`GError` | [references/types-and-macros.md](references/types-and-macros.md) |
| `Eina_List`, `Eina_Inlist`, `Eina_Clist`, `Eina_Array`, `Eina_Inarray`, `Eina_Hash`, `Eina_Rbtree`, `Eina_Iterator` | `GList`, `GQueue`, `GPtrArray`, `GArray`, `GHashTable`, `GTree`, plain loops | [references/containers.md](references/containers.md) |
| `Eina_Stringshare`, `Eina_Strbuf`, `Eina_Binbuf`, `eina_str_*`, `Eina_Unicode`, `Eina_Tmpstr`, `Eina_Slstr` | `g_strdup` / `GRefString` / `g_intern_string`, `GString`, `GByteArray`, `g_strsplit` and the other GLib string helpers, `gunichar` | [references/strings.md](references/strings.md) |
| `Eina_Lock` family, `Eina_Thread`, `Eina_Thread_Queue`, `eina_file_*`, `Eina_Module`, `Eina_Prefix`, `Eina_Mempool`, `Eina_Counter` | `GMutex` family, `GThread`, `GAsyncQueue`, `GMappedFile`/`GDir`, `dlopen`/`GModule`, build-time paths, `g_malloc`, `GTimer` | [references/threads-and-system.md](references/threads-and-system.md) |
| `Eina_Rectangle`, `Eina_Tiler`, `Eina_Value`, `Eina_Promise`/`Eina_Future`, `Eina_Cow`, matrix/quaternion, simple XML, debug hooks | no GLib equivalent — options per module | [references/no-glib-equivalent.md](references/no-glib-equivalent.md) |
| `eina` pkg-config, includes, `.spec`, verification | `glib-2.0` (+ `dlog`) | [references/build-and-packaging.md](references/build-and-packaging.md) |

Out of scope — leave untouched:

- **Eina types at the boundary of an EFL API that is still in use**
  (`ecore_*`, `evas_*`, `elm_*`, `eldbus_*`, `ecore_wl2_*`, Eet data descriptors
  …), or of the **host application's API** when the code is a plug-in (e.g. an
  Enlightenment module's `e_*` calls — use the host's GList variants where it
  has them). An `Eina_List *` those functions return, or an `Eina_Bool` callback
  they call, is their contract. Migrate the EFL API first (see `ecore-to-tcore`), then the Eina
  types fall out with it.
- `Eo` / `Efl.*` object-model code, Eolian-generated code.
- Ecore itself — that is the `ecore-to-tcore` skill.

## Golden rules

1. **Use GLib symbols exactly as the tables give them.** Names, argument order
   and ownership notes are transcribed, not paraphrased.
2. **Never invent a `g_*` name.** If an Eina API has no row, or the row says "no
   equivalent", it has none: use the option listed, or flag the site with a
   `MIGRATION-GAP` comment and report it. A list of plausible-but-nonexistent
   names is in [references/pitfalls.md](references/pitfalls.md#16-symbols-that-do-not-exist).
3. **Convert semantics, not spelling.** For every container, decide key
   ownership, value ownership and the hot operations *before* choosing the GLib
   type.
4. **Do not change behavior the task did not ask for.** No refactors, no
   "while I'm here" fixes. A latent bug exposed by the conversion gets reported,
   and fixed only where needed for the conversion to be correct.
5. **Do not half-convert.** A translation unit mixing `Eina_List` and `GList` for
   the same data is worse than either. Finish a container end to end (creation,
   every access, destruction) or leave it.

## Requirements

- **GLib in the build sysroot**: `pkg-config --exists glib-2.0`. Tizen ships
  2.80; on 2.58–2.79 mind the "since" tags (see above).
- **dlog** (`pkgconfig(dlog)`) if logging moves to dlog, which is the usual choice
  on device.
- **A decision on staging**: migrate unconditionally, or behind the project's
  existing EFL-free backend flag. See
  [references/build-and-packaging.md](references/build-and-packaging.md).
- You do **not** need the GLib or EFL sources to do the edits.

## Steps

### Step 1 — Check that removing Eina is achievable

`libeina` is a dependency of every EFL library. If the target keeps linking any
of them, `libeina` stays loaded and the Eina types at those boundaries must stay.

```sh
grep -rhoE 'pkgconfig\((eina|ecore[a-z0-9-]*|evas|elementary|eldbus|edje|eet|eo|efl[a-z0-9-]*|enlightenment)\)' packaging/*.spec | sort | uniq -c
grep -rhoE '#include *<(Eina|Ecore[A-Za-z0-9_]*|Evas|Elementary|Eldbus|Edje|Eet|Eo|Efl[A-Za-z0-9_]*)\.h>' src/ | sort | uniq -c
```

`enlightenment` is there because a compositor module can pull in EFL through
its host. It counts only while the host itself still uses EFL: check the host's
`.pc` requirements and public headers — a host that has moved to GLib does not
keep `libeina` loaded. If other EFL modules (or an EFL-based host) remain and are not being
removed in the same effort:

- **Interactive:** stop and tell the user what the conversion would and would
  not achieve before changing code.
- **The request already asks for a partial result, or the run is
  non-interactive and nobody can answer:** do not stall. Run a **partial
  migration**: convert everything that is not at an EFL boundary, leave the
  boundary types as they are (see Out of scope), and put "libeina remains
  because …" (the modules or host that keep it) at the top of the final report.

The same rule applies to the other stop points (the Step 2 redesign gate, the
installed public headers): in a non-interactive run leave that part as it is,
convert the rest, and report it at the top.

### Step 2 — Inventory by Eina module

```sh
# which Eina APIs, how often
grep -rhowE 'eina_[a-z0-9_]+'    src/ | sort | uniq -c | sort -rn
grep -rhowE 'Eina_[A-Za-z0-9_]+' src/ | sort | uniq -c | sort -rn
grep -rhowE 'EINA_[A-Z0-9_]+'    src/ | sort | uniq -c | sort -rn
```

Sort the hits into three bins:

1. **Mapped** — has a row in a reference table.
2. **Gap** — listed in [references/no-glib-equivalent.md](references/no-glib-equivalent.md).
   If `Eina_Value`, `Eina_Promise`/`Eina_Future`, `Eina_Cow` or `Eina_Tiler` are used
   heavily, this is a redesign: report it instead of starting.
3. **Boundary** — the Eina value comes from or goes to an EFL API (or host API)
   still in use. These stay.

Also note whether Eina types appear in the project's **installed public
headers**. Changing those is an API/ABI decision for the user (see
[references/build-and-packaging.md](references/build-and-packaging.md#the-packages-own-pc-file-and-public-headers)).

### Step 3 — Build system

Swap `eina` for `glib-2.0` (and add `dlog` if used) in CMake/meson and the
`.spec`; replace `#include <Eina.h>` with `<glib.h>` and `<stdbool.h>`, then add
the libc headers that `<Eina.h>` was providing transitively. Snippets and the
staged-flag pattern: [references/build-and-packaging.md](references/build-and-packaging.md).

### Step 4 — Scalar types, macros, safety checks, logging

Mechanical and low risk; do it first so later diffs are readable.
`Eina_Bool` -> `bool` for truth values (a field used as flags or a counter keeps
`unsigned char` — find them with the grep in
[references/pitfalls.md](references/pitfalls.md#bool-holds-only-0-and-1)),
`EINA_UNUSED` -> `G_GNUC_UNUSED`,
`EINA_SAFETY_ON_NULL_RETURN_VAL(p, v)` -> `g_return_val_if_fail(p != NULL, v)`,
local `ERR`/`DBG` wrappers re-pointed at dlog, `eina_init()`/`eina_shutdown()`
deleted last. See [references/types-and-macros.md](references/types-and-macros.md).

### Step 5 — Strings

Decide the stringshare strategy **per field** (owned copy, interned `GRefString`,
or `g_intern_string`) by looking at how the field is compared and shared, then
convert `add`/`del`/`replace` and every comparison together. Then `Eina_Strbuf`
-> `GString` and the `eina_str_*` helpers. See
[references/strings.md](references/strings.md).

### Step 6 — Containers

One container at a time, in this order of increasing risk: `Eina_Array` ->
`GPtrArray`, `Eina_Inarray` -> `GArray`, `Eina_List` -> `GList`/`GQueue`,
`Eina_Inlist` -> embedded-link `GQueue`, `Eina_Hash` -> `GHashTable`.

For each container write down, before editing:

- who owns the elements / values, and who frees them on removal and on replace;
- for a hash: the key type, and whether the key memory outlives the entry;
- which operations run in loops (append, count, nth, lookup).

Then convert creation, every use, and destruction in one pass. See
[references/containers.md](references/containers.md).

### Step 7 — Threads, files, modules, memory

`Eina_Lock` -> `GMutex`, `Eina_Thread` -> `GThread` (mind the signal mask),
`Eina_Thread_Queue` -> `GAsyncQueue` (different shape), `eina_file_*` ->
`GMappedFile`/`GDir`, mempools -> `g_malloc`. See
[references/threads-and-system.md](references/threads-and-system.md).

### Step 8 — Gaps

Resolve each `MIGRATION-GAP` site with one of the options in
[references/no-glib-equivalent.md](references/no-glib-equivalent.md): a small
local helper (rectangles), a simpler explicit design (callback instead of
future), or keeping that piece on Eina behind the backend flag. List every gap
and the choice made in the final report.

### Step 9 — Verify

Building is necessary but not sufficient, because the main failure modes here
compile. After a clean build:

```sh
readelf -d path/to/libfoo.so | grep NEEDED | grep -Ei 'eina|ecore|evas|efl|eo\.so|elementary|eldbus'
nm -D --undefined-only path/to/libfoo.so | grep -E ' (eina_|_eina_|EINA_)'
grep -rnwE 'Eina_[A-Za-z0-9_]+|EINA_[A-Z0-9_]+|eina_[a-z0-9_]+' src/
```

For an **EFL-free target** all three print nothing. For a **partial migration**
the first two may still show EFL, and the grep must show only the boundary sites
listed in the final report; any other hit is unfinished work. The same recipe,
plus the package check, is in
[references/build-and-packaging.md](references/build-and-packaging.md#verify-the-dependency-is-really-gone).

The build does not see a file that is not compiled: confirm every edited `.c`
file is in the build (`make -n`, `compile_commands.json`, or the source lists), and
grep the edited files for the names in
[references/pitfalls.md](references/pitfalls.md#16-symbols-that-do-not-exist).

Then re-read the diff against [references/pitfalls.md](references/pitfalls.md),
and run the module's tests — paying attention to shutdown paths and to
removal-during-iteration, where the hidden lifetime bugs surface.

## Guidelines

- **`bool`, not `gboolean`**, for truth values in the project's own types and
  signatures; `unsigned char` for an `Eina_Bool` that carries flags. Use
  `gboolean` only where a GLib callback typedef requires it, and change the
  function's declared return type — never just cast the pointer.
- **String hash keys are `g_strdup`'ed** into a table created with `g_free` as
  the key destroy function, unless the key demonstrably outlives the entry.
- **Pointer and integer hash keys are passed by value** (`ptr`,
  `GINT_TO_POINTER(id)`), never by address.
- **Replacing a hash value frees the old one** when the table has a value destroy
  function. Remove the caller's manual free, or steal the old entry first.
- **Never call `g_list_length` to test for emptiness or inside a loop
  condition.** Use `list != NULL`, or a `GQueue`.
- **Removal while iterating uses the saved-next loop.**
- **Set list variables to `NULL` after `g_list_free` / `g_list_free_full`.**
- **A stringshare field that was compared with `==` needs every comparison
  changed**, or an interned `GRefString`.
- **Pair allocators**: `g_free` for GLib memory, `free` for libc memory; keep
  libc allocation where a public API promises `free()`.
- **Delete dead out-of-memory branches** instead of translating them — GLib
  aborts on allocation failure.
- **Prefer dlog over `g_log`** for anything that must be visible on a Tizen
  target; never map a log level to `g_error`.
- **Keep the diff reviewable**: one Eina module per commit-sized change, no
  unrelated cleanup.

## Verification checklist

- [ ] Step 1 confirmed that no remaining EFL API forces Eina to stay, or the
      result is a partial migration that the report states at the top.
- [ ] Every `g_*` / `G_*` GLib symbol used appears in this skill's tables. Helper
      macros defined in the project's or host's own headers (e.g.
      `G_LIST_FOREACH`) also count — they are project macros, not GLib API.
- [ ] No `Eina_Bool` became `gboolean` in a struct, public signature, or
      out-parameter.
- [ ] No `Eina_Bool` that is OR-ed, masked, shifted, incremented or compared with
      values other than 0/1 became `bool`.
- [ ] Every `GHashTable`: key ownership decided; pointer/int keys passed by value;
      64-bit keys not squeezed through `GINT_TO_POINTER`.
- [ ] Every former `eina_hash_set` / `eina_hash_modify` / re-`add` site checked for
      double free against the table's value destroy function.
- [ ] No `g_list_append` / `g_list_length` / `g_list_last` inside a loop over the
      same list.
- [ ] Every loop that removes elements uses the saved-next form.
- [ ] No `GList *` node is passed to a data API (`g_list_remove`, `g_list_find`,
      `g_list_index`).
- [ ] List variables are `NULL` after being freed.
- [ ] Former stringshare comparisons (`==`, pointer-keyed hashes) reviewed.
- [ ] `eina_str_split` results now freed with `g_strfreev`.
- [ ] `g_string_insert` / `g_string_erase` argument order and units re-checked.
- [ ] Threads created with `g_thread_new` have the intended signal mask; every
      `GThread` is joined or unreferenced.
- [ ] Safety checks that guard real control flow are explicit `if`s, not
      `g_return_*`.
- [ ] `eina_init()` / `eina_shutdown()` removed only after the last Eina call.
- [ ] Every `MIGRATION-GAP` is resolved or reported.
- [ ] `readelf` / `nm` / `grep` checks from Step 9 are clean (EFL-free target), or
      show only the boundary sites the report lists (partial migration).
- [ ] Every edited source file is part of the build.
- [ ] Public headers and the package's `.pc` no longer mention Eina, or the
      API/ABI change was agreed with the user.

## Troubleshooting

- **`unknown type name 'bool'` / implicit declaration of `printf`, `close`,
  `fabs`.** `<Eina.h>` was supplying `<stdio.h>`, `<unistd.h>`, `<math.h>`
  transitively and `<glib.h>` does not; add the libc includes and `<stdbool.h>`.
- **`undefined reference to g_…`.** The name is not a GLib function. Check
  [references/pitfalls.md](references/pitfalls.md#16-symbols-that-do-not-exist)
  and the table for the Eina API you were converting.
- **`implicit declaration of g_unlink` / `g_stat`.** They live in
  `<glib/gstdio.h>`, not `<glib.h>`.
- **`g_module_*` undefined at link time.** `GModule` is a separate library:
  `pkgconfig(gmodule-2.0)`, or switch to `dlopen`.
- **Hash lookups always miss after conversion.** A pointer/int key is still
  passed as `&key`, or a string-keyed table was created with `g_direct_hash`.
- **Hash keys turn to garbage later.** A string key was inserted without
  `g_strdup` and its buffer was reused or freed.
- **Double free / crash at `g_hash_table_insert` or table destroy.** The value
  destroy function and a leftover manual free both release the old value.
- **Crash in a list loop that used to work.** A node is removed inside a
  non-safe loop, or a saved node pointer is used after removal. Eina's deferred
  free was hiding it.
- **Strings that used to match no longer do.** Pointer comparison of former
  stringshares.
- **Startup or a hot path got slower.** `g_list_append` / `g_list_length` in a
  loop; switch that container to `GQueue` or `GPtrArray`.
- **`GLib-CRITICAL … assertion 'str != NULL' failed`.** A `g_ref_string_*`,
  `g_str_has_prefix` or `g_str_has_suffix` call received `NULL`. Stringshare
  calls and `eina_str_has_suffix` were NULL-tolerant: add the guard shown in
  [references/strings.md](references/strings.md). `eina_str_has_prefix` was not
  (it crashed), so that `NULL` is a pre-existing bug — report it.
- **Crash in `strcmp` under `g_str_equal`.** `NULL` reached `g_str_equal`, which
  has no NULL check. Use `g_strcmp0(a, b) == 0`.
- **A flag test that used to work is always false.** An `Eina_Bool` holding flag
  bits became `bool`; see
  [references/pitfalls.md](references/pitfalls.md#bool-holds-only-0-and-1).
- **A removed element is still in the list / crash on the next walk.** A
  `GList *` node was passed to `g_list_remove`; see
  [references/pitfalls.md](references/pitfalls.md#17-a-list-node-passed-where-the-data-is-expected).
- **Log lines disappeared on the target.** They went to `g_log` (stderr) instead
  of dlog, or use `g_debug`/`g_info` without `G_MESSAGES_DEBUG`.
- **`libeina.so` still in `NEEDED`.** Another linked library or object still uses
  Eina; `nm -D --undefined-only` on each input shows which.

## Changes in this revision

2026-12-21, from a review against the GLib 2.80.5 headers and the Eina sources,
behavior tests on Eina 1.26 / GLib 2.72, and the e-mod-tizen-gesture,
e-mod-tizen-wm-policy and starter migrations:

- `Eina_Bool` -> `bool` only for truth values; flag/counter fields keep
  `unsigned char` (grep and pitfall added); `gboolean x : 1` warned against.
- `EINA_DBL_NONZERO` / `EINA_FLT_NONZERO` and `eina_dbl_exact` rows corrected.
- Stringshare strategy B: every row now yields interned strings; which
  `g_ref_string_*` constructors intern is stated.
- Partial migrations: non-interactive runs no longer stall at Step 1; Step 9
  states the expected residue; one verification recipe.
- Project-provided GLib helper macros (Enlightenment `e_types.h`), node-vs-data
  pitfall, Eet/host-API boundaries, and several NULL-handling, signal-mask,
  `eina_str_split("")` and `eina_convert_atod` corrections.
- The efl commit `b0f61b1` first cited under `verified-against` is not on the
  public `tizen` branch of `platform/upstream/efl`; the Eina facts in this
  revision were re-checked against that branch at `7e565520e4` (1.25.1).

2026-12-22, from running this skill on real migrations (download-provider,
e-mod-tizen-effect, e-mod-tizen-wl-textinput) and on behavior tests: a required
"Before the first edit" reading step, and model guidance from measured results. No
mapping changed.
