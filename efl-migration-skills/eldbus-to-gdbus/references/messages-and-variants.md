# Eldbus_Message / Eldbus_Message_Iter -> GVariant

> Verified against efl 1.25.1 (`src/lib/eldbus`, Tizen fork) and GLib/GIO 2.80.5 headers (Tizen build sysroot) — provenance, not a version you must match.

Eldbus builds and reads arguments **in place inside a message** through iterators.
GDBus passes arguments as a **`GVariant` value**: you build one tuple, hand it to
the call, and get one tuple back. There is no iterator bound to a message.

## Signature strings -> format strings

A D-Bus signature such as `"si"` describes the argument list. The matching
`GVariant` is a **tuple**, so the format string gains parentheses: `"(si)"`.

| Eldbus | GVariant |
|---|---|
| `eldbus_message_arguments_append(msg, "si", str, num)` | `g_variant_new("(si)", str, num)` |
| `eldbus_message_arguments_get(msg, "si", &str, &num)` | `g_variant_get(v, "(&si)", &str, &num)` |
| no arguments (`""`) | pass `NULL` as parameters; a reply with no values is the empty tuple `"()"` (non-`NULL`, still needs `g_variant_unref`) |

### Basic types and the C type each one expects

| D-Bus | Meaning | Eldbus get takes | `g_variant_get` takes | `g_variant_new` takes |
|---|---|---|---|---|
| `y` | byte | `uint8_t *` | `guchar *` | `guchar` (promoted to `int`) |
| `b` | boolean | **`Eina_Bool *` (1 byte)** | **`gboolean *` (4 bytes)** | `gboolean` |
| `n` / `q` | int16 / uint16 | `int16_t *` / `uint16_t *` | `gint16 *` / `guint16 *` | promoted to `int` |
| `i` / `u` | int32 / uint32 | `int32_t *` / `uint32_t *` | `gint32 *` / `guint32 *` | `gint32` / `guint32` |
| `x` / `t` | int64 / uint64 | `int64_t *` / `uint64_t *` | `gint64 *` / `guint64 *` | `gint64` / `guint64` — **cast literals**, a plain `int` here is undefined behavior |
| `d` | double | `double *` | `gdouble *` | `gdouble` |
| `s` / `o` / `g` | string / object path / signature | `const char **` — borrowed from the message | `"s"`: `gchar **` — **newly allocated, `g_free` it**; `"&s"`: `const gchar **` — borrowed from the variant | `const gchar *` (copied) |
| `h` | file descriptor | `int *` — a real fd | `gint32 *` — an **index** into a `GUnixFDList` | index — see "File descriptors" |
| `v` | variant | `Eldbus_Message_Iter **` | `GVariant **` — a new reference, `g_variant_unref` it | `GVariant *` |

Two rows cause most post-migration bugs:

- **`b`**: `g_variant_get(v, "(b)", &flag)` writes 4 bytes. If `flag` is a `bool`
  or an `Eina_Bool`, the 3 bytes after it are overwritten. Read into a local
  `gboolean` and assign.
- **`s`**: use `"&s"` to keep Eldbus's borrowed-pointer behavior. The pointer is
  valid as long as the `GVariant` it came from is alive — copy the string before
  `g_variant_unref` if it must outlive the reply. For a single string value,
  `g_variant_get_string(v, NULL)` borrows and `g_variant_dup_string(v, NULL)`
  returns a copy to `g_free`.

```c
/* Eldbus */
const char *name; Eina_Bool enabled; int count;
if (!eldbus_message_arguments_get(msg, "sbi", &name, &enabled, &count)) return;

/* GDBus */
const gchar *name; gboolean enabled; gint32 count;
if (!g_variant_is_of_type(v, G_VARIANT_TYPE("(sbi)"))) return;
g_variant_get(v, "(&sbi)", &name, &enabled, &count);
obj->enabled = enabled;                 /* narrow explicitly */
```

### Type checking is now your job

`eldbus_message_arguments_get` returns `EINA_FALSE` when the message does not match
the signature. `g_variant_get` returns `void`: on a mismatch it logs a critical and
leaves the outputs **untouched** (uninitialized). Guard every unpack of data that
comes from another process, in one of these ways:

- pass the expected `reply_type` to the call
  (`g_dbus_connection_call(..., G_VARIANT_TYPE("(si)"), ...)`): a reply of another
  type is turned into an error by GDBus and never reaches your unpack;
- or check first: `g_variant_is_of_type(v, G_VARIANT_TYPE("(si)"))`.

Signal parameters and method-call parameters on a registered interface are
validated differently: method-call parameters are guaranteed to match the
interface description (GDBus rejects other calls itself); **signal parameters are
not checked** — always test them.

## Reading containers

Eldbus hands you a sub-iterator and you step through it. With `GVariant` you
either iterate with a `GVariantIter` or index children.

| Eldbus | GVariant |
|---|---|
| `eldbus_message_iter_get(msg)` | the body `GVariant` itself |
| `eldbus_message_arguments_get(msg, "as", &array)` | `GVariantIter *it; g_variant_get(v, "(as)", &it);` … `g_variant_iter_free(it);` |
| `while (eldbus_message_iter_get_and_next(array, 's', &str))` | `while (g_variant_iter_loop(it, "&s", &str))` |
| struct element: `eldbus_message_iter_get_and_next(array, 'r', &st)` + `eldbus_message_iter_arguments_get(st, "si", &s, &i)` | `while (g_variant_iter_loop(it, "(&si)", &s, &i))` |
| dict entry: `eldbus_message_iter_get_and_next(array, 'e', &entry)` + `eldbus_message_iter_arguments_get(entry, "sv", &key, &var)` | `while (g_variant_iter_loop(it, "{&sv}", &key, &value))` |
| `eldbus_message_iter_dict_iterate(dict, "sv", cb, data)` | the `{&sv}` loop above, calling the body inline |
| variant content: `eldbus_message_iter_arguments_get(var, "u", &n)` | `g_variant_get(value, "u", &n)` after `g_variant_is_of_type(value, G_VARIANT_TYPE_UINT32)` |
| `eldbus_message_iter_signature_get(iter)` (malloc'ed, caller frees) | `g_variant_get_type_string(v)` (borrowed) |
| `eldbus_message_iter_next(iter)` | `g_variant_iter_next_value(it)` (returns the child, `g_variant_unref` it) |
| `eldbus_message_iter_fixed_array_get(iter, 'y', &ptr, &n)` | `gsize n; const guint8 *ptr = g_variant_get_fixed_array(child, &n, sizeof(guint8));` |
| look up one key in an `a{sv}` | `g_variant_lookup(dict, "Key", "u", &n)` |
| `eldbus_message_signature_get(msg)` → `"si"` | `g_variant_get_type_string(v)` → `"(si)"` — **includes the parentheses** |

```c
/* Eldbus: reply signature a{sv} */
Eldbus_Message_Iter *array, *entry, *var;
const char *key;
if (!eldbus_message_arguments_get(msg, "a{sv}", &array)) return;
while (eldbus_message_iter_get_and_next(array, 'e', &entry)) {
    eldbus_message_iter_arguments_get(entry, "sv", &key, &var);
    handle(key, var);
}

/* GDBus */
GVariantIter *it;
const gchar *key;
GVariant *value;
g_variant_get(v, "(a{sv})", &it);
while (g_variant_iter_loop(it, "{&sv}", &key, &value))
    handle(key, value);              /* key and value are valid for this iteration only */
g_variant_iter_free(it);
```

`g_variant_iter_loop` frees the previous iteration's items for you. If you `break`
out of the loop early, the items of the current iteration that are owned (a
`GVariant *` from `v` or `@`, a string from plain `s`) are yours to release.
Borrowed items (`&s`) need nothing.

Index-style access when no loop is needed:

| Need | GVariant |
|---|---|
| number of elements | `g_variant_n_children(v)` |
| n-th element as a new reference | `g_variant_get_child_value(v, n)` |
| n-th element unpacked | `g_variant_get_child(v, n, "&s", &str)` |
| unwrap a variant | `g_variant_get_variant(v)` |

## Building containers

| Eldbus | GVariant |
|---|---|
| `eldbus_message_iter_get(msg)` then appending | build values first, then one `g_variant_new("(...)", ...)` |
| `eldbus_message_iter_container_new(iter, 'a', "s")` | `GVariantBuilder b; g_variant_builder_init(&b, G_VARIANT_TYPE("as"));` |
| `eldbus_message_iter_basic_append(sub, 's', str)` | `g_variant_builder_add(&b, "s", str);` |
| `eldbus_message_iter_arguments_append(sub, "si", str, num)` (struct fields) | `g_variant_builder_add(&b, "(si)", str, num);` |
| nested container inside an open one | `g_variant_builder_open(&b, G_VARIANT_TYPE("a{sv}"))` … `g_variant_builder_close(&b)` |
| `eldbus_message_iter_container_close(iter, sub)` | pass `&b` for the matching `a…` conversion: `g_variant_new("(as)", &b)` — this ends the builder |
| variant: `eldbus_message_iter_container_new(iter, 'v', "u")` + append + close | `g_variant_new("v", g_variant_new_uint32(n))` or `g_variant_new_variant(child)` |
| `eldbus_message_iter_fixed_array_append(iter, 'y', data, n)` | `g_variant_new_fixed_array(G_VARIANT_TYPE_BYTE, data, n, sizeof(guint8))` |
| string array from a `char **` | `g_variant_new_strv(strv, -1)` |
| argument list assembled at run time (children in a C array) | `g_variant_new_tuple(children, n)` — floating children are consumed |
| variadic wrapper forwarding `(fmt, ...)` | `g_variant_new_va(fmt, NULL, &ap)` — `fmt` must be one complete type, so `"(si)"`, not `"si"`; see [method-calls.md](method-calls.md#call-then-spin-the-loop-until-the-reply) |

A project function that appended into an `Eldbus_Message_Iter *` now takes a
`GVariantBuilder *`; who opens the container becomes part of its contract. See
[service.md](service.md#eldbus-types-in-your-own-apis).

```c
/* Eldbus: method taking (s a{sv}) */
Eldbus_Message *msg = eldbus_proxy_method_call_new(proxy, "Configure");
Eldbus_Message_Iter *iter = eldbus_message_iter_get(msg), *dict, *entry, *var;
eldbus_message_iter_arguments_append(iter, "sa{sv}", name, &dict);
eldbus_message_iter_arguments_append(dict, "{sv}", &entry);
eldbus_message_iter_basic_append(entry, 's', "Timeout");
var = eldbus_message_iter_container_new(entry, 'v', "u");
eldbus_message_iter_basic_append(var, 'u', timeout);
eldbus_message_iter_container_close(entry, var);
eldbus_message_iter_container_close(dict, entry);
eldbus_message_iter_container_close(iter, dict);

/* GDBus */
GVariantBuilder opts;
g_variant_builder_init(&opts, G_VARIANT_TYPE("a{sv}"));
g_variant_builder_add(&opts, "{sv}", "Timeout", g_variant_new_uint32(timeout));
GVariant *params = g_variant_new("(sa{sv})", name, &opts);
```

A `GVariantBuilder` that is initialized but never handed to `g_variant_new` /
`g_variant_builder_end` leaks: on an early-return path call
`g_variant_builder_clear(&b)`.

## Ownership of GVariant values

- `g_variant_new*` returns a **floating** reference. Passing it as the
  `parameters` of a GDBus call, to `g_dbus_connection_emit_signal`, or to
  `g_dbus_method_invocation_return_value` **consumes** it — do not unref it
  afterwards, and do not pass the same floating value twice.
- A `GVariant *` you **receive** (a call result, a `"v"` unpack,
  `g_variant_get_child_value`) is a full reference you must `g_variant_unref`.
- The `parameters` argument of a signal callback or method handler is **borrowed**
  for the duration of the callback. `g_variant_ref` it to keep it.
- To keep a floating value yourself, take it with `g_variant_ref_sink`.

## File descriptors (`h`)

Eldbus puts the fd number in the message and gives you a usable fd when reading.
GDBus carries fds **beside** the variant in a `GUnixFDList`; the `h` value is an
index into that list. Needs `<gio/gunixfdlist.h>` (pkg-config `gio-unix-2.0`).

```c
/* send */
GUnixFDList *fds = g_unix_fd_list_new();
gint idx = g_unix_fd_list_append(fds, fd, &error);       /* dups fd; you still own the original */
g_dbus_connection_call_with_unix_fd_list(conn, bus, path, iface, "Take",
    g_variant_new("(h)", idx), NULL, G_DBUS_CALL_FLAGS_NONE, -1,
    fds, cancellable, on_done, data);
g_object_unref(fds);

/* receive, inside a method handler */
GUnixFDList *in = g_dbus_message_get_unix_fd_list(g_dbus_method_invocation_get_message(invocation));
gint32 idx;
g_variant_get(parameters, "(h)", &idx);
int fd = g_unix_fd_list_get(in, idx, &error);            /* a new fd you must close() */
```

A reply carrying fds is read with `g_dbus_connection_call_with_unix_fd_list_finish`
(it returns the list through an out-parameter) and sent with
`g_dbus_method_invocation_return_value_with_unix_fd_list`.

## Message-level API (only when the code really handles messages)

Prefer the value-level calls in [method-calls.md](method-calls.md). If the code
stores, forwards or inspects whole messages, the direct counterparts are:

| Eldbus | GDBus | Notes |
|---|---|---|
| `Eldbus_Message *` | `GDBusMessage *` | a `GObject` |
| `eldbus_message_ref(msg)` / `eldbus_message_unref(msg)` | `g_object_ref(msg)` / `g_object_unref(msg)` | |
| `eldbus_message_method_call_new(dest, path, iface, method)` | `g_dbus_message_new_method_call(dest, path, iface, method)` | |
| `eldbus_message_signal_new(path, iface, name)` | `g_dbus_message_new_signal(path, iface, name)` | |
| `eldbus_message_method_return_new(msg)` | `g_dbus_message_new_method_reply(msg)` | |
| `eldbus_message_error_new(msg, name, text)` | `g_dbus_message_new_method_error_literal(msg, name, text)` | |
| `eldbus_message_arguments_append(msg, "si", s, i)` | `g_dbus_message_set_body(msg, g_variant_new("(si)", s, i))` | the whole body is set once |
| `eldbus_message_arguments_get(msg, ...)` | `GVariant *body = g_dbus_message_get_body(msg);` then unpack | borrowed; `NULL` when the message has no arguments |
| `eldbus_message_error_get(msg, &name, &text)` | `g_dbus_message_get_message_type(msg) == G_DBUS_MESSAGE_TYPE_ERROR`, then `g_dbus_message_get_error_name(msg)`; or `g_dbus_message_to_gerror(msg, &error)` | |
| `eldbus_message_path_get` / `_interface_get` / `_member_get` / `_destination_get` / `_sender_get` | `g_dbus_message_get_path` / `_get_interface` / `_get_member` / `_get_destination` / `_get_sender` | |
| `eldbus_message_signature_get(msg)` | `g_dbus_message_get_signature(msg)` | no parentheses, as in Eldbus |
| `eldbus_connection_send(conn, msg, NULL, NULL, -1)` | `g_dbus_connection_send_message(conn, msg, G_DBUS_SEND_MESSAGE_FLAGS_NONE, NULL, &error)` then `g_object_unref(msg)` | Eldbus **consumes** the message; GDBus does not |
| `eldbus_connection_send(conn, msg, cb, data, timeout)` | `g_dbus_connection_send_message_with_reply(conn, msg, G_DBUS_SEND_MESSAGE_FLAGS_NONE, timeout, NULL, cancellable, cb, data)` + `g_dbus_connection_send_message_with_reply_finish` | an error **reply** comes back as a message, not as a `GError` — convert with `g_dbus_message_to_gerror` |

## Eina_Value bridges

`eldbus_message_to_eina_value`, `eldbus_message_from_eina_value` and
`eldbus_message_iter_struct_like_to_eina_value` convert between messages and
`Eina_Value`. There is nothing to convert to: the `GVariant` is the value. Code
that consumed the `Eina_Value` must be rewritten to read the `GVariant` directly.
