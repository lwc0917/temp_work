# Ecore core main loop -> tizen-core

> Verified against tizen-core **0.4.9** (commit `e566091`, branch `tizen`, 2026-12-15) — provenance, not a version you must match. No public symbol or signature changed between 0.4.2 (the previous revision of this skill) and 0.4.9; the header only gained behavior notes (signal mask, source removal, error cases), reflected below. This file is the verified contract, so you don't need the tcore headers to use it.

> **Questions and issues:** Please register any questions or issues related to tizen-core on the issue board linked below.
> (in-house issue board; the link is in the in-house copy of this skill)

Header: `<tizen_core.h>` (also pulls in `tizen_core_event.h`, `tizen_core_channel.h`).
pkg-config: `tizen-core`. Library: `libtizen-core.so`. since_tizen 9.0.
**No export macro.** All functions return `int` (`tizen_core_error_e`) unless noted;
`tizen_core_init`/`tizen_core_shutdown` return `void` and `tizen_core_ready`
returns `bool`.

`tizen_core_error_e`: `TIZEN_CORE_ERROR_NONE`, `TIZEN_CORE_ERROR_INVALID_PARAMETER`,
`TIZEN_CORE_ERROR_OUT_OF_MEMORY`, `TIZEN_CORE_ERROR_INVALID_CONTEXT` (`TIZEN_ERROR_APPLICATION | 0x01`).

## Concepts

| Ecore concept | tizen-core concept |
|---|---|
| The implicit single main loop | A **task** (`tizen_core_task_h`) that owns a **core** (`tizen_core_h`, the loop) |
| `ecore_main_loop_begin()` | `tizen_core_task_run(task)` (blocking) |
| `ecore_main_loop_quit()` | `tizen_core_task_quit(task)` |
| timer / idler / fd handler / poller | a **source** (`tizen_core_source_h`) added to a core |
| `ecore_job_add` (run once on the next loop pass) | an idle job whose callback returns `false` (see "Jobs" below) |
| `Ecore_Fd_Handler` poll flags | `tizen_core_poll_fd_h` + `tizen_core_poll_event_e` |

A source is created either by a convenience adder (`tizen_core_add_idle_job`,
`tizen_core_add_timer`) or built manually (`tizen_core_source_create` + phase
callbacks + `tizen_core_add_source`). Sources are removed with
`tizen_core_remove_source`. Idle/timer callbacks return **`bool`**: `true` to keep
the source, `false` to remove it (same contract as `ECORE_CALLBACK_RENEW` /
`ECORE_CALLBACK_CANCEL`).

## Getting a core handle

Convenience adders need a `tizen_core_h`. Obtain it once and reuse:

```c
tizen_core_h core = NULL;
if (tizen_core_find("main", &core) != TIZEN_CORE_ERROR_NONE || !core)
    tizen_core_find_from_this_thread(&core);
```

## Who owns the loop

Decide this before converting `ecore_main_loop_begin`. Most modules do not own the loop.

| Module kind | What to do | Seen in |
|---|---|---|
| **Application** that ran `ecore_main_loop_begin` itself | `tizen_core_init()`, create `"main"` with `use_thread = false`, `tizen_core_task_run` (see "Init / loop run") | — |
| App built on an **app framework** (`service_app_main`, `ui_app_main`, app-core / widget / component-based tcore variants) | The framework creates and runs the loop. Do not create or run `"main"`; get the core with `tizen_core_find("main", &core)`. Your own worker loops are threaded tasks (`use_thread = true`). | starter: `service_app_main` (`src/common/starter.c:302`) plus threaded tasks `"task1"` (`:235`) and `"task_process"` (`src/process_mgr.c:68`) |
| **Library / plugin** loaded into someone else's process | Never create or run a task. `tizen_core_find("main", &core)`, falling back to `tizen_core_find_from_this_thread(&core)` (block above). | isf `tcore_immodule`: `tizen_core_find("main", &core)` (`tcore_imcontext.cpp:997`, `tcore_text_input.cpp:540`) |

- `tizen_core_wl_display_connect` attaches its event source to the core returned by
  `tizen_core_find_from_this_thread()` (header remark, `tizen_core_wl.h` above `:1356`).
  Call it on a thread that has a tizen-core context — the main thread once `"main"` exists,
  or a worker task from inside a callback running on that task (the header suggests an idle
  job). A connect from a thread without one has no core to attach to.
- `tizen_core_channel_make_pair` returns `TIZEN_CORE_ERROR_INVALID_CONTEXT` until
  `tizen_core_init()` has run (`tizen_core_ready()` check, `src/tizen-core/stub_channel.cc:46-47`).
- *Not verified on a device:* whether tcore sources added to a `"main"` core that nobody runs
  get dispatched by an Ecore loop running on the same thread (the tcore side uses the
  default `GMainContext`, see "GLib interop"; whether the Ecore loop iterates that context
  depends on the EFL build). Do not rely on it without testing; report it if your plan
  depends on it.

## Lifecycle / loop API (verified signatures)

```c
void tizen_core_init(void);
void tizen_core_shutdown(void);
bool tizen_core_ready(void);

int  tizen_core_task_create(const char *name, bool use_thread, tizen_core_task_h *task);
int  tizen_core_task_destroy(tizen_core_task_h task);
int  tizen_core_task_run(tizen_core_task_h task);          // blocking loop
int  tizen_core_task_quit(tizen_core_task_h task);
int  tizen_core_task_is_running(tizen_core_task_h task, bool *running);
int  tizen_core_task_get_tizen_core(tizen_core_task_h task, tizen_core_h *core);
int  tizen_core_find(const char *name, tizen_core_h *core);
int  tizen_core_find_from_this_thread(tizen_core_h *core);
```

> The task named **`"main"` must be created with `use_thread = false`** (documented
> constraint). Worker loops use `use_thread = true`; cross-thread messaging uses
> the channel API (`tizen_core_channel_*`).

Behavior notes from the current header:

- **Signals.** tizen-core handles SIGPIPE, SIGALRM, SIGCHLD, SIGUSR1, SIGUSR2,
  SIGHUP, SIGQUIT, SIGINT and SIGTERM. `tizen_core_init()` does **not** change the
  calling thread's signal mask — a caller that blocked these signals must unblock
  them to receive them — and `tizen_core_shutdown()` restores the mask on return.
- **`tizen_core_task_run` on a threaded task** can fail with
  `TIZEN_CORE_ERROR_OUT_OF_MEMORY` or `TIZEN_ERROR_TRY_AGAIN` if the worker cannot be
  started; the task then stays stopped and can be run again or destroyed.

## Init / loop run

```c
// Ecore
ecore_init();
ecore_main_loop_begin();
ecore_shutdown();

// tizen-core
tizen_core_init();
tizen_core_task_h task = NULL;
tizen_core_task_create("main", false, &task);   // main loop must be non-threaded
tizen_core_task_run(task);                        // blocks until task_quit
tizen_core_task_destroy(task);
tizen_core_shutdown();
```

## Idlers

```c
// Ecore
Ecore_Idler *idler = ecore_idler_add(cb, data);   // Eina_Bool cb(void *data)
ecore_idler_del(idler);

// tizen-core
tizen_core_source_h source = NULL;
tizen_core_add_idle_job(core, cb, data, &source); // bool cb(void *user_data)
tizen_core_remove_source(core, source);
```

`ecore_idle_exiter_add` also maps to `tizen_core_add_idle_job`. For
`ecore_idle_enterer_add` (which runs *before* normal idlers), preserve the
ordering with the internal priority adder
`tizen_core_add_idle_job_with_priority(core, TIZEN_CORE_PRIORITY_UI, cb, ud, &source)`
from `<tizen_core_internal.h>` rather than collapsing it to a plain idle job.
Trade-off: `TIZEN_CORE_PRIORITY_UI` is `TIZEN_CORE_PRIORITY_HIGH + 20` (= −80), so it also
runs ahead of DEFAULT-priority timers and fd sources, whereas an Ecore enterer ran only
before idle. EFL's own Ecore-on-tizen-core backend dispatches its idlers at
`TIZEN_CORE_PRIORITY_HIGH_IDLE` instead (`efl/src/lib/ecore/tizen-core/tcore_idler.cc:169`).
Callback: `typedef bool (*tizen_core_task_cb)(void *user_data);` — return `true`
to run again, `false` to auto-remove (see the auto-destroy contract under Timers —
do not `remove_source` after a `false` return).

## Jobs (`ecore_job_add` / `ecore_job_del`)

tizen-core has **no separate one-shot job API** (only `tizen_core_add_idle_job` and,
internally, `tizen_core_add_idle_job_with_priority`). Map an Ecore job to an idle job
whose callback runs the work once and returns `false`:

```c
// Ecore
Ecore_Job *job = ecore_job_add(job_cb, data);   // void job_cb(void *data), runs once
ecore_job_del(job);                             // cancel before it runs

// tizen-core
static bool job_cb(void *user_data) {
  Impl *impl = user_data;
  impl->mJob = NULL;        // tcore destroys the source after this false return
  DoWork(impl);
  return false;             // run once
}
tizen_core_add_idle_job(core, job_cb, impl, &impl->mJob);
// cancel before it runs:
if (impl->mJob) { tizen_core_remove_source(core, impl->mJob); impl->mJob = NULL; }
```

Clear your handle inside the callback; after the `false` return the source is gone,
so a later "cancel" must not call `tizen_core_remove_source` on it (see the
auto-destroy contract under Timers). An idle job runs when the loop is idle, while an
Ecore job ran during event processing; if your code depends on the job running before
other idle work, add it with `tizen_core_add_idle_job_with_priority` (internal header,
see "Priority variants") at a higher priority.

## Timers

```c
// Ecore  (interval is in SECONDS, double)
Ecore_Timer *t = ecore_timer_add(1.5, cb, data);  // Eina_Bool cb(void *data)
ecore_timer_del(t);

// tizen-core  (interval is in MILLISECONDS, unsigned int)
tizen_core_source_h source = NULL;
tizen_core_add_timer(core, 1500, cb, data, &source);  // bool cb(void *user_data)
tizen_core_remove_source(core, source);
```

> **Unit change: seconds (double) -> milliseconds (unsigned int).** Multiply by 1000.

`tizen_core_add_timer(tizen_core_h core, unsigned int interval, tizen_core_task_cb callback, void *user_data, tizen_core_source_h *source);`

### Removing a source

- `tizen_core_remove_source` does not require the loop to be running.
- A callback that is **already running** (e.g. on the loop thread while you remove
  from another thread) may finish after `remove_source` returns, so its user data
  must stay valid until that callback ends — don't free it right after the call.
- Adding the same source to the same core again is a no-op that returns
  `TIZEN_CORE_ERROR_NONE`; adding it to a **different** core returns
  `TIZEN_CORE_ERROR_INVALID_CONTEXT`.

### Auto-destroy contract (READ THIS — common bug)

When a timer/idle callback returns **`false`**, tcore **removes and destroys the
source for you**. Do **not** also call `tizen_core_remove_source` on that handle
afterward — that is a double-remove on a stale handle. The only correct cleanup
after a `false` return is to null your own bookkeeping pointer:

```c
static bool TimerCb(void *data) {
  bool keepRunning = DoWork(data);
  if (!keepRunning) impl->mSource = NULL;   // tcore already destroyed it; just forget it
  return keepRunning;                        // do NOT call remove_source here
}
```

**Restart inside the callback.** tcore destroys only the source that *invoked* the
callback. If the callback (directly, or through a signal/handler it emits) restarted the
timer — `remove_source` on the old handle plus a new `add_timer`, as a `Start()` /
`SetInterval()` usually does — and then returns `false`, the **new** source stays alive
and keeps calling back into an object that believes the timer stopped. Save the invoking
handle on entry and, before returning `false`, remove the replacement:

```c
static bool TimerCb(void *data) {
  Impl *impl = data;                               // impl->core: the tizen_core_h it runs on
  tizen_core_source_h invoking = impl->mSource;   // the source tcore will destroy
  bool keepRunning = EmitTick(impl);               // may call Start()/SetInterval()
  if (!keepRunning) {
    if (impl->mSource != NULL && impl->mSource != invoking)
      tizen_core_remove_source(impl->core, impl->mSource); // the restarted source: not covered by tcore
    impl->mSource = NULL;
  }
  return keepRunning;
}
```

(Real bug: dali-adaptor `0187b67cb` "[TCORE] Fix timer source and window teardown
crashes" — its message: "Fix TimerTcore source leaks when a timer callback restarts the
timer before returning false"; `timer-impl-tcore.cpp` `Tick()`.)

**Manual sources** (`tizen_core_source_create` + `tizen_core_add_source`) differ: when
`dispatch_cb` returns `false`, tcore removes the source from the loop and runs
`finalize_cb`, but the C handle stays allocated
(`tizen-core/src/tizen-core/source.cc:318-322`), so `tizen_core_source_destroy(source)` is
still required (tizen-core-util does this inside its dispatch callback,
`tizen_core_thread_callback.hpp:311-339`).

### Freeze / thaw: use a separate paused flag (do NOT reuse the handle)

There is no native freeze/thaw — emulate it by `remove_source` on pause and
re-`add_timer` on resume. **Track paused state in a dedicated `bool`, not by
nulling the source handle**, or resume can never fire:

```c
// WRONG — Pause() nulls mSource, so Resume()'s `if (mSource)` guard is never true:
void Pause()  { tizen_core_remove_source(core, mSource); mSource = NULL; }
void Resume() { if (mSource) tizen_core_add_timer(core, ms, cb, this, &mSource); } // never runs

// RIGHT — a dedicated mPaused flag drives resume:
void Pause()  { if (mSource && !mPaused) { tizen_core_remove_source(core, mSource); mSource = NULL; mPaused = true; } }
void Resume() { if (mPaused) { tizen_core_add_timer(core, ms, cb, this, &mSource); mPaused = false; } }
```

The sample above restarts with the **full** interval. `ecore_timer_thaw` resumed with the
**remaining** time (`efl/src/lib/ecore/ecore_timer.c:441` stores `pending = at - now` on
freeze, `:501` re-arms with `pending`). To keep that behaviour, record when the timer was
(re)armed, store `remaining = interval − elapsed` on pause, and on resume add a one-shot
timer of `remaining` ms whose callback re-adds the periodic timer and returns `false`
(mind the restart rule above). If the full-interval restart is acceptable, say so in a
`MIGRATION-GAP` comment — it is a behaviour change.

### Priority variants (internal header)

For idle-*enterer* ordering (run before normal idlers) or prioritized timers, the
**internal** header `<tizen_core_internal.h>` adds:
`tizen_core_add_idle_job_with_priority(core, priority, cb, ud, &source)` and
`tizen_core_add_timer_with_priority(core, priority, interval, cb, ud, &source)`,
plus `TIZEN_CORE_PRIORITY_UI` (= `TIZEN_CORE_PRIORITY_HIGH + 20`). Use these for
`ecore_idle_enterer_add` (higher priority than `ecore_idler_add`). Before
concluding "no equivalent," **grep `*_internal.h`, not just the main header** — or
[symbol-index.md](symbol-index.md), which lists both.

The same internal header also has `void *tizen_core_get_glib_context(tizen_core_h core)`
(`tizen_core_internal.h:52`, see "GLib interop") and CPU boosting for a running core:
`int tizen_core_set_cpu_boosting(tizen_core_h core, tizen_core_cpu_boosting_level_e level)`
(`:87`) / `int tizen_core_clear_cpu_boosting(tizen_core_h core)` (`:122`), levels
`TIZEN_CORE_CPU_BOOSTING_LEVEL_NONE`, `TIZEN_CORE_CPU_BOOSTING_LEVEL_STRONG`,
`TIZEN_CORE_CPU_BOOSTING_LEVEL_MEDIUM`, `TIZEN_CORE_CPU_BOOSTING_LEVEL_WEAK` (`:37`). Both
return `TIZEN_CORE_ERROR_INVALID_CONTEXT` if the core is not running.

## fd handlers (the manual-source pattern)

`ecore_main_fd_handler_add` becomes a full source with a poll-fd and the four
phase callbacks.

Poll-event flags (`tizen_core_poll_event_e`, map to `poll.h`):
`TIZEN_CORE_POLL_EVENT_IN`, `TIZEN_CORE_POLL_EVENT_PRI`, `TIZEN_CORE_POLL_EVENT_OUT`,
`TIZEN_CORE_POLL_EVENT_ERR`, `TIZEN_CORE_POLL_EVENT_HUP`, `TIZEN_CORE_POLL_EVENT_NVAL`. So
`ECORE_FD_READ` -> `TIZEN_CORE_POLL_EVENT_IN`, `ECORE_FD_WRITE` -> `TIZEN_CORE_POLL_EVENT_OUT`,
`ECORE_FD_ERROR` -> `TIZEN_CORE_POLL_EVENT_ERR`.

> When checking returned events, treat **`_ERR | _HUP | _NVAL`** as the error/closed
> condition — not just `_ERR`. A hung-up (`_HUP`) or invalid (`_NVAL`) fd that you
> only test against `_ERR` will be missed and can spin the loop.

```c
// Ecore
Ecore_Fd_Handler *h =
    ecore_main_fd_handler_add(fd, ECORE_FD_READ, handler_cb, data, NULL, NULL);
// in cb: ecore_main_fd_handler_active_get(h, ECORE_FD_READ)
ecore_main_fd_handler_del(h);

// tizen-core
tizen_core_poll_fd_h pfd = NULL;
tizen_core_poll_fd_create(&pfd);
tizen_core_poll_fd_set_fd(pfd, fd);
tizen_core_poll_fd_set_events(pfd, TIZEN_CORE_POLL_EVENT_IN);   // uint16_t mask

tizen_core_source_h source = NULL;
tizen_core_source_create(&source);
tizen_core_source_set_prepare_cb(source, prepare_cb, ctx);    // bool(src, int *timeout, ud)
tizen_core_source_set_check_cb(source,   check_cb,   ctx);    // bool(src, ud)
tizen_core_source_set_dispatch_cb(source, dispatch_cb, ctx);  // bool(src, ud)  (mandatory)
tizen_core_source_set_finalize_cb(source, finalize_cb, ctx);  // void(src, ud)
tizen_core_source_add_poll(source, pfd);
tizen_core_add_source(core, source);

// tizen_core_source_add_poll returns TIZEN_CORE_ERROR_INVALID_CONTEXT if that poll fd
// is already registered (or the source is being removed); remove_poll returns it if
// the poll fd is not registered with this source.

// to check readiness inside check/dispatch:
uint16_t revents = 0;
tizen_core_poll_fd_get_returned_events(pfd, &revents);
bool readable = (revents & TIZEN_CORE_POLL_EVENT_IN) != 0;

// teardown
tizen_core_remove_source(core, source);
tizen_core_source_destroy(source);
tizen_core_poll_fd_destroy(pfd);
```

Phase callback contract: `prepare_cb` sets `*timeout` (in milliseconds, the longest
`poll()` may block for this source; set **`-1`** when the source doesn't mind how long
`poll()` blocks — the "wait indefinitely" value) and returns whether the
source is already ready; `check_cb` returns whether there is work; `dispatch_cb`
does the work (and returns `true` to keep the source); `finalize_cb` cleans up.
Optional priority: `tizen_core_source_set_priority(source, TIZEN_CORE_PRIORITY_DEFAULT)`
(`tizen_core_priority_e`: `HIGH=-100, DEFAULT=0, HIGH_IDLE=100, DEFAULT_IDLE=200,
LOW=300`; lower value = higher priority).

## Generic events: `ecore_event_*` -> `tizen_core_event_*`

For app-defined events (not Wayland/IMF events). The base event system carries an
integer `id` + opaque `void *data`; there is **no event-type enum** — a handler receives
every object emitted on that event handle and branches on the id. Per-type routing is
either one `tizen_core_event_h` per type or a branch on the id.

| Ecore | tizen-core |
|---|---|
| `ecore_event_type_new()` | `int tizen_core_event_generate_id(void)` — **internal**, `<tizen_core_event_internal.h>` (`:43`); or app-defined constants |
| `ecore_event_handler_add(type, fn, d)` | `tizen_core_event_add_handler(event, cb, ud, &handler)` |
| `ecore_event_handler_prepend(type, fn, d)` | `int tizen_core_event_prepend_handler(tizen_core_event_h event, tizen_core_event_handler_cb callback, void *user_data, tizen_core_event_handler_h *event_handler)` (`tizen_core_event.h:242`) |
| `ecore_event_handler_del(h)` | `tizen_core_event_remove_handler(event, handler)` |
| `ecore_event_filter_add(...)` (base events) | `int tizen_core_event_add_filter(tizen_core_event_h event, tizen_core_event_filter_cb filter, void *data, tizen_core_event_filter_h *handle)` — **internal** (`tizen_core_event_internal.h:120`); filter cb `typedef bool (*tizen_core_event_filter_cb)(tizen_core_event_object_h obj, void *data)` (`:74`), return `true` to let the object reach the handlers |
| `ecore_event_filter_del(f)` | `int tizen_core_event_remove_filter(tizen_core_event_h event, tizen_core_event_filter_h handler)` — **internal** (`:148`) |

(For Wayland events use the `tizen_core_wl_event_*` listener/filter API in ecore-wl2.md.)

```c
// Ecore
int MY_EVENT = ecore_event_type_new();
Ecore_Event_Handler *h = ecore_event_handler_add(MY_EVENT, handler, data); // Eina_Bool handler(void*, int, void*)
ecore_event_add(MY_EVENT, ev, free_cb, free_data);
ecore_event_handler_del(h);

// tizen-core
#include <tizen_core_event_internal.h>       // only for tizen_core_event_generate_id
int MY_EVENT_ID = tizen_core_event_generate_id();
tizen_core_event_h event = NULL;
tizen_core_event_create(&event);

tizen_core_event_handler_h handler = NULL;
tizen_core_event_add_handler(event, handler_cb, data, &handler);  // bool handler_cb(tizen_core_event_object_h, void*)

// attach the event to the loop ONCE, before any emit — without this the handlers never run
tizen_core_source_h source = NULL;
tizen_core_add_event(core, event, &source);   // the core now owns `event`

// post (asynchronous, like ecore_event_add): the object is queued and the handlers run
// later, from the loop, on the thread that runs `core`
tizen_core_event_object_h obj = NULL;
tizen_core_event_object_create(&obj, MY_EVENT_ID, payload);
tizen_core_event_emit(event, obj);   // obj is auto-destroyed after delivery; do NOT destroy it yourself
// same thing through the core:  tizen_core_emit_event(core, obj);

tizen_core_event_remove_handler(event, handler);
tizen_core_remove_source(core, source);   // attached event: remove its source; do NOT tizen_core_event_destroy it
// tizen_core_event_destroy(event);       // only for an event that was never passed to tizen_core_add_event
```

`tizen_core_event_emit` is **not** a synchronous call: it puts the object on the event's
queue and wakes the loop (`EventBroker::Emit`, `src/tizen-core/event/event_broker.h:142`).
The handlers run when the loop dispatches the source that `tizen_core_add_event` created.
Consequences:

- An event that was never attached with `tizen_core_add_event` delivers nothing: its
  handlers are not called and the emitted objects are not freed.
- Code after the emit must not assume the handlers have already run (same as
  `ecore_event_add`). Use **one** `tizen_core_event_h` for all Ecore event types that must
  keep their posting order relative to each other, and tell them apart by object id;
  separate events are separate queues and are dispatched independently.
- Objects still queued when the loop stops are delivered and freed only if the loop runs
  again. Ecore frees pending events at shutdown; if the payload owns memory or handles,
  drain or free what is pending before quitting and report it.

Handler callback (verified): `typedef bool (*tizen_core_event_handler_cb)(tizen_core_event_object_h object, void *user_data);`
Return `true` to continue the loop iteration, `false` to break. Inside, read the
payload via `tizen_core_event_object_get_id(object, &id)` and
`tizen_core_event_object_get_data(object, &data)`. Set a payload destructor with
`tizen_core_event_object_set_destroy_cb`.

> Ownership footguns: after a **successful** `tizen_core_event_emit`, the object is
> freed for you — do not call `tizen_core_event_object_destroy` (only destroy it if
> emit failed). After a successful `tizen_core_add_event`, the core owns the event
> handle — do not `tizen_core_event_destroy` it.

## Cross-thread: channels

`tizen_core_channel_make_pair(&sender, &receiver)` creates a message pipe;
`tizen_core_channel_sender_clone` for multiple producers; wire the receiver into a
loop with `tizen_core_add_channel(core, receiver, recv_cb, ud, &source)`
(`void recv_cb(tizen_core_channel_object_h, void *ud)`), or poll with
`tizen_core_channel_receiver_receive`. Messages carry int id + `void *data` +
originating task name (`tizen_core_channel_object_get_sender_task_name`). This
replaces ad-hoc `ecore_thread`/pipe patterns for thread->loop messaging.

All in `<tizen_core.h>` / `tizen_core_channel.h` (public):

| Function | Line |
|---|---|
| `int tizen_core_channel_make_pair(tizen_core_channel_sender_h *sender, tizen_core_channel_receiver_h *receiver)` | `:85` |
| `int tizen_core_channel_sender_send(tizen_core_channel_sender_h sender, tizen_core_channel_object_h object)` | `:122` |
| `int tizen_core_channel_sender_destroy(tizen_core_channel_sender_h sender)` | `:154` |
| `int tizen_core_channel_sender_clone(tizen_core_channel_sender_h sender, tizen_core_channel_sender_h *cloned_sender)` | `:187` |
| `int tizen_core_channel_receiver_receive(tizen_core_channel_receiver_h receiver, tizen_core_channel_object_h *object)` | `:238` |
| `int tizen_core_channel_receiver_destroy(tizen_core_channel_receiver_h receiver)` | `:269` |
| `int tizen_core_channel_object_create(tizen_core_channel_object_h *object)` / `int tizen_core_channel_object_destroy(tizen_core_channel_object_h object)` | `:302` / `:330` |
| `int tizen_core_channel_object_set_id(tizen_core_channel_object_h object, int id)` / `int tizen_core_channel_object_get_id(tizen_core_channel_object_h object, int *id)` | `:365` / `:401` |
| `int tizen_core_channel_object_set_data(tizen_core_channel_object_h object, void *data)` / `int tizen_core_channel_object_get_data(tizen_core_channel_object_h object, void **data)` | `:441` / `:481` |
| `int tizen_core_channel_object_get_sender_task_name(tizen_core_channel_object_h object, const char **task_name)` | `:518` |

```c
static void on_message(tizen_core_channel_object_h object, void *user_data) {
  int id = 0; void *data = NULL;
  tizen_core_channel_object_get_id(object, &id);
  tizen_core_channel_object_get_data(object, &data);
  handle(user_data, id, data);   // the data pointer is the sender's: agree who frees it
  // do NOT destroy `object` — the callback typedef says it must not be deallocated
}

// setup, on the main thread (after tizen_core_init):
tizen_core_channel_sender_h sender = NULL;
tizen_core_channel_receiver_h receiver = NULL;
tizen_core_channel_make_pair(&sender, &receiver);
tizen_core_source_h ch_source = NULL;
tizen_core_add_channel(main_core, receiver, on_message, ctx, &ch_source);

// any thread:
tizen_core_channel_object_h msg = NULL;
tizen_core_channel_object_create(&msg);
tizen_core_channel_object_set_id(msg, MSG_DO_WORK);
tizen_core_channel_object_set_data(msg, payload);   // the pointer travels, not a copy of *payload
tizen_core_channel_sender_send(sender, msg);        // id + data pointer are copied into the queue
tizen_core_channel_object_destroy(msg);              // the sender's object is still the caller's

// teardown:
tizen_core_remove_source(main_core, ch_source);
tizen_core_channel_sender_destroy(sender);
tizen_core_channel_receiver_destroy(receiver);
```

Ownership as the header shows it: the receive callback must not deallocate `object`
(`tizen_core.h:109`); the `sender_send` sample destroys its own object after sending
(`tizen_core_channel.h:99-118`), and the `receiver_receive` sample reads the data, `free()`s
it and destroys the object it received (`:203-236`). `sender_send` stages the id and the data
pointer into the queue (`stub_channel.cc:82-87`), so the payload itself is never copied.
For several producers, clone the sender (`tizen_core_channel_sender_clone`).
The header documents no thread-safety guarantee beyond that; channels are the API the
header names for cross-task messages (task-create note above).

## Thread -> main loop calls (`ecore_main_loop_thread_safe_call_async/_sync`)

| Ecore | tizen-core |
|---|---|
| `ecore_main_loop_thread_safe_call_async(cb, data)` | If already on the main thread, call `cb(data)` directly — Ecore does (`efl/src/lib/ecore/ecore.c:612-616`). Otherwise: a channel whose receiver is added to the **main** core (recipe above): the worker sends `{id, data}`, `on_message` runs `cb(data)` on the main thread. Or an `eventfd`/pipe written by the worker and watched by a poll-fd source on the main core (the fd-handler pattern below) — dali-adaptor does this for its cross-thread trigger (`dali/internal/system/common/trigger-event.cpp:56`, shared by both backends). |
| `ecore_main_loop_thread_safe_call_sync(cb, data)` | If already on the main thread, `return cb(data)` directly — Ecore does (`ecore.c:638-641`); never post-and-wait from the main thread, it would wait on itself. Otherwise the same as async, plus a mutex + condition variable (or a second channel back to the worker) that the worker waits on until the main-thread callback has run. |
| `ecore_thread_main_loop_begin()` … `ecore_thread_main_loop_end()` | No equivalent: nothing in tizen-core parks the main loop for a worker. In Ecore the pair makes the main loop wait while the worker runs the bracketed statements (`efl/src/lib/ecore/ecore.c:678`); on the main thread it only counts nesting. Move the bracketed statements into a function and run it on the main thread with the `_sync` row above when the code after `_end()` needs its result or its ordering, otherwise with the `_async` row. Copy what the function needs into its `data`; do not leave it reading the worker's locals after the worker has moved on. Report each converted pair. |

tizen-core runs on GLib (next section): the `"main"` task iterates the default
`GMainContext`, so `g_idle_add(fn, data)` from a worker runs `fn` on the main core. (isf
uses the same call to hop to its main thread, `ism/extras/efl_panel/websocketserver.cpp:407-408`,
though that panel runs its own GLib loop rather than a tizen-core task.) It ties the module
to GLib's default context — prefer the channel unless the module already uses GLib. For C++ there is also the header-only `tizen-core-util` package
(`pkg-config tizen-core-util`, `<tizen_core_thread_callback.hpp>`), which re-dispatches a
callback to the tizen-core thread it was registered on.

Mark the converted site with a `MIGRATION-GAP` comment naming the mechanism you chose.

## GLib interop

tizen-core is a GLib main loop. A task created with `use_thread = false` (the `"main"`
task) uses the process-default `GMainContext`; a threaded task gets its own
(`tizen-core/src/tizen-core/context.cc:27-29`). The internal
`void *tizen_core_get_glib_context(tizen_core_h core)` (`<tizen_core_internal.h>`, `:52`)
returns that `GMainContext *` (cast it). This is what makes GDBus (eldbus-to-gdbus) and
`g_idle_add` / `g_unix_fd_add` callbacks run on the main core.

`ecore_main_loop_iterate()` and nested main loops have no tizen-core API. The GLib route
exists — `g_main_context_iteration((GMainContext *)tizen_core_get_glib_context(core), FALSE)`
for one non-blocking iteration — but re-entering the loop from inside a callback is a
restructuring, not a mapping: keep it in the Step 1 report (stop condition), mark the site
`MIGRATION-GAP`, and do not ship it untested.

**One iteration is not one `ecore_main_loop_iterate()`.** If the program owns its pump
(a game or toolkit loop that called `ecore_main_loop_iterate()` /
`ecore_main_loop_iterate_may_block(0)` once per frame), a single
`g_main_context_iteration(ctx, FALSE)` delivers less than Ecore did. Ecore read the fd
and ran the event handlers in the same call. tizen-core events (`tizen_core_event_emit`,
and every tizen-core-wl listener event, which is emitted that way) are queued by one
source and dispatched by another, and GLib checks all sources before it dispatches any —
so what the Wayland fd source reads in this iteration reaches the listeners in the
**next** one. Iterate until nothing is left, with a bound:

```c
for (int i = 0; i < 64; i++)
    if (!g_main_context_iteration(ctx, FALSE) && !g_main_context_pending(ctx))
        break;
```

A single iteration still works, but every input, focus and visibility event arrives one
pump late.

## Not 1:1 / watch out

- **Timer unit is ms**, not seconds.
- No native freeze/thaw (emulate it, see "Freeze / thaw"); enterer vs. idler ordering
  exists only as a priority (`tizen_core_add_idle_job_with_priority`), exiters are plain
  idle jobs.
- An fd handler is a manual source: only `dispatch_cb` is mandatory; prepare, check and
  finalize are optional (`tizen_core_source_set_dispatch_cb` / `_set_prepare_cb` /
  `_set_check_cb` / `_set_finalize_cb` docs, `tizen_core.h:1081`, `:947`, `:1015`,
  `:1148`). There is no one-shot `_add` convenience for arbitrary fds.
- Base events have no type-enum — model "type" as the int id
  (`tizen_core_event_generate_id`, internal). Filters exist only in the internal header
  (`tizen_core_event_add_filter`).
- `ecore_main_fd_handler_fd_get(h)` -> keep the `tizen_core_poll_fd_h` and read
  it back with `tizen_core_poll_fd_get_fd(pfd, &fd)`.
- `ecore_main_loop_thread_safe_call_async/_sync` -> channel or eventfd source, see
  "Thread -> main loop calls".
- `ecore_thread_main_loop_begin/_end` -> run the bracketed code on the main thread,
  same section.
- `ecore_event_message_*` and `ecore_main_loop_iterate` / nested loops have no direct
  base equivalent — restructure around tasks/channels/sources and report it (Step 1);
  the GLib-context route for `iterate` is in "GLib interop".
