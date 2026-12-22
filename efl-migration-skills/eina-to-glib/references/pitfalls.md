# Pitfalls: where Eina -> GLib is not a rename

> Verified against efl 1.25.1 (`src/lib/eina`, Tizen fork) and GLib 2.80.5 (Tizen build sysroot) — provenance, not a version you must match.

Every item here compiles cleanly when done wrong. They are ordered by how often
they bite.

## 1. `Eina_Bool` is 1 byte, `gboolean` is 4

`Eina_Bool` is `unsigned char`. `gboolean` is `int`. Replacing one with the other:

- changes struct size and field offsets (and any public ABI carrying them);
- breaks out-parameters: a callee writing a 4-byte `gboolean` through a pointer to
  a 1-byte field overwrites its neighbors;
- makes a function-pointer cast undefined: a function returning `Eina_Bool` must
  not be called through a `GSourceFunc` / `GHRFunc` pointer.

Use C99 `bool` (also 1 byte) for truth values in the project's own types and
signatures (but see the next subsection for flag fields). Use
`gboolean` only in functions whose type GLib dictates, and change the **function
signature**, not just the cast:

```c
// wrong: cast hides a return-type mismatch
g_hash_table_foreach_remove(h, (GHRFunc)_match_cb /* returns Eina_Bool */, data);

// right
static gboolean _match_cb(gpointer key, gpointer value, gpointer user_data) { ...; return TRUE; }
```

### `bool` holds only 0 and 1

`Eina_Bool` is an integer, so EFL code sometimes keeps flag bits or a counter in
it. `bool` converts every non-zero value to 1, so the conversion compiles and
silently changes the result:

```c
// before: Eina_Bool recognized;  recognized |= TYPE_PINCH /* 32 */;
//         if (recognized & TYPE_PINCH)  -> true (value 32)

// wrong: bool recognized;  recognized |= TYPE_PINCH;   -> value 1
//        if (recognized & TYPE_PINCH)                  -> false

// right: same width, same values
unsigned char recognized;                 // or uint8_t, or the project's flags type
recognized |= TYPE_PINCH;
if (recognized & TYPE_PINCH) ...
```

Real case: e-mod-tizen-gesture turned `Eina_Bool recognized_gesture` (OR-ed with
`E_GESTURE_TYPE_*` bits) into `bool`, and a follow-up commit had to change it to
`unsigned int`. The same happens with `x++` (stays 1), `x = flags & MASK` (stores 1,
not the bit) and `x == 2`.

Find these before converting. For every former `Eina_Bool` field or variable, look
for compound/bitwise/shift/increment operators and for comparisons with anything
other than 0/1 (run on the unconverted tree; review each hit — a reused local
name, or `&name` passed as an out-parameter, can match too; the second and later
names of `Eina_Bool a, b;` are not collected, so check multi-name declarations by
hand):

```sh
grep -rhoE 'Eina_Bool[ *]+[A-Za-z_][A-Za-z0-9_]* *[;=:,)]' src/ \
  | sed -E 's/Eina_Bool[ *]+([A-Za-z_][A-Za-z0-9_]*).*/\1/' | sort -u > bool_names
for N in $(cat bool_names); do
  grep -rnwE "$N" src/ \
  | grep -E "\b$N\b *([|&^+-]=|<<|>>|\+\+|--|[&|^] *[^&|= ])|(\+\+|--|[^&|][&|^]) *([A-Za-z_][A-Za-z0-9_]*(\.|->))*$N\b|\b$N\b *= *[^=;]*([^&|][&|^][^&|=]|<<|>>)|\b$N\b *[=!]= *[^=]" \
  | grep -vE "\b$N\b *[=!]= *(EINA_TRUE|EINA_FALSE|0|1)\b"
done
```

Every confirmed hit keeps `unsigned char` (or a wider flags type). Bit-fields:
`bool x : 1` and `unsigned int x : 1` are safe; `gboolean x : 1` is a signed
bit-field under GCC, so `TRUE` reads back as -1. An `Eina_Bool x : 1` assigned `2`
stored 0, while `bool x : 1` stores 1 — if the code makes such an assignment,
report it rather than silently changing the result.

## 2. Hash keys: Eina copies them and takes their address; GLib does neither

```c
// Eina: key string is copied into the entry
eina_hash_add(names, buf, obj);            // buf may be a stack buffer

// wrong: GLib stores the pointer; buf goes out of scope -> dangling key
g_hash_table_insert(names, buf, obj);

// right: table created with g_hash_table_new_full(g_str_hash, g_str_equal, g_free, ...)
g_hash_table_insert(names, g_strdup(buf), obj);
```

```c
// Eina pointer / int32 tables: pass the ADDRESS of the key
eina_hash_add(by_ptr, &surface, obj);
obj = eina_hash_find(by_id, &id);

// wrong: hashes the address of a local variable
g_hash_table_insert(by_ptr, &surface, obj);

// right: g_direct_hash tables take the value itself
g_hash_table_insert(by_ptr, surface, obj);
obj = g_hash_table_lookup(by_id, GINT_TO_POINTER(id));
```

A 64-bit key (`eina_hash_int64_new`) cannot go through `GINT_TO_POINTER` on a
32-bit target (armv7l): use `g_int64_hash` / `g_int64_equal` with heap-allocated
keys. Full table: [containers.md](containers.md#constructors-and-key-conventions).

## 3. Inserting an existing key frees the old value in GLib

`eina_hash_add` on an existing key stores a second entry and frees nothing.
`eina_hash_set` replaces and **returns** the old value without calling the free
callback. `g_hash_table_insert` replaces and **calls the value destroy function**
on the old value (and frees the *new* key, keeping the old one).

Code like this double-frees after a naive conversion:

```c
old = eina_hash_set(hash, key, new_obj);
if (old) obj_free(old);                    // caller frees the returned value
```

Either drop the manual free and let the table's destroy function do it, or steal
the old entry first (`g_hash_table_steal_extended`) — see
[containers.md](containers.md#operations). Decide per table, not per call.

## 4. `GList` append, length and last are O(n)

`Eina_List` caches tail and count. A loop that was linear becomes quadratic:

```c
// O(n) with Eina, O(n^2) with GList
for (i = 0; i < n; i++) list = g_list_append(list, item[i]);
if (g_list_length(list) > 0) ...           // walks the whole list just to test emptiness
```

- Build with `g_list_prepend` then `g_list_reverse` once, or use a `GQueue`.
- Test emptiness with `list != NULL`, never with `g_list_length`.
- Do not call `g_list_length` / `g_list_last` in a loop condition.

## 5. Stale list nodes are freed immediately now

Eina frees list nodes through a deferred free queue and (in the Tizen build) tags
each node with a magic number. Touching a just-removed node therefore usually
read still-valid memory or produced a "magic check failed" log line. `GList`
nodes are freed immediately, so the same code now reads freed memory. That may
crash, or it may silently produce a wrong list (a test loop on GLib 2.72 removed 1
element instead of 5 without crashing):

```c
// survived on Eina by luck; reads freed memory on GLib
EINA_LIST_FOREACH(list, l, data)
    if (dead(data)) list = eina_list_remove_list(list, l);   // then reads l->next
```

Convert every loop that removes while iterating to the saved-next form
([containers.md](containers.md#loop-macros)). The same applies to code that keeps
an `Eina_List *` node pointer across a call that may remove it. Expect latent
lifetime bugs to surface during testing; that is the conversion revealing them,
not causing them.

## 6. `EINA_LIST_FREE` nulled the variable; `g_list_free*` does not

After `EINA_LIST_FREE(obj->items, it) free(it);` the field is `NULL`. After
`g_list_free_full(obj->items, free);` it still points at freed nodes. Assign
`NULL`, or use `g_clear_list(&obj->items, free)` (since 2.64). The same goes for
`list = eina_list_free(list);` (Eina returns `NULL`; `g_list_free` returns `void`).

## 7. Stringshare pointer comparisons

Stringshares with equal contents are the same pointer, so EFL-style code compares
them with `==` and uses them as pointer-keyed hash keys. After switching to
`g_strdup`, those comparisons silently become "never equal".

```sh
# find candidates: comparisons involving fields that used to be Eina_Stringshare
grep -nE '(==|!=)' file.c | grep -E '<the stringshare field names>'
```

Either rewrite each comparison with `g_strcmp0`, or keep pointer identity by using
interned `GRefString` — see
[strings.md](strings.md#eina_stringshare-choose-a-strategy-first). Never combine
`g_intern_string` with unbounded input: interned strings are never freed.

## 8. Allocator pairing and out-of-memory behavior

- Free GLib-allocated memory (`g_strdup`, `g_string_free(..., FALSE)`,
  `g_strsplit`, `g_new`) with `g_free` / `g_strfreev`, and libc-allocated memory
  with `free`. They are the same allocator in current GLib, but mixing them hides
  ownership and breaks under allocator-instrumented builds.
- When an owned string crosses a **public API** documented as "free with
  `free()`", keep returning libc memory there (`strdup`), or the contract changes.
- GLib allocation **aborts** on out-of-memory; Eina returned `NULL`/`EINA_FALSE`.
  Error branches such as `if (!eina_list_append(...))` or
  `if (!eina_strbuf_append(...))` become dead code — delete them rather than
  translating them.

## 9. Argument-order and unit changes

| Call | Difference |
|---|---|
| `eina_strbuf_insert(buf, str, pos)` -> `g_string_insert(buf, pos, str)` | position moves forward |
| `eina_strbuf_remove(buf, start, end)` -> `g_string_erase(buf, start, len)` | end offset becomes a length |
| `eina_strbuf_replace(buf, a, b, n)` vs `g_string_replace(buf, a, b, limit)` | n-th occurrence vs maximum count |
| `eina_list_sorted_insert(list, cmp, data)` -> `g_list_insert_sorted(list, data, cmp)` | swapped |
| `eina_str_convert(from, to, text)` -> `g_convert(text, -1, to, from, ...)` | `to` before `from` |
| `eina_condition_timedwait(&c, 0.5)` -> `g_cond_wait_until(&c, &m, end_time)` | relative seconds vs absolute monotonic microseconds |
| `eina_list_data_find(list, d)` -> `g_list_find(list, d)` | returns data vs returns node |
| `Eina_Compare_Cb` returns 0 for equal; `GEqualFunc` returns `TRUE` for equal | inverted sense when writing a custom hash |

## 10. `eina_str_split` results are freed differently

`eina_str_split` returns one array plus one string block: `free(arr[0]); free(arr);`.
`g_strsplit` returns individually allocated strings: `g_strfreev(arr)`. Leaving the
old free sequence in place leaks every token after the first.

An empty input string differs too: `eina_str_split("", ...)` returns one empty
token, `g_strsplit("", ...)` returns an empty vector (`arr[0] == NULL`). Check
callers that read `arr[0]` unconditionally.

## 11. Checks and logs that go quiet

- `g_return_if_fail` / `g_return_val_if_fail` vanish under `G_DISABLE_CHECKS` and
  log to stderr, which a Tizen target normally discards. A guard that the code
  depends on must be an explicit `if`.
- `g_debug` / `g_info` print nothing unless `G_MESSAGES_DEBUG` is set.
- Never map an Eina log level to `g_error` — it aborts.

Details: [types-and-macros.md](types-and-macros.md#safety-checks).

## 12. Embedded-link queues must not be "cleared"

With the intrusive pattern (`GList link` inside the element,
`g_queue_push_tail_link`), `g_queue_clear`, `g_queue_delete_link` and
`g_list_free` free memory that belongs to your struct. Use `g_queue_unlink` and
free the element.

## 13. Worker threads now receive process signals

`eina_thread_create` blocked the common process signals in the new thread;
`g_thread_new` does not. See
[threads-and-system.md](threads-and-system.md#threads) for the mask to restore.

## 14. Invalid UTF-8

Eina's UTF-8 decoder tolerates malformed input. `g_utf8_get_char`,
`g_utf8_next_char` and `g_utf8_to_ucs4_fast` assume valid UTF-8 and can read past
the buffer otherwise. Validate external text first
([strings.md](strings.md#unicode-eina_unicode)).

## 15. Eina types at an EFL boundary must stay

An `Eina_List *` returned by `ecore_*` / `evas_*` / `elm_*`, or an `Eina_Bool`
callback registered with one of them, is that library's contract. The same holds
for Eet data descriptors (with the default descriptor class, list members are
built with `eina_list_append`, hash members are `Eina_Hash`, and string members
are allocated with `eina_stringshare_add`) and for the API of a host
application the code plugs into (e.g. an Enlightenment module's `e_*` calls) —
if the host offers GList variants, use those. Do not convert those sites; do not
hand a `GList *` to an API that expects an `Eina_List *`. If such calls remain,
`libeina` remains too, and the result is a partial migration — see
[build-and-packaging.md](build-and-packaging.md#decide-first-can-libeina-actually-leave-the-binary).

## 16. Symbols that do not exist

Names that look plausible but are **not** in GLib — do not write them:

| Tempting name | Reality |
|---|---|
| `g_list_count`, `g_list_size` | `g_list_length` |
| `g_list_remove_list`, `g_list_remove_node` | `g_list_delete_link` (frees) / `g_list_remove_link` (unlinks only) |
| `g_list_data_find` | `g_list_find` |
| `g_hash_table_find_by_key`, `g_hash_table_get` | `g_hash_table_lookup` |
| `g_hash_table_del`, `g_hash_table_delete` | `g_hash_table_remove` |
| `g_hash_table_count`, `g_hash_table_length` | `g_hash_table_size` |
| `g_string_steal` | `g_string_free_and_steal` or `g_string_free(s, FALSE)` |
| `g_string_remove` | `g_string_erase` |
| `g_string_trim` | none — `g_strstrip` on `s->str`, then `g_string_set_size` |
| `g_stringshare_*`, `g_string_share_*` | none — see the three strategies in strings.md |
| `g_ptr_array_push`, `g_ptr_array_pop`, `g_ptr_array_count` | `g_ptr_array_add`, `g_ptr_array_steal_index`, `->len` |
| `g_array_push`, `g_array_nth` | `g_array_append_val`, `g_array_index` |
| `g_spinlock_*`, `g_semaphore_*`, `g_barrier_*` | none — `GMutex`, POSIX `sem_t`, `pthread_barrier_t` |
| `g_thread_cancel`, `g_thread_set_name` | none |
| `g_rectangle_*`, `g_rect_*` | none — see no-glib-equivalent.md |
| `g_main_loop_is`, `g_main_thread_is` | none — compare `g_thread_self()` with a saved `GThread *` |

A file that is not compiled hides these names from the build. Grep every edited
file for them as well (see Step 9 in SKILL.md).

## 17. A list node passed where the data is expected

Eina has separate calls for data and for nodes: `eina_list_remove(list, data)` and
`eina_list_remove_list(list, node)`. GLib keeps the split, but both arguments are
pointers, so mixing them up compiles:

| Takes the element **data** | Takes the **node** (`GList *`) |
|---|---|
| `g_list_remove`, `g_list_remove_all`, `g_list_find`, `g_list_index` | `g_list_delete_link` (unlinks and frees the node), `g_list_remove_link` (unlinks only), `g_list_free_1` |

`g_list_remove(list, node)` compares each element's `data` with `node`, finds no
match and returns the list unchanged. If the code then frees the node or its
data, the list keeps a dangling link and the next walk reads freed memory.

```c
// wrong: item is a GList * node (real case, starter status.c)
list = g_list_remove(list, item);      // removes nothing
free(info);
g_list_free_1(item);                   // node still linked

// right: node API for a node
list = g_list_delete_link(list, item);
free(info);

// or data API for the data (the original was eina_list_remove(list, info))
list = g_list_remove(list, info);
free(info);
```
