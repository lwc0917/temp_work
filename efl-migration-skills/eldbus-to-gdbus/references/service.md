# Service side: Eldbus_Service_Interface -> GDBus object registration

> Verified against efl 1.25.1 (`src/lib/eldbus`, Tizen fork) and GIO 2.80.5 headers (Tizen build sysroot); run-time behavior confirmed on GIO 2.80 against a private session bus — provenance, not a version you must match.

## Shape of the change

| | Eldbus | GDBus |
|---|---|---|
| interface description | C tables: `Eldbus_Method[]`, `Eldbus_Signal[]`, `Eldbus_Property[]` in an `Eldbus_Service_Interface_Desc` | introspection **XML** parsed into a `GDBusInterfaceInfo` |
| method dispatch | one C callback **per method**, listed in the table | one `method_call` function **per interface**; you branch on `method_name` |
| reply | the callback **returns** an `Eldbus_Message *` | you call `g_dbus_method_invocation_return_*` on the `GDBusMethodInvocation` |
| handle | `Eldbus_Service_Interface *` | `guint` registration id (+ the connection) |
| `Introspectable`, `Properties` | added automatically | added automatically (plus `Peer`) |

## Registration

```c
/* Eldbus */
static Eldbus_Message *_echo(const Eldbus_Service_Interface *iface, const Eldbus_Message *msg);
static Eina_Bool _count_get(const Eldbus_Service_Interface *iface, const char *propname,
                            Eldbus_Message_Iter *iter, const Eldbus_Message *request_msg,
                            Eldbus_Message **error);
enum { SIGNAL_CHANGED };
static const Eldbus_Method methods[] = {
   { "Echo", ELDBUS_ARGS({"s", "text"}), ELDBUS_ARGS({"s", "reply"}), _echo, 0 },
   { NULL, NULL, NULL, NULL, 0 }
};
static const Eldbus_Signal signals[] = {
   [SIGNAL_CHANGED] = { "Changed", ELDBUS_ARGS({"i", "value"}), 0 },
   { NULL, NULL, 0 }
};
static const Eldbus_Property properties[] = {
   { "Count", "u", _count_get, NULL, 0 },
   { NULL, NULL, NULL, NULL, 0 }
};
static const Eldbus_Service_Interface_Desc desc = { IFACE, methods, signals, properties, NULL, NULL };
iface = eldbus_service_interface_register(conn, PATH, &desc);
```

```c
/* GDBus */
static const gchar introspection_xml[] =
  "<node>"
  "  <interface name='" IFACE "'>"
  "    <method name='Echo'>"
  "      <arg type='s' name='text' direction='in'/>"
  "      <arg type='s' name='reply' direction='out'/>"
  "    </method>"
  "    <signal name='Changed'>"
  "      <arg type='i' name='value'/>"
  "    </signal>"
  "    <property name='Count' type='u' access='read'/>"
  "  </interface>"
  "</node>";

static const GDBusInterfaceVTable vtable = { _on_method_call, _on_get_property, NULL, { 0 } };

GError *error = NULL;
GDBusNodeInfo *node = g_dbus_node_info_new_for_xml(introspection_xml, &error);
guint reg_id = g_dbus_connection_register_object(conn, PATH, node->interfaces[0],
                                                 &vtable, user_data, NULL, &error);
g_dbus_node_info_unref(node);      /* the registration keeps its own reference */
if (reg_id == 0) { /* log error->message */ g_clear_error(&error); }
```

Translating the tables to XML:

| Eldbus table entry | XML |
|---|---|
| `Eldbus_Method.member` | `<method name='…'>` |
| `Eldbus_Method.in` — `ELDBUS_ARGS({"s", "text"}, …)` | `<arg type='s' name='text' direction='in'/>` each |
| `Eldbus_Method.out` | `<arg … direction='out'/>` each |
| `Eldbus_Signal.name` + `.args` | `<signal name='…'>` + `<arg type='…' name='…'/>` (no direction) |
| `Eldbus_Property.name`, `.type` | `<property name='…' type='…' access='…'/>` |
| property readable: own `get_func` **or** the interface's `default_get` | `access='read'` |
| property writable: own `set_func` **or** the interface's `default_set` | `access='write'` |
| both readable and writable (by either rule) | `access='readwrite'` |
| `ELDBUS_METHOD_FLAG_DEPRECATED` / `ELDBUS_SIGNAL_FLAG_DEPRECATED` / `ELDBUS_PROPERTY_FLAG_DEPRECATED` | child `<annotation name='org.freedesktop.DBus.Deprecated' value='true'/>` |
| `ELDBUS_METHOD_FLAG_NOREPLY` | child `<annotation name='org.freedesktop.DBus.Method.NoReply' value='true'/>` |

The XML is the contract other processes see. Transcribe names, signatures and
argument order **exactly** from the tables; do not "tidy" them. Eldbus generated
`access` from the callbacks (`eldbus_service.c`, `_instrospect_append_property`),
so check `default_get` / `default_set` in the `Eldbus_Service_Interface_Desc`
before deciding a property is read-only.

Static introspection data is a valid alternative to XML: `GDBusArgInfo` /
`GDBusMethodInfo` / `GDBusSignalInfo` / `GDBusPropertyInfo` /
`GDBusInterfaceInfo` structs declared `static const` with `ref_count = -1`
("statically allocated", `gdbusintrospection.h`) and `NULL`-terminated pointer
arrays. There is no parse step; the same transcription rules apply.

| Eldbus | GDBus |
|---|---|
| `eldbus_service_interface_register(conn, path, &desc)` | `g_dbus_connection_register_object(conn, path, info, &vtable, user_data, free_func, &error)` |
| `eldbus_service_interface_register2(conn, path, &desc2)` (methods with per-method `data`) | same; carry the data in `user_data` or in your dispatch table |
| `eldbus_service_interface_unregister(iface)` | `g_dbus_connection_unregister_object(conn, reg_id)` |
| `eldbus_service_object_unregister(iface)` (every interface on that path) | `g_dbus_connection_unregister_object` for each id registered on the path |
| `eldbus_service_connection_get(iface)` / `eldbus_service_object_path_get(iface)` | the `connection` / `object_path` arguments of the handler, or your own struct |
| `eldbus_service_object_data_set(iface, key, data)` / `_get` / `_del` | the `user_data` given at registration |

Several interfaces on one path: call `g_dbus_connection_register_object` once per
interface (same path, different `GDBusInterfaceInfo`), keeping every id.

## Method handlers

```c
/* Eldbus */
static Eldbus_Message *
_echo(const Eldbus_Service_Interface *iface, const Eldbus_Message *msg)
{
   const char *text;
   if (!eldbus_message_arguments_get(msg, "s", &text))
     return eldbus_message_error_new(msg, "org.example.Error.InvalidArgs", "expected a string");
   Eldbus_Message *reply = eldbus_message_method_return_new(msg);
   eldbus_message_arguments_append(reply, "s", text);
   return reply;
}

/* GDBus */
static void
_on_method_call(GDBusConnection *connection, const gchar *sender, const gchar *object_path,
                const gchar *interface_name, const gchar *method_name, GVariant *parameters,
                GDBusMethodInvocation *invocation, gpointer user_data)
{
   if (g_strcmp0(method_name, "Echo") == 0)
     {
        const gchar *text;
        g_variant_get(parameters, "(&s)", &text);     /* already validated against the XML */
        g_dbus_method_invocation_return_value(invocation, g_variant_new("(s)", text));
        return;
     }
   g_dbus_method_invocation_return_dbus_error(invocation,
        "org.freedesktop.DBus.Error.UnknownMethod", "Unknown method");
}
```

| Eldbus method callback | GDBus `method_call` |
|---|---|
| one function per method | one function; branch on `method_name` (keep the old per-method functions and call them from the branch, or use a small `{ name, handler }` table) |
| `return eldbus_message_method_return_new(msg);` on a method with **no** out arguments | `g_dbus_method_invocation_return_value(invocation, NULL);` |
| `return eldbus_message_method_return_new(msg);` with nothing appended, on a method **with** out arguments (typical early-error path) | **not** `return_value(invocation, NULL)` — GDBus drops that reply (see "The reply must match the XML"). Decide and report: an error reply (table below), or a value of the declared type |
| reply with arguments | `g_dbus_method_invocation_return_value(invocation, g_variant_new("(…)", …));` — the tuple type must equal the method's out args |
| `return eldbus_message_error_new(msg, name, text);` | `g_dbus_method_invocation_return_dbus_error(invocation, name, text);` |
| `eldbus_message_sender_get(msg)` | `sender` |
| `eldbus_message_path_get(msg)` | `object_path` |
| `eldbus_message_arguments_get(msg, sig, …)` returning false → error reply | not needed for the declared signature: GDBus answers wrong-signature and unknown-method calls itself and does not invoke the handler. The wire error name changes from `org.freedesktop.DBus.Error.InvalidSignature` (Eldbus, `eldbus_service.c`) to `org.freedesktop.DBus.Error.InvalidArgs` (GDBus) — the one contract change plain registration cannot avoid; state it in the report |
| `Eldbus_Method_Data_Cb` `data` (`ELDBUS_METHOD_FLAG_HAS_DATA`) | `user_data` |

### Error replies

All of these complete (take ownership of) `invocation`. Standard
`org.freedesktop.DBus.Error.*` names correspond to `G_DBUS_ERROR_*` codes, and
both forms below put the same error name on the wire.

| Eldbus | GDBus | Ownership / note |
|---|---|---|
| `eldbus_message_error_new(msg, name, text)` | `g_dbus_method_invocation_return_dbus_error(invocation, name, text)` | any valid D-Bus error name; the literal translation |
| `eldbus_message_error_new(msg, "org.freedesktop.DBus.Error.Failed", text)` | `g_dbus_method_invocation_return_error_literal(invocation, G_DBUS_ERROR, G_DBUS_ERROR_FAILED, text)` | same for other standard names, e.g. `G_DBUS_ERROR_UNKNOWN_METHOD` |
| text built with `printf` / `eina_strbuf` | `g_dbus_method_invocation_return_error(invocation, domain, code, "fmt", …)` | |
| error held in a `GError *error` | `g_dbus_method_invocation_return_gerror(invocation, error); g_error_free(error);` | `return_gerror` takes `const GError *` and does **not** free it |
| same, handing the error over | `g_dbus_method_invocation_take_error(invocation, error);` | takes ownership of `error` (transfer full); do not free it |

With a domain other than `G_DBUS_ERROR` (or one registered with
`g_dbus_error_register_error`), GDBus sends a generated
`org.gtk.GDBus.UnmappedGError.Quark…` name. To reproduce a project-specific error
name from the old code, use `return_dbus_error` with that name.

Rules:

- **Every invocation must be completed exactly once** with one
  `g_dbus_method_invocation_return_*` call (or `take_error`). Each of them takes
  ownership of `invocation`; do not use it afterwards and do not unref it. A path
  that returns without completing leaves the caller waiting until its timeout.
- `parameters` is borrowed; strings unpacked with `&s` die with it.

### The reply must match the XML

`g_dbus_method_invocation_return_value` compares the tuple with the method's
`<arg direction='out'>` list (`gdbusmethodinvocation.c`, the implementation
shared by `return_value` and `return_value_with_unix_fd_list`; `NULL` counts as
`()`). On a
mismatch it logs `GLib-GIO-WARNING: Type of return value is incorrect: expected
'(b)', got '()'`, frees the invocation and sends **nothing**; the caller waits
until its timeout (25 s by default). Eldbus never checked, so an Eldbus handler
that returned an empty `method_return` answered at once; the literal GDBus
translation hangs the client.

| Old handler path | GDBus |
|---|---|
| method declares **no** out args; returned an empty reply, or `NULL` for "no reply" (`ELDBUS_METHOD_FLAG_NOREPLY` too) | `g_dbus_method_invocation_return_value(invocation, NULL)` |
| method declares out args; returned an empty reply or `NULL` | decide and report: return a correctly typed value, or a D-Bus error (`return_dbus_error(invocation, "org.freedesktop.DBus.Error.Failed", …)` or `return_error_literal(…, G_DBUS_ERROR, G_DBUS_ERROR_FAILED, …)`). Either is a visible change from the Eldbus behavior; name it in the report |
| returned `NULL` and replied **later** from a stored `msg` | not either row above: a deferred reply, see "Deferred replies". Completing it now as well completes it twice |
| replied with arguments whose types differ from the declared out args (Eldbus sent them as they were) | callers received the actual types, `Introspect` shows the declared ones; GDBus cannot keep both. Decide and report: a value of the declared type, or XML out args that match what was sent |
| caller set NO_REPLY_EXPECTED | still complete the invocation once, with any of the above: GDBus then frees it without sending anything or checking the type |

Build the reply format string and the XML out signature from one constant or
macro, so they cannot drift apart. The `emit_signal` side has no such check
(see "Emitting signals").

### Deferred replies

```c
/* Eldbus: keep the request, reply later */
req->msg = eldbus_message_ref((Eldbus_Message *)msg);
return NULL;
...
Eldbus_Message *reply = eldbus_message_method_return_new(req->msg);
eldbus_message_arguments_append(reply, "i", result);
eldbus_connection_send(conn, reply, NULL, NULL, -1);
eldbus_message_unref(req->msg);

/* GDBus: keep the invocation, complete it later */
req->invocation = invocation;                 /* you own it until you complete it */
return;
...
g_dbus_method_invocation_return_value(req->invocation, g_variant_new("(i)", result));
req->invocation = NULL;
```

If the request is abandoned (owner destroyed, client gone), still complete the
invocation with an error rather than dropping it.

## Eldbus types in your own APIs

Helpers that take or return Eldbus types (dispatch helpers returning the reply,
"append debug info into this iterator" functions) are part of the migration:
their prototypes change, together with the declaration in the project header and
every caller, also in other directories. List each changed prototype in the
report. This is not the scope creep of pitfall 18: there, a non-Eldbus type is
altered to make an edit compile.

| Your function takes or returns… | Change it to | Note |
|---|---|---|
| `const Eldbus_Message *msg` (request, to read arguments) | `GVariant *parameters` (borrowed) | |
| returns `Eldbus_Message *` (reply or error; `NULL` = "reply later") and takes `Eldbus_Connection *conn, const Eldbus_Message *msg` | returns `void`, takes `GDBusMethodInvocation *invocation`, which it must complete exactly once (or store, for a deferred reply) | the reply-type rule above applies |
| `Eldbus_Message_Iter *iter` to append into | `GVariantBuilder *builder` | decide who opens the container. If the callee used to open `"as"` itself (`eldbus_message_iter_arguments_append(iter, "as", &sub)`), the new contract is usually: the caller runs `g_variant_builder_init(&b, G_VARIANT_TYPE("as"))`, the callee only `g_variant_builder_add`s. Write the contract in the header comment |
| `Eldbus_Message_Iter *iter` to read from | `GVariant *` or `GVariantIter *` | |
| `Eldbus_Connection *` | `GDBusConnection *` | |
| `Eldbus_Proxy *` / `Eldbus_Object *` | the `GDBusConnection *` plus the name strings, or your own struct holding them | see [method-calls.md](method-calls.md) |

## Properties

```c
/* Eldbus getter: append the value into the variant iterator */
static Eina_Bool
_count_get(const Eldbus_Service_Interface *iface, const char *propname, Eldbus_Message_Iter *iter,
           const Eldbus_Message *request_msg, Eldbus_Message **error)
{
   eldbus_message_iter_basic_append(iter, 'u', count);
   return EINA_TRUE;
}

/* GDBus getter: return a value of exactly the declared type (not wrapped in a variant) */
static GVariant *
_on_get_property(GDBusConnection *connection, const gchar *sender, const gchar *object_path,
                 const gchar *interface_name, const gchar *property_name,
                 GError **error, gpointer user_data)
{
   if (g_strcmp0(property_name, "Count") == 0)
     return g_variant_new_uint32(count);
   g_set_error(error, G_DBUS_ERROR, G_DBUS_ERROR_UNKNOWN_PROPERTY, "No property %s", property_name);
   return NULL;
}
```

| Eldbus | GDBus |
|---|---|
| `Eldbus_Property.get_func`, or `Eldbus_Service_Interface_Desc.default_get` | `GDBusInterfaceVTable.get_property` (one function for all properties) |
| getter returns `EINA_TRUE` after appending to `iter` | return the `GVariant` (a floating one is fine) |
| getter returns `EINA_FALSE` and sets `*error` to an error message | return `NULL` and set `*error` |
| `Eldbus_Property.set_func`, or `default_set`; returns a reply message | `GDBusInterfaceVTable.set_property`; return `TRUE`, or `FALSE` with `*error` set |
| setter reads the new value from `iter` | `value` argument — already unwrapped and of the declared type |
| `GetAll` | answered by GDBus by calling `get_property` for every readable property in the XML |

GDBus only routes a `Set` to `set_property` when the XML says `access='write'` or
`'readwrite'`, and only calls `get_property` for readable ones. A property the old
table served through `default_get` must still be listed in the XML.

### Announcing a property change

`eldbus_service_property_changed(iface, "Count")` queues the name; Eldbus later
calls the getter and emits `PropertiesChanged` itself, batching several changes.
GDBus's plain registration API has no such helper — emit the signal:

```c
GVariantBuilder changed, invalidated;
g_variant_builder_init(&changed, G_VARIANT_TYPE("a{sv}"));
g_variant_builder_init(&invalidated, G_VARIANT_TYPE("as"));
g_variant_builder_add(&changed, "{sv}", "Count", g_variant_new_uint32(count));
g_dbus_connection_emit_signal(conn, NULL, PATH,
                              "org.freedesktop.DBus.Properties", "PropertiesChanged",
                              g_variant_new("(sa{sv}as)", IFACE, &changed, &invalidated),
                              &error);
```

| Eldbus | GDBus |
|---|---|
| `eldbus_service_property_changed(iface, name)` | add `{name, value}` to the `changed` builder above |
| `eldbus_service_property_invalidate_set(iface, name, EINA_TRUE)` | add `name` to the `invalidated` builder (and make `get_property` fail for it) |

The value sent must be the property's declared type. Several changes can share one
emission by adding more entries, which keeps Eldbus's batching.

## Emitting signals

| Eldbus | GDBus |
|---|---|
| `eldbus_service_signal_emit(iface, SIGNAL_CHANGED, value)` | `g_dbus_connection_emit_signal(conn, NULL, PATH, IFACE, "Changed", g_variant_new("(i)", value), &error)` |
| `msg = eldbus_service_signal_new(iface, SIGNAL_CHANGED);` + appends + `eldbus_service_signal_send(iface, msg)` | build the `GVariant`, then the same `g_dbus_connection_emit_signal` |
| `eldbus_message_signal_new(path, iface, name)` + `eldbus_connection_send(conn, msg, NULL, NULL, -1)` | same |

Eldbus identifies a signal by its **index in the table**; GDBus by **name**. Turn
the enum of indices into the name strings (the XML has them). The second argument
of `g_dbus_connection_emit_signal` is the destination: `NULL` broadcasts, which is
what Eldbus does.

`g_dbus_connection_emit_signal` does not check the parameters against the XML;
a wrong tuple is sent as-is. Build it from the same signature the XML declares.
(Method replies are the opposite: they are checked and dropped on a mismatch —
see "The reply must match the XML".)

## Fallback (subtree) registration

`eldbus_service_interface_fallback_register(conn, path, &desc)` handles `path`
**and every path below it, at any depth**; the handler reads the real target with
`eldbus_message_path_get(msg)`.

GDBus's counterpart is a subtree:

```c
static gchar **
_enumerate(GDBusConnection *c, const gchar *sender, const gchar *object_path, gpointer user_data)
{ return g_new0(gchar *, 1); }                       /* no fixed children: empty NULL-terminated list */

static GDBusInterfaceInfo **
_introspect(GDBusConnection *c, const gchar *sender, const gchar *object_path,
            const gchar *node, gpointer user_data)
{
   GDBusInterfaceInfo **ifaces = g_new0(GDBusInterfaceInfo *, 2);
   ifaces[0] = g_dbus_interface_info_ref(iface_info);
   return ifaces;
}

static const GDBusInterfaceVTable *
_dispatch(GDBusConnection *c, const gchar *sender, const gchar *object_path,
          const gchar *interface_name, const gchar *node, gpointer *out_user_data,
          gpointer user_data)
{
   *out_user_data = user_data;
   return &vtable;                                    /* the handler then receives the full object_path */
}

static const GDBusSubtreeVTable subtree_vtable = { _enumerate, _introspect, _dispatch, { 0 } };

guint subtree_id = g_dbus_connection_register_subtree(conn, PATH, &subtree_vtable,
                       G_DBUS_SUBTREE_FLAGS_DISPATCH_TO_UNENUMERATED_NODES,
                       user_data, NULL, &error);
...
g_dbus_connection_unregister_subtree(conn, subtree_id);
```

| | Eldbus fallback | GDBus subtree |
|---|---|---|
| root path itself | handled | handled (`node` is `NULL`) |
| direct children (`PATH/x`) | handled | handled (`node` is `"x"`) |
| deeper paths (`PATH/x/y`) | handled | **not handled** — the caller gets `UnknownMethod` ("Object does not exist at path") |
| actual target path in the handler | `eldbus_message_path_get(msg)` | `object_path` argument of `method_call` |
| unknown children | handled | handled only with `G_DBUS_SUBTREE_FLAGS_DISPATCH_TO_UNENUMERATED_NODES` |

A subtree is exactly **one level deep**. If the old fallback served deeper paths,
this is a `MIGRATION-GAP`: register one subtree per parent level that can occur,
or register objects individually as they are created. Check which depths the
module really exposes before choosing. Paths are run-time data: if the code does
not bound the depth (for example it builds paths from client input), treat it as
deeper than one level.

## Object manager

`eldbus_service_object_manager_attach(iface)` makes Eldbus implement
`org.freedesktop.DBus.ObjectManager` for the objects below that path
(`GetManagedObjects`, `InterfacesAdded`, `InterfacesRemoved`) from its own tables.

There is no drop-in. `GDBusObjectManagerServer` provides the same D-Bus interface,
but only for objects built as `GDBusObjectSkeleton` / `GDBusInterfaceSkeleton`
(typically generated by `gdbus-codegen`), not for interfaces registered with
`g_dbus_connection_register_object`. Options:

- implement the `org.freedesktop.DBus.ObjectManager` interface yourself with
  `g_dbus_connection_register_object` (one method, two signals), reusing your
  property getters;
- or redesign the service on the skeleton model.

Flag it as a `MIGRATION-GAP` and report it; do not silently drop the interface.

## Generated code

Sources produced by `eldbus-codegen` (client wrappers taking an `Eldbus_Proxy *`)
cannot be regenerated for GDBus by the same tool. `gdbus-codegen` exists, but it
generates GObject proxy/skeleton classes with a different calling convention.
Either hand-convert the generated wrappers with the tables in
[method-calls.md](method-calls.md) (keeps call sites stable), or adopt
`gdbus-codegen` output and update every call site. Do not edit files that the
build regenerates — change the generation step.
