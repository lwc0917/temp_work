# Client side: Eldbus_Object / Eldbus_Proxy / Eldbus_Pending -> GDBus calls

> Verified against efl 1.25.1 (`src/lib/eldbus`, Tizen fork) and GIO 2.80.5 headers (Tizen build sysroot); run-time behavior confirmed on GIO 2.80 against a private session bus — provenance, not a version you must match.

## Eldbus_Object and Eldbus_Proxy have no required counterpart

In Eldbus you must build `connection -> object(bus, path) -> proxy(interface)`
before calling anything. Those handles are **local bookkeeping only** — creating
them does no bus I/O. GDBus can call a method with just the connection and four
strings, so the direct translation is:

| Eldbus | GDBus |
|---|---|
| `Eldbus_Object *obj = eldbus_object_get(conn, BUS, PATH);` | keep `BUS` and `PATH` |
| `Eldbus_Proxy *proxy = eldbus_proxy_get(obj, IFACE);` | keep `IFACE` |
| `eldbus_proxy_call(proxy, "Method", ...)` | `g_dbus_connection_call(conn, BUS, PATH, IFACE, "Method", ...)` |
| `eldbus_proxy_unref(proxy)` / `eldbus_object_unref(obj)` | nothing to release — but cancel and unsubscribe what was made through it (see "Cancellation and object lifetime") |
| `eldbus_object_bus_name_get(obj)` / `eldbus_object_path_get(obj)` / `eldbus_proxy_interface_get(proxy)` / `eldbus_object_connection_get(obj)` / `eldbus_proxy_object_get(proxy)` | the stored strings / connection |

Where the old code stored an `Eldbus_Proxy *` in a struct, store what it stood
for: the `GDBusConnection *` and the three names (as string constants when they
are fixed, which is the common case). Do **not** introduce a `GDBusProxy` just to
have "a proxy": it is a different, heavier object (see "When to use GDBusProxy").

## Asynchronous call

```c
/* Eldbus */
static void
_on_reply(void *data, const Eldbus_Message *msg, Eldbus_Pending *pending)
{
   const char *errname, *errmsg;
   int value;
   if (eldbus_message_error_get(msg, &errname, &errmsg)) { ERR("%s: %s", errname, errmsg); return; }
   if (!eldbus_message_arguments_get(msg, "i", &value)) { ERR("bad reply"); return; }
   use(data, value);
}
...
eldbus_proxy_call(proxy, "GetValue", _on_reply, data, -1, "s", key);
```

```c
/* GDBus */
static void
_on_reply(GObject *source, GAsyncResult *res, gpointer data)
{
   GError *error = NULL;
   GVariant *ret = g_dbus_connection_call_finish(G_DBUS_CONNECTION(source), res, &error);
   if (ret == NULL)
     {
        if (!g_error_matches(error, G_IO_ERROR, G_IO_ERROR_CANCELLED))   /* see below */
          LOGE("%s", error->message);
        g_error_free(error);
        return;
     }
   gint32 value;
   g_variant_get(ret, "(i)", &value);
   g_variant_unref(ret);
   use(data, value);
}
...
g_dbus_connection_call(conn, BUS, PATH, IFACE, "GetValue",
                       g_variant_new("(s)", key),      /* consumed */
                       G_VARIANT_TYPE("(i)"),          /* reply type GDBus should enforce */
                       G_DBUS_CALL_FLAGS_NONE,
                       -1,                             /* default timeout */
                       cancellable,                    /* or NULL */
                       _on_reply, data);
```

| Eldbus | GDBus | Notes |
|---|---|---|
| `eldbus_proxy_call(proxy, member, cb, data, timeout, sig, ...)` | `g_dbus_connection_call(conn, bus, path, iface, member, g_variant_new("(" sig ")", ...), reply_type, G_DBUS_CALL_FLAGS_NONE, timeout, cancellable, cb, data)` | |
| `eldbus_proxy_method_call_new(proxy, member)` + `eldbus_message_arguments_append` / iterators + `eldbus_proxy_send(proxy, msg, cb, data, timeout)` | build the `GVariant` (see [messages-and-variants.md](messages-and-variants.md)), then the same `g_dbus_connection_call` | |
| `eldbus_object_method_call_new(obj, iface, member)` + `eldbus_object_send(...)` | same | |
| `eldbus_message_method_call_new(dest, path, iface, member)` + `eldbus_connection_send(...)` | same | |
| callback `void (*)(void *data, const Eldbus_Message *msg, Eldbus_Pending *pending)` | `GAsyncReadyCallback`: `void (*)(GObject *source, GAsyncResult *res, gpointer user_data)` | user data moves from **first** to **last** |
| `cb == NULL` (fire and forget) | `callback == NULL` | GDBus then sets the `NO_REPLY_EXPECTED` header flag; Eldbus sent without waiting but did **not** set it (`eldbus_pending.c`). A GDBus service then sends no reply; harmless unless the callee relied on replying |
| inside the callback: `eldbus_message_error_get(msg, &name, &text)` | `g_dbus_connection_call_finish(...)` returned `NULL` and set `error` | |
| inside the callback: `eldbus_message_arguments_get(msg, sig, ...)` | `g_variant_get(ret, "(" sig ")", ...)` then `g_variant_unref(ret)` | |

Rules for the GDBus callback:

- **Always call `g_dbus_connection_call_finish`.** It is what releases the result;
  skipping it leaks.
- `source` is the connection; `G_DBUS_CONNECTION(source)` is how you get it back.
- The reply `GVariant` is yours: `g_variant_unref` it on every path.
- The `GError` is yours: `g_error_free` it on every failure path.

## Timeouts

Same unit, same sentinel for "default", different sentinel for "never":

| Eldbus `timeout` (`double`, milliseconds) | GDBus `timeout_msec` (`gint`, milliseconds) |
|---|---|
| `-1` (library default, 25 s) | `-1` (default, 25 s) |
| `ELDBUS_TIMEOUT_INFINITE` | `G_MAXINT` |
| `N` | `N` |

No unit conversion is needed. (This differs from Ecore timers, which take
seconds.) GDBus accepts only `-1` or a value `>= 0`: `-1` is the 25 s default,
not "infinite", and any other negative value (e.g. a `-1` scaled by `1000`) fails
a precondition: `g_dbus_connection_call` logs a critical and never calls back;
`g_dbus_connection_call_sync` logs a critical and returns `NULL` **without**
setting `error`.

## Errors

| Situation | Eldbus: `eldbus_message_error_get` gives | GDBus: `GError` is |
|---|---|---|
| remote method returned an error | the remote error name + text | `g_dbus_error_is_remote_error(error)` is true; name from `g_dbus_error_get_remote_error(error)` (allocated, `g_free`) |
| no reply within the timeout | `org.freedesktop.DBus.Error.NoReply` (`ELDBUS_ERROR_PENDING_TIMEOUT`) | `G_IO_ERROR` / `G_IO_ERROR_TIMED_OUT` (local, **not** a remote error) |
| destination has no owner | `org.freedesktop.DBus.Error.ServiceUnknown` | `G_DBUS_ERROR` / `G_DBUS_ERROR_SERVICE_UNKNOWN` |
| call was cancelled | `org.enlightenment.DBus.Canceled` (`ELDBUS_ERROR_PENDING_CANCELED`) | `G_IO_ERROR` / `G_IO_ERROR_CANCELLED` |
| reply has an unexpected signature | you detect it: `eldbus_message_arguments_get` returns false | with a `reply_type`: `G_IO_ERROR` / `G_IO_ERROR_INVALID_ARGUMENT` |
| connection closed | `org.enlightenment.DBus.NoConnection` | `G_IO_ERROR` / `G_IO_ERROR_CLOSED` |

Translating error checks:

```c
/* Eldbus */
if (eldbus_message_error_get(msg, &name, &text)) {
    if (!strcmp(name, "org.example.Error.Busy")) retry();
    else if (!strcmp(name, ELDBUS_ERROR_PENDING_TIMEOUT)) give_up();
}

/* GDBus */
if (ret == NULL) {
    gchar *name = g_dbus_error_get_remote_error(error);          /* NULL if not a remote error */
    if (g_strcmp0(name, "org.example.Error.Busy") == 0) retry();
    else if (g_error_matches(error, G_IO_ERROR, G_IO_ERROR_TIMED_OUT) ||
             g_error_matches(error, G_DBUS_ERROR, G_DBUS_ERROR_NO_REPLY)) give_up();
    g_free(name);
    g_error_free(error);
}
```

For a remote error, `error->message` is prefixed
(`GDBus.Error:org.example.Error.Busy: text`). Call
`g_dbus_error_strip_remote_error(error)` before showing or comparing the text;
after that `error->message` is the bare text Eldbus gave you.

## Cancellation and object lifetime

This is the largest behavioral difference on the client side.

| | Eldbus | GDBus |
|---|---|---|
| handle | `Eldbus_Pending *` returned by the send | a `GCancellable *` you create and pass in |
| cancel | `eldbus_pending_cancel(pending)` | `g_cancellable_cancel(cancellable)` |
| when the callback runs | **synchronously, inside** `eldbus_pending_cancel` (with the Canceled error); never again afterwards | **later**, from the main loop, with `G_IO_ERROR_CANCELLED` |
| implicit cancel | releasing the proxy / object / connection cancels its pendings the same synchronous way | none |

So this Eldbus pattern is safe:

```c
eldbus_pending_cancel(obj->pending);   /* callback already ran */
free(obj);
```

and its literal translation is a use-after-free, because the GDBus callback still
arrives afterwards with `data` pointing at freed memory:

```c
g_cancellable_cancel(obj->cancellable);
free(obj);                             /* WRONG: _on_reply(…, obj) is still queued */
```

Use one of these two patterns:

```c
/* A. the callback never touches user data when cancelled */
static void _on_reply(GObject *source, GAsyncResult *res, gpointer data)
{
   GError *error = NULL;
   GVariant *ret = g_dbus_connection_call_finish(G_DBUS_CONNECTION(source), res, &error);
   if (g_error_matches(error, G_IO_ERROR, G_IO_ERROR_CANCELLED))
     { g_error_free(error); return; }           /* owner is gone: do not dereference data */
   Obj *obj = data;
   ...
}
/* owner teardown */
g_cancellable_cancel(obj->cancellable);
g_clear_object(&obj->cancellable);
free(obj);
```

```c
/* B. the call holds a reference on a reference-counted owner */
g_dbus_connection_call(..., cancellable, _on_reply, obj_ref(obj));
/* and the callback ends with obj_unref(obj) on every path */
```

One `GCancellable` per owner object, passed to every call that owner makes,
replaces Eldbus's "unref the proxy and its pendings go away". A cancelled
`GCancellable` stays cancelled — create a new one to make further calls.

Other `Eldbus_Pending` functions:

| Eldbus | GDBus |
|---|---|
| `eldbus_pending_destination_get` / `_path_get` / `_interface_get` / `_method_get` | not available from the result — carry what you need in the user data |
| `eldbus_pending_data_set` / `_get` / `_del`, `eldbus_pending_free_cb_add` | put it in the user data struct; free that struct at the end of the callback |

## Blocking call

```c
/* Eldbus */
Eldbus_Message *msg = eldbus_proxy_method_call_new(proxy, "GetValue");
eldbus_message_arguments_append(msg, "s", key);
Eldbus_Message *reply = eldbus_proxy_send_and_block(proxy, msg, 1000);
if (!reply || eldbus_message_error_get(reply, &errname, &errmsg)) { ... }
else eldbus_message_arguments_get(reply, "i", &value);
if (reply) eldbus_message_unref(reply);

/* GDBus */
GError *error = NULL;
GVariant *ret = g_dbus_connection_call_sync(conn, BUS, PATH, IFACE, "GetValue",
                                            g_variant_new("(s)", key), G_VARIANT_TYPE("(i)"),
                                            G_DBUS_CALL_FLAGS_NONE, 1000, NULL, &error);
if (ret == NULL) { ...; g_error_free(error); }
else { g_variant_get(ret, "(i)", &value); g_variant_unref(ret); }
```

Eldbus returns an **error message object** on failure; GDBus returns `NULL` plus a
`GError`. Test `ret == NULL`, not `error != NULL`: a failed precondition returns
`NULL` with `error` unset, and `if (error)` would report success. See
[connection-and-mainloop.md](connection-and-mainloop.md#blocking-calls-and-self-deadlock)
for the self-call deadlock.

### "Call, then spin the loop until the reply"

Command-line tools and one-shot clients often made an async call and then ran a
nested loop until the callback stopped it — a synchronous call in effect:

```c
/* Eldbus */
static void _on_reply(void *data, const Eldbus_Message *msg, Eldbus_Pending *p)
{ /* read msg */ ecore_main_loop_quit(); }
eldbus_proxy_call(proxy, "GetValue", _on_reply, data, -1, "s", key);
ecore_main_loop_begin();

/* GDBus */
GError *error = NULL;
GVariant *ret = g_dbus_connection_call_sync(conn, BUS, PATH, IFACE, "GetValue",
                                            g_variant_new("(s)", key), G_VARIANT_TYPE("(i)"),
                                            G_DBUS_CALL_FLAGS_NONE, -1 /* the old call's timeout */,
                                            NULL, &error);
if (ret == NULL) { /* the old error branch of _on_reply */ g_error_free(error); }
else { /* the old success branch of _on_reply */ g_variant_unref(ret); }
```

| Eldbus pattern | GDBus | When |
|---|---|---|
| `eldbus_proxy_call(…, cb, …)` (or `eldbus_proxy_send`) immediately followed by `ecore_main_loop_begin()`, with `ecore_main_loop_quit()` in `cb` | `g_dbus_connection_call_sync(…)` with the old call's timeout passed explicitly (see "Timeouts"), then the old `cb` body on the result | code that already blocks on purpose: CLI tools, one-shot clients |

The sync-call caveats apply unchanged: never from the thread that must serve the
call (a call into the same process from its main thread times out), and nothing
else is dispatched on that thread while it waits — no other replies, signals or
timers. In a service's main thread keep the async call instead. Keeping the
nested Ecore loop works only where Ecore integrates the GLib context
([connection-and-mainloop.md](connection-and-mainloop.md#main-loop-who-delivers-the-callbacks))
and keeps an EFL dependency.

When the old helper was variadic (`helper(method, "iisdis", …)`), forward the
arguments with `g_variant_new_va(fmt, NULL, &ap)`. Its format must describe one
value, so the signature needs the tuple parentheses: `"(iisdis)"`; update every
call site's format, or wrap it in the helper.

## Properties

Eldbus's property helpers are thin wrappers over `org.freedesktop.DBus.Properties`.
Call that interface directly:

| Eldbus | GDBus call on interface `"org.freedesktop.DBus.Properties"` | Reply |
|---|---|---|
| `eldbus_proxy_property_get(proxy, name, cb, data)` | method `"Get"`, parameters `g_variant_new("(ss)", IFACE, name)` | `"(v)"` |
| `eldbus_proxy_property_get_all(proxy, cb, data)` | method `"GetAll"`, parameters `g_variant_new("(s)", IFACE)` | `"(a{sv})"` |
| `eldbus_proxy_property_set(proxy, name, sig, value, cb, data)` | method `"Set"`, parameters `g_variant_new("(ssv)", IFACE, name, <value variant>)` | `"()"` |
| `eldbus_proxy_properties_changed_callback_add(proxy, cb, data)` | signal `"PropertiesChanged"` — see [signals-and-names.md](signals-and-names.md#properties-changed) | `"(sa{sv}as)"` |

```c
/* reading the Get reply */
GVariant *value;
g_variant_get(ret, "(v)", &value);
if (g_variant_is_of_type(value, G_VARIANT_TYPE_UINT32))
    level = g_variant_get_uint32(value);
g_variant_unref(value);
g_variant_unref(ret);

/* building the Set value: the inner value must have the property's exact type */
g_variant_new("(ssv)", IFACE, "Level", g_variant_new_uint32(level));
```

`eldbus_proxy_property_set` takes the raw C value for basic types
(`(void *)(intptr_t)42`, or a `const char *`); build the typed `GVariant` instead.

### When to use GDBusProxy

`eldbus_proxy_properties_monitor(proxy, EINA_TRUE)` makes Eldbus keep a local
property cache, read with `eldbus_proxy_property_local_get` /
`eldbus_proxy_property_local_get_all`, and report changes through
`ELDBUS_PROXY_EVENT_PROPERTY_CHANGED` / `ELDBUS_PROXY_EVENT_PROPERTY_LOADED`. That
feature — and only that — maps to `GDBusProxy`:

| Eldbus | GDBusProxy |
|---|---|
| `eldbus_proxy_properties_monitor(proxy, EINA_TRUE)` | `g_dbus_proxy_new(conn, G_DBUS_PROXY_FLAGS_NONE, NULL, BUS, PATH, IFACE, cancellable, on_ready, data)` + `g_dbus_proxy_new_finish(res, &error)` |
| `ELDBUS_PROXY_EVENT_PROPERTY_LOADED` | the `on_ready` callback: the cache is filled when the proxy is returned |
| `eldbus_proxy_property_local_get(proxy, name)` | `g_dbus_proxy_get_cached_property(proxy, name)` — new reference or `NULL`; `g_variant_unref` |
| `eldbus_proxy_property_local_get_all(proxy)` | `g_dbus_proxy_get_cached_property_names(proxy)` (`g_strfreev`) + a lookup per name |
| `ELDBUS_PROXY_EVENT_PROPERTY_CHANGED` / `_PROPERTY_REMOVED` | `g_signal_connect(proxy, "g-properties-changed", G_CALLBACK(cb), data)`; `void cb(GDBusProxy *proxy, GVariant *changed_properties, GStrv invalidated_properties, gpointer user_data)` — `changed_properties` is an `a{sv}` |
| `eldbus_proxy_properties_monitor(proxy, EINA_FALSE)` / `eldbus_proxy_unref(proxy)` | `g_object_unref(proxy)` |

Be aware of what constructing a `GDBusProxy` does that `eldbus_proxy_get` does
not: it talks to the bus (resolves the name owner, loads all properties with
`GetAll`, subscribes to signals) and may **auto-start** an activatable service.
`g_dbus_proxy_new_sync` therefore blocks. Flags
`G_DBUS_PROXY_FLAGS_DO_NOT_LOAD_PROPERTIES`,
`G_DBUS_PROXY_FLAGS_DO_NOT_CONNECT_SIGNALS` and
`G_DBUS_PROXY_FLAGS_DO_NOT_AUTO_START` switch those parts off — but a proxy with
all of them set offers nothing over plain `g_dbus_connection_call`.

## Standard-interface helpers

| Eldbus | GDBus call | Reply |
|---|---|---|
| `eldbus_object_peer_ping(obj, cb, data)` | `"org.freedesktop.DBus.Peer"`, `"Ping"` | `"()"` |
| `eldbus_object_peer_machine_id_get(obj, cb, data)` | `"org.freedesktop.DBus.Peer"`, `"GetMachineId"` | `"(s)"` |
| `eldbus_object_introspect(obj, cb, data)` | `"org.freedesktop.DBus.Introspectable"`, `"Introspect"` | `"(s)"` |
| `eldbus_object_managed_objects_get(obj, cb, data)` | `"org.freedesktop.DBus.ObjectManager"`, `"GetManagedObjects"` | `"(a{oa{sa{sv}}})"` |

Parsing an introspection document:

| Eldbus | GDBus |
|---|---|
| `eldbus_introspection_parse(xml)` → `Eldbus_Introspection_Node *` | `g_dbus_node_info_new_for_xml(xml, &error)` → `GDBusNodeInfo *` |
| `eldbus_introspection_node_free(node)` | `g_dbus_node_info_unref(node)` |
| `eldbus_introspection_interface_find(node->interfaces, name)` | `g_dbus_node_info_lookup_interface(node, name)` |
| `Eina_List *` members (`interfaces`, `methods`, `signals`, `properties`, `arguments`) | `NULL`-terminated arrays (`node->interfaces`, `iface->methods`, `iface->signals`, `iface->properties`, `method->in_args`, `method->out_args`) |
| `Eldbus_Introspection_Argument.direction` | separate `in_args` / `out_args` arrays |
| `Eldbus_Introspection_Property.access` | `property->flags` (`G_DBUS_PROPERTY_INFO_FLAGS_READABLE`, `G_DBUS_PROPERTY_INFO_FLAGS_WRITABLE`) |
