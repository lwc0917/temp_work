# Pitfalls: where Eldbus -> GDBus is not a rename

> Verified against efl 1.25.1 (`src/lib/eldbus`, Tizen fork) and GIO 2.80.5 headers (Tizen build sysroot); the run-time behaviors below were reproduced on GIO 2.80 against a private session bus — provenance, not a version you must match.

Almost everything here compiles cleanly when done wrong.

## 1. A cancelled call still calls back — later

`eldbus_pending_cancel` (and releasing the proxy/object/connection) runs the reply
callback **synchronously** with a "Canceled" error and never again.
`g_cancellable_cancel` only requests cancellation: the `GAsyncReadyCallback` is
invoked **afterwards from the main loop** with `G_IO_ERROR_CANCELLED`.

```c
/* use-after-free: the callback is still queued with data == obj */
g_cancellable_cancel(obj->cancellable);
free(obj);
```

In every async callback, test for `G_IO_ERROR_CANCELLED` **before** touching the
user data and return immediately, or make the call hold a reference on its owner.
Patterns: [method-calls.md](method-calls.md#cancellation-and-object-lifetime).

## 2. Nothing is torn down for you

Releasing an `Eldbus_Proxy` / `Eldbus_Object` / `Eldbus_Connection` deleted its
signal handlers and cancelled its pending calls. Dropping your `GDBusConnection`
reference does neither: subscriptions keep firing and calls keep completing,
with user data that may be gone.

For each owner, on teardown: `g_dbus_connection_signal_unsubscribe` every id,
`g_dbus_connection_unregister_object` every registration, `g_bus_unwatch_name` /
`g_bus_unown_name` every watch, `g_cancellable_cancel` its cancellable — **then**
free the owner (subject to pitfall 1).

## 3. `"b"` writes four bytes

`eldbus_message_arguments_get(msg, "b", &flag)` writes an `Eina_Bool` (1 byte).
`g_variant_get(v, "(b)", &flag)` writes a `gboolean` (4 bytes). With `flag`
declared `bool` or `Eina_Bool`, the neighbouring stack or struct bytes are
overwritten.

```c
gboolean tmp;
g_variant_get(v, "(b)", &tmp);
obj->enabled = tmp;
```

## 4. `"s"` allocates; `"&s"` borrows

`eldbus_message_arguments_get(msg, "s", &str)` yields a pointer into the message.
`g_variant_get(v, "(s)", &str)` yields a **copy you must `g_free`**; a mechanical
translation leaks on every call. Use `"(&s)"` for the Eldbus behavior. The same
holds for `o` and `g`, and inside loops (`"{&sv}"`, `"(&si)"`).

The borrowed pointer dies with the `GVariant`: copy it before `g_variant_unref` if
it is stored.

## 5. `g_variant_get` does not report a type mismatch

Eldbus returns `EINA_FALSE`. `g_variant_get` returns nothing; on a mismatch it logs
a critical and leaves the outputs uninitialized. Give `g_dbus_connection_call` a
`reply_type`, or test with `g_variant_is_of_type` first. **Signal parameters are
never validated by GDBus** — always check them.

The varargs of `g_variant_new`, `g_variant_get` and `g_variant_builder_add` are not
type-checked by the compiler either. One argument too many or too few for a wide
record shifts every later slot (a real case: 30 arguments for a 29-field format,
then a crash in `g_utf8_validate`). Count the format against the arguments, and
for wide records generate both from one place.

## 6. Signal subscription argument order

```c
eldbus_signal_handler_add        (conn, sender, path,      interface, member, cb, data);
g_dbus_connection_signal_subscribe(conn, sender, interface, member,    path,   arg0, flags, cb, data, free_func);
```

All strings, so a swapped `path`/`interface` compiles. At run time GLib logs
`GLib-GIO-CRITICAL … g_dbus_connection_signal_subscribe: assertion
'interface_name == NULL || g_dbus_is_interface_name (interface_name)' failed`
(an object path is never a valid interface name), returns id **0**, and the
handler never fires. A later `g_dbus_connection_signal_unsubscribe(conn, 0)` is
silently a no-op. Treat a 0 id as a bug.

## 7. User data moves from first to last

| Callback | Eldbus | GDBus |
|---|---|---|
| reply | `(void *data, const Eldbus_Message *msg, Eldbus_Pending *pending)` | `(GObject *source, GAsyncResult *res, gpointer user_data)` |
| signal | `(void *data, const Eldbus_Message *msg)` | `(GDBusConnection *, const gchar *sender, const gchar *path, const gchar *iface, const gchar *signal, GVariant *params, gpointer user_data)` |
| free notification | `(void *data, const void *deadptr)` | `GWeakNotify`: `(gpointer data, GObject *where_the_object_was)` |

Rewrite the function signature. Casting an old callback to the new pointer type
compiles and reads garbage.

## 8. The reply must be finished and released

Every `GAsyncReadyCallback` must call the matching `*_finish`, then
`g_variant_unref` the result or `g_error_free` the error. There was nothing to
release in an Eldbus reply callback, so these are easy to forget. Likewise the
result of `g_dbus_connection_call_sync` is owned by the caller.

## 9. Floating parameters are consumed

The `GVariant` passed as `parameters` to a call, `g_dbus_connection_emit_signal`
or `g_dbus_method_invocation_return_value` is consumed. Do not `g_variant_unref`
it afterwards, and do not reuse it for a second call — build it again, or hold it
with `g_variant_ref_sink` and pass it each time.

## 10. A method invocation must be completed exactly once — with the declared type

Eldbus let a handler return `NULL` ("no reply"). In GDBus a handler that returns
without calling a `g_dbus_method_invocation_return_*` function leaks the
invocation and leaves the caller blocked until its timeout. Completing it twice,
or using it after completing it, is a use-after-free. Check every `return` in
`method_call`, including early error exits.

Completing it is not enough: **the value must have exactly the XML's out
signature.** GDBus checks it and, on a mismatch, logs `Type of return value is
incorrect: expected '(b)', got '()'` and sends **no reply** — the caller hangs
until its timeout, as if the invocation had been dropped. Eldbus never checked.
The common trap is an early-error path that did
`return eldbus_message_method_return_new(msg);` with nothing appended, translated
to `return_value(invocation, NULL)` on a method that declares out arguments.
`return_value(invocation, NULL)` is right only for methods with **no** out
arguments. For the others, return a correctly typed value or an error reply, and
report which you chose. A caller that set NO_REPLY_EXPECTED still needs the
invocation completed once. Details:
[service.md](service.md#the-reply-must-match-the-xml).

## 11. Timeout shows up as a local error, not as `NoReply`

Code that compared the error name with `ELDBUS_ERROR_PENDING_TIMEOUT`
(`org.freedesktop.DBus.Error.NoReply`) must now test
`g_error_matches(error, G_IO_ERROR, G_IO_ERROR_TIMED_OUT)` (the client's own
timeout) **and** `g_error_matches(error, G_DBUS_ERROR, G_DBUS_ERROR_NO_REPLY)`
(a remote `NoReply` sent by the bus daemon when its `reply_timeout` expires
before the client's, e.g. with `G_MAXINT`), as in
[method-calls.md](method-calls.md#errors). A cancelled call is
`G_IO_ERROR_CANCELLED`, not `ELDBUS_ERROR_PENDING_CANCELED`. Remote error names are
read with `g_dbus_error_get_remote_error`, and `error->message` carries a
`GDBus.Error:<name>: ` prefix until `g_dbus_error_strip_remote_error`.

## 12. Losing the bus kills the process

Connections from `g_bus_get` / `g_bus_get_sync` have exit-on-close enabled: when
the bus connection closes, the process gets `SIGTERM`. Eldbus only posted an Ecore
exit event for session-bus connections (shared or private) and did nothing for the
system bus or address connections. A long-running
daemon needs `g_dbus_connection_set_exit_on_close(conn, FALSE)` to keep its old
behavior. See
[connection-and-mainloop.md](connection-and-mainloop.md#process-exit-when-the-bus-goes-away).

## 13. Callbacks need a running main context

GDBus delivers on the `GMainContext` that was thread-default when the operation
started. tizen-core tasks run one. The Ecore main loop runs the default context
only when EFL is built with GLib integration and it is active (see
[connection-and-mainloop.md](connection-and-mainloop.md#main-loop-who-delivers-the-callbacks));
an Ecore without it never delivers GDBus callbacks. It does **not** work in a thread with a hand-written
loop, in a unit test with no loop, or during a blocking wait. A callback that
"never fires" is almost always this.

## 14. Subtrees are one level deep; Eldbus fallbacks are not

`eldbus_service_interface_fallback_register` serves the path and everything below
it. `g_dbus_connection_register_subtree` serves the path and its **direct
children** only. See [service.md](service.md#fallback-subtree-registration).

## 15. The name watcher always reports the initial state

`g_bus_watch_name_on_connection` calls "appeared" or "vanished" once right after
registration (asynchronously), and reports a direct owner change as "vanished" +
"appeared". That matches Eldbus with `allow_initial_call = EINA_TRUE`, which also
reported the initial state, including "no owner" (`new_id` = `""`). Only for
`EINA_FALSE` must the first GDBus callback be ignored explicitly. See
[signals-and-names.md](signals-and-names.md#watching-a-names-owner).

## 16. `GDBusProxy` is not `Eldbus_Proxy`

`eldbus_proxy_get` does no I/O. Constructing a `GDBusProxy` contacts the bus, loads
all properties, subscribes to signals and can auto-start the service;
`g_dbus_proxy_new_sync` blocks while doing so. Map `Eldbus_Proxy` to stored names
plus `g_dbus_connection_call`; reserve `GDBusProxy` for code that used the Eldbus
property cache.

## 17. Signals are identified by name, not by table index

`eldbus_service_signal_emit(iface, SIGNAL_CHANGED, ...)` used an index into the
`Eldbus_Signal` table. Reordering does not matter any more, but every emit site
needs the **name string**, and the parameters are not checked against the XML.

## 18. Scope creep

Field experience from doing this migration: the changes that caused review
rejections were not D-Bus changes. Hold these lines.

- **Touch Eldbus symbols only.** Other EFL code in the same file — Ecore events
  and timers, Eina lists and logging, Evas, Enlightenment (`e_*` / `E_*`) helpers,
  callback-return macros — stays exactly as it is, even if you suspect it "will not
  work" in the target environment. Suspicion is not evidence: check that the
  symbol exists in the build sysroot, or build with the original code. If the
  original builds, the change was unnecessary.
- **Do not alter non-Eldbus types to make your own change compile.** If changing
  an unrelated type (an `Eina_Bool` field, an Ecore callback, a struct member) is
  what makes the build pass, the edit is wrong; revert it rather than cascading
  casts through the file.
- **But a function whose own prototype carries an Eldbus type must change.**
  `Eldbus_Message *`, `Eldbus_Message_Iter *`, `Eldbus_Connection *`,
  `Eldbus_Proxy *` … in a parameter or return type are part of the migration:
  change the prototype, its declaration in the project header and every caller,
  also in other files and directories, and list each one in the report. Mapping:
  [service.md](service.md#eldbus-types-in-your-own-apis). The same holds for a
  project wrapper around the connection (see
  [connection-and-mainloop.md](connection-and-mainloop.md#project-wrappers-around-the-connection)).
- **Leave build flags alone** beyond swapping the dependency. No moving libraries
  between link variables, no reordering.
- **No new state "for later".** Do not add fields, handles or ids that nothing
  reads. (An id that the teardown path really uses to unsubscribe is not dead.)
- **Bug fixes go in a separate commit.** The conversion will surface real bugs
  (pitfalls 1, 2, 5). Report each one. Fix inside the migration only what the
  conversion needs to be correct; propose the rest separately.
- **When unsure whether a change is needed, do not guess** — revert it and let the
  build decide.

## 19. Symbols that do not exist

Plausible names that are **not** in GLib/GIO — do not write them. (Real but
not upstream: Tizen's GLib adds `g_dbus_request_name` and a few other helpers,
and a project may define its own `g_dbus_*`-style wrappers; see SKILL.md
"Requirements" and
[connection-and-mainloop.md](connection-and-mainloop.md#project-wrappers-around-the-connection).
They are not on this list and not invented, but they are not GIO either.)

| Tempting name | Reality |
|---|---|
| `g_dbus_init`, `g_dbus_shutdown` | none needed |
| `g_dbus_connection_get`, `g_dbus_connection_get_sync`, `g_bus_connection_get` | `g_bus_get` / `g_bus_get_sync` |
| `g_dbus_connection_unref`, `g_dbus_connection_ref` | `g_object_unref` / `g_object_ref` |
| `g_dbus_connection_send`, `g_dbus_connection_send_and_block` | `g_dbus_connection_call` / `g_dbus_connection_call_sync` (or `g_dbus_connection_send_message*`) |
| `g_dbus_connection_call_cancel`, `g_dbus_pending_cancel` | `g_cancellable_cancel` on the `GCancellable` passed to the call |
| `g_dbus_connection_signal_handler_add`, `g_dbus_connection_signal_connect`, `g_dbus_signal_subscribe` | `g_dbus_connection_signal_subscribe` |
| `g_dbus_connection_signal_handler_del`, `g_dbus_connection_signal_disconnect` | `g_dbus_connection_signal_unsubscribe` |
| `g_dbus_connection_register_interface`, `g_dbus_service_register` | `g_dbus_connection_register_object` |
| `g_dbus_connection_register_fallback` | `g_dbus_connection_register_subtree` |
| `g_dbus_connection_request_name`, `g_dbus_name_request` | a call to `RequestName`, or `g_bus_own_name_on_connection` |
| `g_dbus_connection_watch_name`, `g_dbus_name_owner_changed_add` | `g_bus_watch_name_on_connection` |
| `g_dbus_connection_property_get`, `g_dbus_connection_get_property` | a call to `org.freedesktop.DBus.Properties` `Get` |
| `g_dbus_proxy_property_get`, `g_dbus_proxy_get_property` | `g_dbus_proxy_get_cached_property` |
| `g_dbus_message_arguments_get`, `g_dbus_message_get_arguments`, `g_dbus_message_iter_*` | `g_dbus_message_get_body` + `g_variant_get` / `GVariantIter` |
| `g_dbus_message_error_get` | `g_dbus_message_to_gerror` / `g_dbus_message_get_error_name` |
| `g_dbus_method_invocation_return`, `g_dbus_method_invocation_reply` | `g_dbus_method_invocation_return_value` |
| `g_dbus_method_invocation_return_error_name` | `g_dbus_method_invocation_return_dbus_error` |
| `g_dbus_connection_emit_property_changed`, `g_dbus_connection_property_changed` | emit `PropertiesChanged` with `g_dbus_connection_emit_signal` |
| `g_variant_get_bool`, `g_variant_get_int`, `g_variant_get_str` | `g_variant_get_boolean`, `g_variant_get_int32`, `g_variant_get_string` |
| `g_variant_iter_get_and_next`, `g_variant_iter_get` | `g_variant_iter_loop` / `g_variant_iter_next` |
| `g_variant_builder_append`, `g_variant_builder_push` | `g_variant_builder_add` |
