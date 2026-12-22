# Signals and bus names: Eldbus -> GDBus

> Verified against efl 1.25.1 (`src/lib/eldbus`, Tizen fork) and GIO 2.80.5 headers (Tizen build sysroot); run-time behavior confirmed on GIO 2.80 against a private session bus — provenance, not a version you must match.

## Receiving signals

| Eldbus | GDBus |
|---|---|
| `Eldbus_Signal_Handler *sh` | `guint id` (0 is never a valid id) — you must also keep the `GDBusConnection *` to unsubscribe |
| `eldbus_signal_handler_add(conn, sender, path, interface, member, cb, data)` | `g_dbus_connection_signal_subscribe(conn, sender, interface, member, path, NULL, G_DBUS_SIGNAL_FLAGS_NONE, cb, data, NULL)` |
| `eldbus_proxy_signal_handler_add(proxy, member, cb, data)` | same, with the proxy's `BUS`, `IFACE`, `PATH` |
| `eldbus_object_signal_handler_add(obj, interface, member, cb, data)` | same, with the object's `BUS`, `PATH` |
| `eldbus_signal_handler_del(sh)` / `eldbus_signal_handler_unref(sh)` | `g_dbus_connection_signal_unsubscribe(conn, id)` |
| any filter argument `NULL` | `NULL` — "match all", in both |

**The argument order changes**: Eldbus is `(sender, path, interface, member)`;
GDBus is `(sender, interface, member, path, arg0)`. Both `interface` and `path`
are plain strings, so a mistake compiles; at run time GLib logs a
`GLib-GIO-CRITICAL` (`g_dbus_is_interface_name` assertion) and returns id 0, and
nothing is ever delivered (pitfall 6).

Callback:

```c
/* Eldbus */
static void
_on_changed(void *data, const Eldbus_Message *msg)
{
   int value;
   if (!eldbus_message_arguments_get(msg, "i", &value)) return;
   use(data, eldbus_message_sender_get(msg), eldbus_message_path_get(msg), value);
}

/* GDBus */
static void
_on_changed(GDBusConnection *connection, const gchar *sender_name, const gchar *object_path,
            const gchar *interface_name, const gchar *signal_name,
            GVariant *parameters, gpointer user_data)
{
   gint32 value;
   if (!g_variant_is_of_type(parameters, G_VARIANT_TYPE("(i)"))) return;   /* signals are not type-checked for you */
   g_variant_get(parameters, "(i)", &value);
   use(user_data, sender_name, object_path, value);
}
```

| Inside the Eldbus callback | Inside the GDBus callback |
|---|---|
| `eldbus_message_sender_get(msg)` | `sender_name` (the **unique** name of the emitter, also when you subscribed with a well-known name — same as Eldbus) |
| `eldbus_message_path_get(msg)` / `_interface_get(msg)` / `_member_get(msg)` | `object_path` / `interface_name` / `signal_name` |
| `eldbus_message_arguments_get(msg, sig, ...)` | type-check `parameters`, then `g_variant_get` |
| the message is valid only during the callback | `parameters` is borrowed for the callback; `g_variant_ref` to keep it |

Behavior that matches and needs no work: when `sender` is a well-known name, both
libraries track its current owner and deliver only signals from that owner,
following ownership changes.

### Argument matching

| Eldbus | GDBus |
|---|---|
| `eldbus_signal_handler_match_extra_set(sh, "arg0", "value", NULL)` | pass `"value"` as the `arg0` parameter of `g_dbus_connection_signal_subscribe` |
| arg0 as an object-path prefix / namespace | `G_DBUS_SIGNAL_FLAGS_MATCH_ARG0_PATH` / `G_DBUS_SIGNAL_FLAGS_MATCH_ARG0_NAMESPACE` in the flags |
| `"arg1"`, `"arg2"`, … | **not supported** — subscribe without it and compare that argument inside the callback |

### Subscription lifetime

- `eldbus_proxy_unref` / `eldbus_object_unref` / `eldbus_connection_unref` deleted
  the handlers made through that handle. GDBus subscriptions stay until you
  unsubscribe each id. Store the ids next to their owner and unsubscribe in its
  teardown.
- After `g_dbus_connection_signal_unsubscribe` returns (called from the thread
  that dispatches the callbacks) the callback is not invoked again.
- If the user data must be freed, pass a `GDestroyNotify` as the last argument of
  `g_dbus_connection_signal_subscribe` instead of freeing it right after
  unsubscribing; GDBus calls it once nothing can reference the data any more.

### Properties changed

```c
/* Eldbus */
sh = eldbus_proxy_properties_changed_callback_add(proxy, _on_props, data);

/* GDBus: arg0 of PropertiesChanged is the interface the properties belong to */
id = g_dbus_connection_signal_subscribe(conn, BUS,
        "org.freedesktop.DBus.Properties", "PropertiesChanged", PATH,
        IFACE,                                   /* arg0 */
        G_DBUS_SIGNAL_FLAGS_NONE, _on_props, data, NULL);

static void
_on_props(GDBusConnection *c, const gchar *sender, const gchar *path, const gchar *iface,
          const gchar *signal, GVariant *parameters, gpointer user_data)
{
   const gchar *changed_iface, *key;
   GVariantIter *changed, *invalidated;
   GVariant *value;
   if (!g_variant_is_of_type(parameters, G_VARIANT_TYPE("(sa{sv}as)"))) return;
   g_variant_get(parameters, "(&sa{sv}as)", &changed_iface, &changed, &invalidated);
   while (g_variant_iter_loop(changed, "{&sv}", &key, &value))
     on_property(user_data, key, value);
   while (g_variant_iter_loop(invalidated, "&s", &key))
     on_property_invalidated(user_data, key);
   g_variant_iter_free(changed);
   g_variant_iter_free(invalidated);
}
```

### ObjectManager signals

| Eldbus | GDBus subscription on `"org.freedesktop.DBus.ObjectManager"` | Parameters |
|---|---|---|
| `eldbus_object_manager_interfaces_added(obj, cb, data)` | member `"InterfacesAdded"` | `"(oa{sa{sv}})"` |
| `eldbus_object_manager_interfaces_removed(obj, cb, data)` | member `"InterfacesRemoved"` | `"(oas)"` |

`ELDBUS_OBJECT_EVENT_IFACE_ADDED` / `_IFACE_REMOVED` / `_PROPERTY_CHANGED` /
`_PROPERTY_REMOVED` (via `eldbus_object_event_callback_add`) are Eldbus-side
conveniences built on those two signals plus `PropertiesChanged`; subscribe to the
underlying signals. `GDBusObjectManagerClient` is the high-level GIO equivalent,
but it is a different object model — adopt it only if the module is being
redesigned anyway.

## Watching a name's owner

```c
/* Eldbus: one callback, empty string means "no owner" */
static void _on_owner(void *data, const char *bus, const char *old_id, const char *new_id)
{
   if (new_id[0]) on_service_up(data, new_id); else on_service_down(data);
}
eldbus_name_owner_changed_callback_add(conn, BUS, _on_owner, data, EINA_TRUE);
...
eldbus_name_owner_changed_callback_del(conn, BUS, _on_owner, data);

/* GDBus: two callbacks */
static void _on_appeared(GDBusConnection *c, const gchar *name, const gchar *name_owner, gpointer data)
{ on_service_up(data, name_owner); }
static void _on_vanished(GDBusConnection *c, const gchar *name, gpointer data)
{ on_service_down(data); }
guint watch_id = g_bus_watch_name_on_connection(conn, BUS, G_BUS_NAME_WATCHER_FLAGS_NONE,
                                                _on_appeared, _on_vanished, data, NULL);
...
g_bus_unwatch_name(watch_id);
```

Differences:

| | Eldbus | GDBus |
|---|---|---|
| initial state | reported once (from an idler, or when the `GetNameOwner` reply arrives) **if and only if `allow_initial_call` is true**: `new_id` is the owner, or `""` if the name has none (`eldbus_core.c`, `eldbus_name_owner_changed_callback_add` / `on_get_name_owner`) | **always** reported once, asynchronously: "appeared" if owned, "vanished" if not |
| old owner id | passed (`old_id`) | not passed |
| owner replaced directly | one call with both ids | "vanished" then "appeared" |
| activation | never starts the service | `G_BUS_NAME_WATCHER_FLAGS_AUTO_START` would; keep `G_BUS_NAME_WATCHER_FLAGS_NONE` |

With `allow_initial_call = EINA_TRUE` the old code already got the initial state,
including "no owner", so keep the first GDBus callback: dropping the initial
"vanished" loses a startup `on_service_down` the old code ran. Only with
`EINA_FALSE` ignore the first callback explicitly — it always comes.

## Owning and querying names

Eldbus exposes the bus daemon's methods one-to-one and gives you the raw reply
code. The most faithful translation is to call the same methods on
`org.freedesktop.DBus`; the flag bits and reply codes are the D-Bus wire values
and stay the same numbers.

All rows below: destination `"org.freedesktop.DBus"`, path
`"/org/freedesktop/DBus"`, interface `"org.freedesktop.DBus"`.

| Eldbus | Method | Parameters | Reply |
|---|---|---|---|
| `eldbus_name_request(conn, name, flags, cb, data)` | `"RequestName"` | `g_variant_new("(su)", name, flags)` | `"(u)"` — 1 primary owner, 2 in queue, 3 exists, 4 already owner |
| `eldbus_name_release(conn, name, cb, data)` | `"ReleaseName"` | `g_variant_new("(s)", name)` | `"(u)"` — 1 released, 2 non-existent, 3 not owner |
| `eldbus_name_owner_get(conn, name, cb, data)` | `"GetNameOwner"` | `g_variant_new("(s)", name)` | `"(s)"` |
| `eldbus_name_owner_has(conn, name, cb, data)` | `"NameHasOwner"` | `g_variant_new("(s)", name)` | `"(b)"` |
| `eldbus_names_list(conn, cb, data)` | `"ListNames"` | `NULL` | `"(as)"` |
| `eldbus_names_activatable_list(conn, cb, data)` | `"ListActivatableNames"` | `NULL` | `"(as)"` |
| `eldbus_name_start(conn, name, flags, cb, data)` | `"StartServiceByName"` | `g_variant_new("(su)", name, flags)` | `"(u)"` — 1 started, 2 already running |
| `eldbus_hello(conn, cb, data)` | — | — | delete: a GDBus message-bus connection has already said Hello |

| Eldbus flag / code | Value | Use in the raw call |
|---|---|---|
| `ELDBUS_NAME_REQUEST_FLAG_ALLOW_REPLACEMENT` | `0x1` | same number |
| `ELDBUS_NAME_REQUEST_FLAG_REPLACE_EXISTING` | `0x2` | same number |
| `ELDBUS_NAME_REQUEST_FLAG_DO_NOT_QUEUE` | `0x4` | same number |
| `ELDBUS_NAME_REQUEST_REPLY_PRIMARY_OWNER` … `_ALREADY_OWNER` | 1 … 4 | compare the `u` in the reply |

Define local constants for these numbers; the `ELDBUS_*` macros disappear with the
header.

### The managed alternative

`g_bus_own_name_on_connection(conn, name, flags, on_acquired, on_lost, data, NULL)`
/ `g_bus_unown_name(owner_id)` owns a name for as long as the id is held and tells
you when it is acquired or lost. It is the idiomatic GIO API, but it is **not** a
drop-in for `eldbus_name_request`: there is no reply code, "lost" also fires when
the name could not be acquired, and it releases the name on `g_bus_unown_name`.
Use it only when the old code's intent was simply "own this name while I run" and
it did not branch on the reply code. Its flags are
`G_BUS_NAME_OWNER_FLAGS_ALLOW_REPLACEMENT`, `G_BUS_NAME_OWNER_FLAGS_REPLACE` and
`G_BUS_NAME_OWNER_FLAGS_DO_NOT_QUEUE`; carry over every flag the old
`eldbus_name_request` passed (without `DO_NOT_QUEUE`, "lost" fires but the process
stays queued and may acquire the name later, instead of giving up).

`g_bus_own_name(bus_type, name, flags, bus_acquired, name_acquired, name_lost,
data, free_func)` is the same with a `GBusType` instead of a connection: it uses
the shared `g_bus_get` connection (exit-on-close applies) and adds a
`bus_acquired` callback that receives it. Release with `g_bus_unown_name` as
well.
