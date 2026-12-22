# Connections, lifetime and the main loop: Eldbus -> GDBus

> Verified against efl 1.25.1 (`src/lib/eldbus`, Tizen fork), GIO 2.80.5 headers (Tizen build sysroot) and tizen-core 0.4.9 sources; run-time behavior confirmed on GIO 2.80 against a private session bus — provenance, not a version you must match.

## What changes underneath

| | Eldbus | GDBus |
|---|---|---|
| Transport | wraps **libdbus-1** | own implementation inside `libgio-2.0` (does not use libdbus) |
| I/O | on the Ecore main loop (fd handlers, timers, idle enterer) | on a private worker thread owned by GIO |
| Where your callbacks run | Ecore main loop thread | the **thread-default `GMainContext`** of the thread that made the call / subscription / registration |
| Thread safety | none — main loop thread only | connection is thread-safe |
| Library init | `eldbus_init()` (also inits Eina and Ecore) | none |
| Value model | `Eldbus_Message` + `Eldbus_Message_Iter` | `GVariant` |

## Init / shutdown

| Eldbus | GDBus |
|---|---|
| `eldbus_init()` / `eldbus_shutdown()` | delete |

`eldbus_init()` also calls `eina_init()` and `ecore_init()`. If the file still
uses Eina or Ecore after the migration and relied on that, add the explicit init
it was getting for free. Do not add one "just in case".

## Getting a connection

| Eldbus | GDBus | Notes |
|---|---|---|
| `eldbus_connection_get(ELDBUS_CONNECTION_TYPE_SESSION)` | `g_bus_get_sync(G_BUS_TYPE_SESSION, NULL, &error)` | process-wide shared connection in both |
| `eldbus_connection_get(ELDBUS_CONNECTION_TYPE_SYSTEM)` | `g_bus_get_sync(G_BUS_TYPE_SYSTEM, NULL, &error)` | |
| `eldbus_connection_get(ELDBUS_CONNECTION_TYPE_STARTER)` | `g_bus_get_sync(G_BUS_TYPE_STARTER, NULL, &error)` | |
| `eldbus_private_connection_get(type)` | `g_dbus_address_get_for_bus_sync(bus_type, NULL, &error)` + `g_dbus_connection_new_for_address_sync(...)` (below) | a second, unshared connection with its own unique name |
| `eldbus_address_connection_get(address)` / `eldbus_private_address_connection_get(address)` | `g_dbus_connection_new_for_address_sync(address, flags, NULL, NULL, &error)` | Eldbus caches the non-private one per address; GDBus never caches — keep the pointer yourself |
| `eldbus_connection_ref(conn)` / `eldbus_connection_unref(conn)` | `g_object_ref(conn)` / `g_object_unref(conn)` | |
| `eldbus_connection_unique_name_get(conn)` | `g_dbus_connection_get_unique_name(conn)` | |

```c
/* private / address connection to a message bus */
GError *error = NULL;
GDBusConnection *conn = g_dbus_connection_new_for_address_sync(
    address,
    G_DBUS_CONNECTION_FLAGS_AUTHENTICATION_CLIENT |
    G_DBUS_CONNECTION_FLAGS_MESSAGE_BUS_CONNECTION,   /* sends Hello, gets a unique name */
    NULL, NULL, &error);
if (conn == NULL) { /* log error->message */ g_clear_error(&error); }
...
g_dbus_connection_close_sync(conn, NULL, NULL);       /* private connections: close before the last unref */
g_object_unref(conn);
```

Connection failure: Eldbus returns `NULL` and logs. GDBus returns `NULL` **and**
fills `error` — check and free it (`g_clear_error`).

`g_bus_get_sync` blocks while connecting; Eldbus's getter blocks the same way, so
this is not a behavior change. An async `g_bus_get` / `g_bus_get_finish` pair
exists if the call site must not block.

## Project wrappers around the connection

A project may hide the bus connection behind its own helper that returns Eldbus
types, and may already ship a GDBus counterpart. Enlightenment is the example:

| Eldbus-era helper (`e_dbus_conn.h`, removed from enlightenment) | GDBus counterpart in enlightenment HEAD (`src/include/g_dbus_conn.h`, installed with the enlightenment headers) |
|---|---|
| `Eldbus_Connection *e_dbus_conn_connection_ref(Eldbus_Connection_Type)` / `e_dbus_conn_connection_unref` | `GDBusConnection *g_dbus_conn_connection_ref(G_DBus_Connection_Type type)` / `void g_dbus_conn_connection_unref(GDBusConnection *conn)` |
| `e_dbus_conn_dbus_init(Eldbus_Connection_Type)` | `bool g_dbus_conn_dbus_init(G_DBus_Connection_Type type)` — `G_DBUS_CONNECTION_TYPE_SESSION` / `_SYSTEM` are enlightenment's enum, not GIO's |
| `e_dbus_conn_init()` / `e_dbus_conn_shutdown()` | `int g_dbus_conn_init(void)` / `int g_dbus_conn_shutdown(void)` |
| `E_EVENT_DBUS_CONN_INIT_DONE` + `E_DBus_Conn_Init_Done_Event` getters | `E_EVENT_DBUS_CONN_INIT_DONE` + `g_dbus_conn_init_done_event_status_get` / `g_dbus_conn_init_done_event_conn_type_get` on a `G_DBus_Conn_Init_Done_Event` |
| (none) | `guint g_dbus_conn_register_object(conn, object_path, interface_name, introspection_xml, vtable, user_data, error)`, `g_dbus_conn_unregister_object(conn, id)`, `gboolean g_dbus_conn_emit_signal(conn, object_path, interface_name, signal_name, parameters)` |

The names changed between enlightenment versions (the init-done event was
`E_EVENT_G_DBUS_CONN_INIT_DONE` when the wrapper was added;
`register_object` / `emit_signal` came later). Read the header in the build
sysroot, not this table, for the exact names. Other `g_dbus_conn_*` functions in
`src/bin/core/g_dbus_conn_intern.h` are `EINTERN`: usable inside enlightenment
only, not from a module.

Rules:

- Look for a GDBus counterpart **in the project** (or the platform component that
  owns the wrapper) first, and use it: it keeps the wrapper's behavior, e.g. the
  non-blocking start-up `e_dbus_conn` existed for. Replacing an async init with
  a blocking `g_bus_get_sync` (for example in a compositor module's init) is a
  behavior change: do not make it silently.
- If none exists, convert the call sites to plain GDBus (`g_bus_get_sync` or
  `g_bus_get`) and report that the wrapper still exposes Eldbus. If the wrapper
  belongs to the project being migrated, its prototypes fall under golden rule 3
  instead; if it belongs to another component you only consume, do not edit it
  there.
- Names from such a wrapper are known symbols for the verification checklist even
  though they look like GIO. They exist only for code that builds against the
  project that defines them (for `E_API` names: enlightenment and its modules,
  through the installed header); never use them anywhere else, and never infer a
  GIO name from them.

## Process exit when the bus goes away

This differs and is easy to miss.

| Situation | Eldbus | GDBus |
|---|---|---|
| shared **session** bus connection closes | posts an Ecore "signal exit" event (the Ecore loop quits) | `exit-on-close` is `TRUE`: the process is terminated with `SIGTERM` |
| shared **system** bus connection closes | nothing | `exit-on-close` is `TRUE`: `SIGTERM` |
| private **session** connection (`eldbus_private_connection_get(ELDBUS_CONNECTION_TYPE_SESSION)`) closes | posts the Ecore exit event, same as shared (`eldbus_core.c`, `_disconnected` tests only the connection type) | `exit-on-close` is `FALSE`: nothing |
| private system connection, or address connection, closes | nothing | `exit-on-close` is `FALSE`: nothing |

A daemon that survived a system-bus restart with Eldbus will be killed with GDBus
unless you opt out:

```c
g_dbus_connection_set_exit_on_close(conn, FALSE);
```

The shared connection is a per-process singleton, so this setting is seen by every
other user of `g_bus_get*` in the process. Decide deliberately; say what you chose
in the final report.

## Connection events, free callbacks, attached data

| Eldbus | GDBus | Notes |
|---|---|---|
| `eldbus_connection_event_callback_add(conn, ELDBUS_CONNECTION_EVENT_DISCONNECTED, cb, data)` | `g_signal_connect(conn, "closed", G_CALLBACK(on_closed), data)` | handler: `void on_closed(GDBusConnection *connection, gboolean remote_peer_vanished, GError *error, gpointer user_data)` |
| `eldbus_connection_event_callback_del(...)` | `g_signal_handlers_disconnect_by_func(conn, on_closed, data)` | |
| `eldbus_connection_event_callback_add(conn, ELDBUS_CONNECTION_EVENT_DEL, cb, data)` / `eldbus_connection_free_cb_add(conn, cb, data)` | `g_object_weak_ref(G_OBJECT(conn), notify, data)` | notify: `void (*)(gpointer data, GObject *where_the_object_was)` — arguments in the same order as `Eldbus_Free_Cb` |
| `eldbus_connection_free_cb_del(conn, cb, data)` | `g_object_weak_unref(G_OBJECT(conn), notify, data)` | |
| `eldbus_connection_data_set(conn, key, data)` | `g_object_set_data(G_OBJECT(conn), key, data)` | `g_object_set_data_full` to attach a destroy function |
| `eldbus_connection_data_get(conn, key)` | `g_object_get_data(G_OBJECT(conn), key)` | |
| `eldbus_connection_data_del(conn, key)` | `g_object_steal_data(G_OBJECT(conn), key)` | both return the removed pointer |

The same three rows (`*_free_cb_add`, `*_data_set/get/del`) exist on
`Eldbus_Object`, `Eldbus_Proxy`, `Eldbus_Pending` and `Eldbus_Service_Interface`.
Those objects have no GDBus counterpart to hang data on (see
[method-calls.md](method-calls.md)); move the data into the struct that now holds
the connection and names.

## Lifetime: what Eldbus tore down for you

`Eldbus_Connection`, `Eldbus_Object` and `Eldbus_Proxy` form an ownership chain.
When the **last** reference to one is released, Eldbus **synchronously**:

- deletes every signal handler created through it;
- cancels every pending call made through it — invoking the reply callback right
  there with the error `org.enlightenment.DBus.Canceled`;
- runs the registered free callbacks.

`eldbus_object_get` and `eldbus_proxy_get` return a **shared, cached** handle
(per connection + bus name + path, and per interface) with an extra reference,
so an `unref` at one site may have torn nothing down because another user still
held it. Check before adding a cancel the old code never effectively performed.

GDBus has no such chain. After the migration:

- a signal subscription lives until `g_dbus_connection_signal_unsubscribe`;
- an object registration lives until `g_dbus_connection_unregister_object`;
- an in-flight call holds its own reference to the connection and **will still
  invoke its callback later**, even after you drop your connection reference or
  cancel it.

So every place that used to end with `eldbus_proxy_unref()` /
`eldbus_object_unref()` / `eldbus_connection_unref()` must now explicitly
unsubscribe, unregister and cancel what that handle owned. The safe pattern for
calls is in [method-calls.md](method-calls.md#cancellation-and-object-lifetime).

## Main loop: who delivers the callbacks

GDBus queues each callback on the thread-default `GMainContext` that was current
when the operation was started (the global default context if the thread has
none). The callback runs only when something iterates that context.

| Loop running on the thread | Are GDBus callbacks delivered? |
|---|---|
| tizen-core **main** task | yes — it runs the GLib default main context |
| tizen-core task created with its own thread | yes, for operations started on that thread — the task pushes its own context as thread-default |
| Ecore main loop, EFL built with GLib integration | yes on the main thread — `ecore_init()` calls `ecore_main_loop_glib_integrate()`, which runs the GLib default context, unless the application called `ecore_main_loop_glib_always_integrate_disable()` before `ecore_init()` |
| Ecore main loop, EFL built **without** GLib integration | **no** — the callbacks never run |
| plain `GMainLoop` on the default context | yes |
| a thread with no loop and no thread-default context | the callback is delivered on the **default** context, i.e. on the main-loop thread, not on the calling thread |

How Tizen's EFL is built (from the EFL source, Tizen fork): `packaging/efl.spec`
configures with `-Dglib=true` (and `-Dtizen-core=false`);
`src/lib/ecore/meson.build` turns that into `HAVE_GLIB` and
`GLIB_INTEGRATION_ALWAYS`; `src/lib/ecore/ecore.c` then integrates in
`ecore_init()` unless disabled (`ecore_glib.c`). This was read from the source,
not run on a device. A desktop EFL is often built without it (the default of the
`glib` meson option is `false`): a test there shows no GDBus callback under
`ecore_main_loop_begin()`, which says nothing about Tizen. Check
`ldd libecore.so.1 | grep glib` on the target if in doubt.

Consequences:

- A staged migration works where the row above says "yes": GDBus callbacks are
  dispatched under tizen-core, and under Ecore with GLib integration, so D-Bus
  code can move before the main loop does.
- Callbacks may now run on a different thread than the one that issued the call
  when the caller was a worker thread. With Eldbus that code path could not exist
  (Eldbus is main-thread only), so this only matters for newly written code.
- Nothing is delivered while the loop is blocked. `g_dbus_connection_call_sync`
  does not iterate the context while it waits.

## Blocking calls and self-deadlock

`eldbus_proxy_send_and_block` and `g_dbus_connection_call_sync` both block the
calling thread. Method handlers and signal callbacks of the same process are
dispatched on the main context, so a blocking call from the main thread to a
service implemented **in the same process** cannot be served: it waits for the
full timeout and fails. This was true with Eldbus as well; keep such calls
asynchronous.

## fork()

Eldbus registers an Ecore fork-reset hook that drops its shared connections in the
child. GDBus has no fork support: its worker thread does not exist in the child
and the inherited connection object is unusable. Create GDBus connections **after**
any `fork()` (for example in the application's create/init callback, not in code
that runs in a pre-fork loader or zygote).
