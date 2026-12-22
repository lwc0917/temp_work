---
name: eldbus-to-gdbus
description: >-
  Migrate Tizen native C/C++ D-Bus code off EFL's Eldbus library onto GDBus
  (GIO, gio-2.0). Covers eldbus_init/connection -> g_bus_get, Eldbus_Object/
  Eldbus_Proxy calls -> g_dbus_connection_call, Eldbus_Message and
  Eldbus_Message_Iter -> GVariant, Eldbus_Pending -> GCancellable,
  eldbus_signal_handler_add -> g_dbus_connection_signal_subscribe,
  eldbus_name_* -> bus-daemon calls / g_bus_watch_name, and
  eldbus_service_interface_register -> g_dbus_connection_register_object with
  introspection XML. Use this when removing the `eldbus` pkg-config module or
  `<Eldbus.h>` include, when a task mentions "eldbus to gdbus", "eldbus removal",
  "replace eldbus with gio", "D-Bus without EFL", or as a companion to the
  ecore-to-tcore and eina-to-glib migrations when the target must end up with no
  EFL library.
license: Apache-2.0
metadata:
  author: Samsung Electronics
  last-updated: '2026-12-22'
  recommended-model: sonnet  # Sonnet at medium effort passed every evaluation task; see "Which model to use"
  recommended-effort: medium
  verified-against:
    efl: 1.25.1 (src/lib/eldbus, Tizen fork; first written against commit b0f61b1, re-checked on the public tizen branch at 7e565520e4)
    gio: 2.80.5 headers (Tizen build sysroot, armv7l); run-time behavior on 2.80 with a private session bus
    tizen-core: 0.4.9 (main-context behavior only)
  keywords:
  - eldbus to gdbus
  - eldbus removal
  - gdbus
  - gio-2.0
  - GVariant
  - D-Bus
  - EFL dependency removal
  - tizen
---

# Eldbus -> GDBus migration

This skill converts Tizen native D-Bus code from EFL's **Eldbus** to **GDBus**, the
D-Bus implementation in GIO (`gio-2.0`). The wire protocol is the same on both
sides, so other processes see no difference when the conversion is correct. What
changes is everything inside the process: the value model, callback shapes,
cancellation, lifetimes and the main-loop coupling.

Companion skills: `ecore-to-tcore` (main loop, IMF, Wayland) and `eina-to-glib`
(data types). This one is independent of both — GDBus callbacks are dispatched
under tizen-core, and under the Ecore main loop when EFL is built with GLib
integration and it is active (Tizen's EFL packaging builds it that way; see
[references/connection-and-mainloop.md](references/connection-and-mainloop.md#main-loop-who-delivers-the-callbacks)),
so D-Bus code can be migrated before or after the main loop.

The tables in `references/` were checked against the Eldbus sources and the GIO
headers below, and the GDBus behaviors they rely on were reproduced with a test
program on a private session bus. Use them as the contract; they are meant to be
sufficient without either source tree at hand.

| Side | Library | pkg-config | Verified against |
|---|---|---|---|
| from | Eldbus (`libeldbus.so`, on top of libdbus-1 + Ecore) | `eldbus` | efl 1.25.1, `src/lib/eldbus`, Tizen fork (commit `7e565520e4`) |
| to | GDBus (`libgio-2.0.so`) | `gio-2.0` (+ `gio-unix-2.0` for fd passing) | 2.80.5 headers (Tizen build sysroot) |

Mappings recorded as verified on **2026-12-18**, revised **2026-12-21** (see
"Changes in this revision"). The GDBus API used here is long-standing (nothing
newer than GLib 2.54, `G_BUS_NAME_OWNER_FLAGS_DO_NOT_QUEUE`), so no
version-specific fallbacks are needed on Tizen.

## How the two libraries differ

| | Eldbus | GDBus |
|---|---|---|
| Arguments | read/written in place through `Eldbus_Message_Iter` | one immutable `GVariant` tuple in, one out |
| Client handle | `Eldbus_Connection` -> `Eldbus_Object` -> `Eldbus_Proxy` | just the `GDBusConnection` plus bus name, path and interface strings |
| Reply callback | `(data, msg, pending)`; errors are error *messages* | `GAsyncReadyCallback`; you call `*_finish`, errors are `GError` |
| Cancel | synchronous: callback runs inside the cancel call | asynchronous: callback runs later with `G_IO_ERROR_CANCELLED` |
| Teardown | releasing a handle deletes its signal handlers and cancels its calls | nothing implicit — unsubscribe / unregister / cancel yourself |
| Service | C tables of methods/signals/properties; handler returns the reply, never checked | introspection XML + one handler per interface; you complete a `GDBusMethodInvocation`, and a reply that does not match the XML out args is **dropped** |
| I/O | Ecore main loop | GIO worker thread; callbacks on the caller's `GMainContext` |
| Bus loss | Ecore exit event (session-bus connections only) | `SIGTERM` for shared bus connections unless disabled |

Each row is a place where a line-by-line rename compiles and misbehaves.
[references/pitfalls.md](references/pitfalls.md) shows them with code — **read it
before editing**.

## Which model to use

Measured in December 2026 on six tasks: three real Eldbus removals in Enlightenment and
its modules (a small client, a 2,040-line service with 33 methods, a module service)
graded by a GBS build and a D-Bus contract check, two modules graded by hidden behavior
tests on a private bus under ASan, and one scope case; the real conversions were also
reviewed blind, handler by handler.

| Model, effort | Result | Cost per module |
|---|---|---|
| Sonnet-class, **medium** (recommended) | 6 of 6 passed; no defect found in review | about $0.2 - $1.2, 1 - 4 min |
| Opus-class, low | 6 of 6 passed; no defect found in review | about twice the cost |
| Sonnet-class, low | not recommended: 4 of 5 runs passed; the one that skipped the reference files read the remote error name with the wrong function | |

Higher effort levels did not change the outcome on these tasks. Whatever the model,
build the result and exercise each method once against the running service: a reply
that does not match the introspection XML compiles and then hangs the caller.

## Before the first edit (required)

`SKILL.md` is the procedure; the mappings and the behavior differences are in
`references/`. A conversion done from this file alone is where wrong calls come from.

1. List what the code does with Eldbus (`grep -n -E 'eldbus_|Eldbus_|ELDBUS_'`): calls,
   signals, names, service side.
2. **Read the reference file of every area you found, in full, before editing** (the
   Scope table below maps area -> file), then read `references/pitfalls.md`.
3. Three rules that are wrong most often when the references are skipped:
   - The D-Bus error name of a failed call is `g_dbus_error_get_remote_error(error)`
     (free it with `g_free`; `NULL` when the error has no D-Bus name, e.g. a local
     timeout or cancel). `g_dbus_error_encode_gerror`
     is not that. Strip the `GDBus.Error:<name>: ` prefix with
     `g_dbus_error_strip_remote_error` only after reading the name.
   - A method reply must be a tuple that matches the method's `out` signature in the
     introspection XML, otherwise GDBus drops it and the caller waits for the timeout.
   - Cancelling a call is asynchronous: the callback still runs, with
     `G_IO_ERROR_CANCELLED`. It must not touch an object that was freed meanwhile.

## Scope

In scope:

| From (Eldbus) | To (GDBus) | Reference |
|---|---|---|
| `eldbus_init`, `eldbus_connection_get`, private/address connections, connection events and data, lifetime, main loop, fork | `g_bus_get_sync`, `g_dbus_connection_new_for_address_sync`, `"closed"` signal, `GObject` data/weak refs | [references/connection-and-mainloop.md](references/connection-and-mainloop.md) |
| `Eldbus_Message`, `Eldbus_Message_Iter`, `eldbus_message_arguments_get/append`, containers, fixed arrays, fds | `GVariant`, `GVariantBuilder`, `GVariantIter`, `GUnixFDList`, `GDBusMessage` | [references/messages-and-variants.md](references/messages-and-variants.md) |
| `Eldbus_Object`, `Eldbus_Proxy`, `eldbus_proxy_call/send/send_and_block`, `Eldbus_Pending`, timeouts, errors, properties, introspection | `g_dbus_connection_call*`, `GCancellable`, `GError`, `org.freedesktop.DBus.Properties`, `GDBusProxy` (property cache only), `GDBusNodeInfo` | [references/method-calls.md](references/method-calls.md) |
| `eldbus_signal_handler_add`, `eldbus_proxy_signal_handler_add`, match extras, `eldbus_name_owner_changed_callback_add`, `eldbus_name_request` and the other `eldbus_name_*` | `g_dbus_connection_signal_subscribe`, `g_bus_watch_name_on_connection`, calls to `org.freedesktop.DBus`, `g_bus_own_name_on_connection` | [references/signals-and-names.md](references/signals-and-names.md) |
| `eldbus_service_interface_register`, method/property callbacks, `eldbus_service_signal_emit`, `eldbus_service_property_changed`, fallback registration, object manager | `g_dbus_connection_register_object`, `GDBusInterfaceVTable`, `GDBusMethodInvocation`, `g_dbus_connection_emit_signal`, `g_dbus_connection_register_subtree` | [references/service.md](references/service.md) |
| `eldbus` pkg-config, includes, `.spec`, Tizen deprecation macro, verification | `gio-2.0` | [references/build-and-packaging.md](references/build-and-packaging.md) |

Out of scope — leave untouched:

- **Everything in the file that is not Eldbus.** Ecore, Eina, Evas, Elementary,
  Enlightenment helpers, logging macros and build flags are not part of this
  migration, even when they sit next to the D-Bus code. See "Golden rules".
  Exception: a function of the project being migrated whose own prototype
  carries an Eldbus type is in scope — see golden rule 3. A wrapper owned by
  another component (e.g. Enlightenment's `e_dbus_conn_*` seen from a module)
  is not edited; its call sites are converted.
- `Eldbus.Model` / `eldbus_model_*` (Efl.Model/Eo classes) — no GDBus equivalent;
  a module built on them needs a redesign. Report it.
- The D-Bus **interface** itself: names, paths, signatures, error names. Other
  processes depend on them; they must come out byte-for-byte identical.

## Golden rules

1. **Use GDBus symbols exactly as the tables give them** — name, argument order,
   ownership note.
2. **Never invent a `g_dbus_*` / `g_bus_*` / `g_variant_*` name.** If an Eldbus API
   has no row, or the row says "none", it has none: use the option listed, or mark
   the site `MIGRATION-GAP` and report it. A list of plausible-but-nonexistent
   names is in [references/pitfalls.md](references/pitfalls.md#19-symbols-that-do-not-exist).
   Not invented, but not GIO either: a project's own wrapper (e.g.
   Enlightenment's `g_dbus_conn_*`, declared in that project's headers) and
   Tizen's GLib-only helpers (see "Requirements"). Use a project wrapper only
   inside the project that defines it, and a Tizen GLib helper only where the
   existing code already calls it.
3. **Change Eldbus symbols and nothing else.** Do not convert neighbouring EFL
   code because it "probably will not work" without EFL — verify in the build
   sysroot or by building. Do not alter non-Eldbus types to make an edit compile.
   Do not restyle build files. Do not add state nothing reads. A function whose
   own prototype carries an Eldbus type (`Eldbus_Message *`,
   `Eldbus_Message_Iter *`, `Eldbus_Connection *`, `Eldbus_Proxy *` …) **must**
   change, together with its declaration in the project header and every caller,
   even across files; list each such prototype in the report
   ([references/service.md](references/service.md#eldbus-types-in-your-own-apis)).
   If that header is installed for other packages, do not change the function in
   place: add a GDBus-typed counterpart beside it, convert this package's callers,
   and report that the Eldbus-typed one remains for its outside users.
4. **Keep the wire contract identical.** Transcribe signatures, member names,
   argument order and error names from the old code; never improve them.
5. **Make lifetimes explicit.** For every object that used to own an
   `Eldbus_Proxy`, `Eldbus_Signal_Handler` or `Eldbus_Pending`, write down what it
   must now unsubscribe, unregister and cancel on teardown, and how its async
   callbacks avoid touching it afterwards.
6. **Report bugs the conversion exposes; fix them separately.** Only fix inside
   the migration what the conversion itself needs to be correct.

## Requirements

- `pkg-config --exists gio-2.0` in the build sysroot (and `gio-unix-2.0` if file
  descriptors are passed over D-Bus).
- A running main loop on the thread that makes the calls — tizen-core, a plain
  GLib loop, or Ecore built with GLib integration. See
  [references/connection-and-mainloop.md](references/connection-and-mainloop.md#main-loop-who-delivers-the-callbacks).
- You do **not** need the GLib or EFL sources to do the edits.

Tizen's GLib fork declares extra, non-upstream, blocking helpers in
`gio/gdbusconnection.h` (`g_dbus_request_name`, `g_dbus_release_name`,
`g_dbus_add_match`, `g_dbus_get_name_owner`, `g_dbus_get_connection_pid`, …).
They are known symbols when existing code uses them, but upstream GLib lacks
them; the tables use standard calls. Behavior on Tizen's kdbus build variant was
not verified.

## Steps

### Step 1 — Inventory

```sh
grep -rhowE 'eldbus_[a-z0-9_]+'   src/ | sort | uniq -c | sort -rn     # functions
grep -rhowE 'Eldbus_[A-Za-z0-9_]+' src/ | sort | uniq -c | sort -rn     # types
grep -rhowE 'ELDBUS_[A-Z0-9_]+'   src/ | sort | uniq -c | sort -rn     # macros
```

Classify what the module is:

- **client** (calls methods, listens to signals) — the common case;
- **service** (`eldbus_service_*`) — more work; check for fallback registration and
  object manager, which have limits in GDBus;
- **both**.

Stop conditions — gaps, not mappings
([references/service.md](references/service.md)): `eldbus_model_*`, a fallback
registration that serves paths more than one level deep (or whose depth the
code does not bound), `eldbus_service_object_manager_attach`.

- **Interactive** (someone can answer): stop and report them before editing.
- **Non-interactive**, or the request already states the decision: do not stall.
  Convert everything else that is in scope, leave the stop-condition paths on
  Eldbus with a `MIGRATION-GAP` comment saying what is missing, and put those
  findings at the top of the final report. Follow a decision the request states.

Also list:

- project functions whose prototypes carry Eldbus types (they will change, with
  their headers and callers — golden rule 3):
  `grep -rnE '(Eldbus_[A-Za-z_]+ *\*|Eldbus_Connection_Type)' --include=*.h .`;
- project wrappers around the connection (`*_dbus_conn_*` style helpers returning
  `Eldbus_Connection *`) and whether the project already has a GDBus counterpart
  ([references/connection-and-mainloop.md](references/connection-and-mainloop.md#project-wrappers-around-the-connection)).

Also record the D-Bus contract as it is now: every bus name, object path,
interface, member and signature string. You will diff against this at the end.

### Step 2 — Build system

Swap `eldbus` for `gio-2.0` in CMake/meson/autotools and the `.spec`, and
`#include <Eldbus.h>` for `#include <gio/gio.h>`. Change nothing else in those
files. If the file still needs Eina/Ecore headers it was getting through
`<Eldbus.h>`, add those includes explicitly. If Step 1 left paths on Eldbus as
`MIGRATION-GAP`, add `gio-2.0` and keep `eldbus` (and `<Eldbus.h>` in those files).
[references/build-and-packaging.md](references/build-and-packaging.md).

### Step 3 — Connection and ownership plan

Replace `eldbus_init`/`eldbus_shutdown` and the connection getter (or the
project wrapper's GDBus counterpart, if it has one). Decide exit-on-close. Then, **before converting calls**, list per owner object which
proxies, signal handlers and pendings it held; these become stored strings,
subscription ids and one `GCancellable`.
[references/connection-and-mainloop.md](references/connection-and-mainloop.md).

### Step 4 — Arguments: messages and iterators -> GVariant

Convert how arguments are built and read. Mind `b` (4 bytes), `&s` (borrowed) and
the missing type check.
[references/messages-and-variants.md](references/messages-and-variants.md).

### Step 5 — Method calls, replies, errors, cancellation

Convert each call together with its reply callback. Add the `*_finish` call, the
`GError` handling, the cancelled-first check and the unref of the result.
[references/method-calls.md](references/method-calls.md).

### Step 6 — Signals and names

Convert subscriptions (argument order!), name watching and name ownership. Store
every id; unsubscribe in teardown.
[references/signals-and-names.md](references/signals-and-names.md).

### Step 7 — Service side (if present)

Turn the description tables into introspection XML, the per-method callbacks into
one `method_call` dispatcher, the property callbacks into `get_property` /
`set_property`, and signal emission by index into emission by name. Every reply
must have exactly the XML's out signature: GDBus drops a mismatched reply and the
caller times out. In particular, a former empty reply or `return NULL` on a
method **with** out args must not become `return_value(invocation, NULL)`.
[references/service.md](references/service.md#the-reply-must-match-the-xml).

### Step 8 — Teardown

Go through every former `eldbus_proxy_unref`, `eldbus_object_unref`,
`eldbus_connection_unref`, `eldbus_signal_handler_del`,
`eldbus_service_interface_unregister` and `eldbus_pending_cancel` site. Each must
now end with the explicit GDBus cleanup from your Step 3 list, and no async
callback may dereference a freed owner.

### Step 9 — Verify

Building is necessary, not sufficient.

```sh
readelf -d path/to/binary | grep NEEDED | grep -i eldbus
nm -D --undefined-only path/to/binary | grep ' eldbus_'
grep -rnwE 'eldbus_[a-z0-9_]+|Eldbus_[A-Za-z0-9_]+|ELDBUS_[A-Z0-9_]+' src/
```

All three should print nothing, apart from paths deliberately left on Eldbus as
`MIGRATION-GAP` (then Eldbus stays linked; say so). Then:

- Diff the D-Bus contract against the Step 1 record: same names, paths, members,
  signatures (for a service, compare the output of `Introspect` before and after).
- Re-read the diff against [references/pitfalls.md](references/pitfalls.md).
- Confirm the diff touches nothing but Eldbus code and the one build dependency.
- Exercise the paths that changed behavior: cancel/teardown while a call is in
  flight, a timeout, an error reply, a signal after the owner is destroyed, bus
  restart if the process is a daemon.

State plainly in the final report what was built and run, and what was not.

## Guidelines

- **Map `Eldbus_Object` + `Eldbus_Proxy` to stored strings and
  `g_dbus_connection_call`.** Use `GDBusProxy` only where the old code used the
  Eldbus property cache.
- **Every async callback starts with `*_finish`, then the cancelled check.** Do
  not touch user data when the error is `G_IO_ERROR_CANCELLED`.
- **One `GCancellable` per owner**, passed to every call it makes, cancelled in
  its teardown.
- **Read `b` into a `gboolean`**, strings with `&s`, and type-check anything that
  came from another process (`reply_type`, or `g_variant_is_of_type`).
- **Unref what you receive** (`GVariant` results, `GError`s); **do not unref what
  you pass** as floating `parameters`.
- **Complete every `GDBusMethodInvocation` exactly once**, on every return path,
  with a value whose type is exactly the XML out signature, or with an error
  reply. `g_dbus_method_invocation_return_gerror` does not free the `GError`;
  `g_dbus_method_invocation_take_error` does.
- **Keep signal ids and registration ids** next to their owner and release them
  explicitly.
- **Timeouts need no conversion** (both are milliseconds, `-1` is default);
  `ELDBUS_TIMEOUT_INFINITE` becomes `G_MAXINT`. Test `ret == NULL`, not `error`.
- **For `eldbus_name_request` and friends, call the bus daemon methods directly**
  when the code inspects the reply code; `g_bus_own_name_on_connection` is not a
  drop-in.
- **Decide exit-on-close deliberately** for daemons and say what you chose.
- **Do not create GDBus connections before a `fork()`.**
- **Log through whatever the file already uses.** Do not switch logging systems
  as part of this migration.

## Verification checklist

- [ ] Every `g_dbus_*`, `g_bus_*`, `g_variant_*` symbol used appears in this
      skill's tables or in the GIO/GLib headers of the build sysroot. Exceptions
      that are known, not invented: the project's own wrappers (declared in its
      headers, used only inside it) and Tizen GLib helpers already used by the
      code (see "Requirements").
- [ ] D-Bus contract (names, paths, interfaces, members, signatures, error names)
      is unchanged from the Step 1 record.
- [ ] Every `GAsyncReadyCallback` calls its `*_finish`, handles
      `G_IO_ERROR_CANCELLED` before touching user data, and releases the
      `GVariant` / `GError`.
- [ ] No owner is freed while a call it started can still call back with it.
- [ ] Every `g_dbus_connection_signal_subscribe` id, `register_object` /
      `register_subtree` id and name watch/own id is released on teardown.
- [ ] `g_dbus_connection_signal_subscribe` arguments are in
      `(sender, interface, member, path, arg0)` order.
- [ ] No `g_variant_get` with `b` writes into a `bool` / `Eina_Bool`; strings use
      `&s` or are freed.
- [ ] Data from other processes is type-checked before unpacking; signal
      parameters always.
- [ ] Every method handler path completes the invocation exactly once, and every
      return path's value matches the XML out signature (`NULL` only for methods
      with no out args); every `GError` passed to `return_gerror` is freed.
- [ ] Project functions whose prototypes carried Eldbus types were changed with
      their headers and all callers, and are listed in the report.
- [ ] Timeout / cancel / remote-error checks use `GError` codes, not Eldbus error
      names.
- [ ] Exit-on-close behavior was decided for shared bus connections.
- [ ] Fallback registrations were checked for path depth; object-manager and
      `eldbus_model_*` use was reported, not silently dropped (non-interactive:
      left on Eldbus with `MIGRATION-GAP`, listed first in the report).
- [ ] Wire-visible changes that could not be avoided (e.g. `InvalidSignature` →
      `InvalidArgs` for wrong-signature calls, an error reply where Eldbus sent an
      empty one, a reply or XML changed where Eldbus sent other types than it
      declared) are listed in the report.
- [ ] The diff contains no non-Eldbus EFL changes, no build-flag restyling, no
      unused new state; exposed bugs are reported separately.
- [ ] `readelf` / `nm` / `grep` checks from Step 9 are clean on every binary the
      package builds.

## Troubleshooting

- **`warning: 'g_dbus_…' is deprecated`.** The build defines `TIZEN_DEPRECATION`;
  Tizen's GLib headers tag GDBus as non-public API. It is not an upstream
  deprecation. See
  [references/build-and-packaging.md](references/build-and-packaging.md#tizen-deprecated-warnings-on-every-g_dbus_-call).
- **`undefined reference to g_dbus_…` / `g_bus_…`.** The name does not exist; see
  [references/pitfalls.md](references/pitfalls.md#19-symbols-that-do-not-exist).
- **`unknown type name 'Eina_Bool'` / `Eina_List` after removing `<Eldbus.h>`.**
  The file used Eina independently and got the header through Eldbus. Add
  `#include <Eina.h>`; do not convert those types here.
- **The reply or signal callback never runs.** No main context is being iterated
  on that thread, or the process is blocked in a sync call. See pitfall 13.
- **Crash in a reply callback after an object was destroyed.** The call was
  cancelled or abandoned but the callback still arrived. See pitfalls 1 and 2.
- **Signal handler compiles but never fires.** `path` and `interface` are swapped
  in `g_dbus_connection_signal_subscribe` (GLib logs a `GLib-GIO-CRITICAL …
  g_dbus_is_interface_name` assertion and the id is 0), the handler filters on an
  `argN` that GDBus cannot match, or Ecore runs without GLib integration.
- **`GLib-CRITICAL … g_variant_get: assertion 'valid_format_string…' failed`.**
  The value does not have the type the format string says; outputs are
  uninitialized. Add a type check or a `reply_type`.
- **Stack corruption or a neighbouring field changing value after reading a
  boolean.** `"b"` written into a 1-byte variable.
- **Memory grows with each call.** A `"s"` unpack without `g_free`, a missing
  `g_variant_unref` on a reply, or a callback that never calls `*_finish`.
- **Callers of the migrated service hang until timeout.** A method handler path
  returns without completing the invocation, or completes it with a value whose
  type differs from the XML out args — look for `GLib-GIO-WARNING … Type of
  return value is incorrect` in the service's log.
- **`Object does not exist at path …` for paths that used to work.** They are more
  than one level below a subtree registration.
- **The process exits when the bus restarts.** Exit-on-close on a shared bus
  connection.
- **A sync call to your own service times out.** It was issued from the thread
  that would have to serve it.

## Changes in this revision

2026-12-21, re-checked against the GIO 2.80.5 source (Tizen fork), Eldbus at EFL
commit `7e565520e4`, and probes on a private bus (`dbus-run-session`):

- Replies are checked against the XML out signature; former empty/`NULL` replies
  on methods with out args, and replies of other types than declared (service.md,
  pitfall 10, Step 7, checklist).
- Error-reply family and `GError` ownership; `InvalidSignature` → `InvalidArgs`.
- Project prototypes carrying Eldbus types are in scope (golden rule 3,
  pitfall 18, service.md "Eldbus types in your own APIs").
- Project connection wrappers (Enlightenment `g_dbus_conn_*`) and Tizen GLib
  helpers as known, non-GIO symbols.
- "Call, then spin the Ecore loop" → `g_dbus_connection_call_sync`.
- Corrected: Eldbus initial name-owner call, Eldbus exit event on private session
  connections, swapped subscribe arguments (critical + id 0), Ecore/GLib
  integration conditions, GLib baseline 2.54.
- Non-interactive handling of stop conditions; autotools and transitive-dependency
  build notes; smaller fixes (fire-and-forget flag, `default_get`/`default_set`,
  daemon-side `NoReply`, shared Eldbus objects, varargs, static introspection).

2026-12-22, from running this skill on real migrations (Enlightenment's test helper,
display policy client and process manager module) and on behavior tests: a required
"Before the first edit" reading step that also states the three rules missed most
often (remote error name, reply tuple vs XML, asynchronous cancel), and model guidance
from measured results. No mapping changed.
