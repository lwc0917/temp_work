# Eina containers -> GLib containers

> Verified against efl 1.25.1 (`src/lib/eina`, Tizen fork) and GLib 2.80.5 (Tizen build sysroot) — provenance, not a version you must match. GLib symbols newer than 2.58 carry a "since" note.

## Pick the replacement by how the container is used

`Eina_List` is not the same data structure as `GList`: every Eina list shares an
accounting block that caches the **tail and the count**, so append, last and count
are O(1). `GList` has neither. Choose per call pattern, not per type name.

| Eina container | How the code uses it | GLib replacement |
|---|---|---|
| `Eina_List` | short list; prepend, iterate, remove | `GList` |
| `Eina_List` | appends in a loop, or reads count / last often | `GQueue` (O(1) tail and length) |
| `Eina_List` | random access by index (`eina_list_nth`) | `GPtrArray` |
| `Eina_Inlist` / `Eina_Clist` (intrusive) | node embedded in the element struct | `GQueue` + an embedded `GList` link, or a plain `GList` of pointers |
| `Eina_Array` | growable pointer vector | `GPtrArray` |
| `Eina_Inarray` | growable vector of structs by value | `GArray` |
| `Eina_Hash` | key/value map | `GHashTable` |
| `Eina_Rbtree` | ordered lookup | `GTree` (keyed) — the inline-node API has no equivalent |
| `Eina_Iterator` / `Eina_Accessor` | generic walk over any container | none — write the loop for the concrete container |
| `Eina_Matrixsparse`, `Eina_QuadTree` | sparse grid / spatial index | none — see [no-glib-equivalent.md](no-glib-equivalent.md) |

Cost comparison that drives the choice:

| Operation | `Eina_List` | `GList` | `GQueue` | `GPtrArray` |
|---|---|---|---|---|
| append | O(1) | **O(n)** | O(1) | O(1) amortized |
| prepend | O(1) | O(1) | O(1) | O(n) |
| count | O(1) | **O(n)** | O(1) | O(1) |
| last | O(1) | **O(n)** | O(1) | O(1) |
| nth | O(n) | O(n) | O(n) | O(1) |

## Eina_List -> GList

All `GList` functions that can change the head return the new head, the same
convention as Eina. Element data is never freed by either library unless you ask.

| Eina | GList | Notes |
|---|---|---|
| `eina_list_append(list, data)` | `g_list_append(list, data)` | O(n) in GLib. In a build loop use `g_list_prepend` + one `g_list_reverse`, or a `GQueue`. |
| `eina_list_prepend(list, data)` | `g_list_prepend(list, data)` | |
| `eina_list_append_relative(list, data, relative)` | `GList *rel = g_list_find(list, relative); list = g_list_insert_before(list, rel ? rel->next : NULL, data);` | not found -> appended at the end in both |
| `eina_list_append_relative_list(list, data, node)` | `g_list_insert_before(list, node ? node->next : NULL, data)` | |
| `eina_list_prepend_relative(list, data, relative)` | `GList *rel = g_list_find(list, relative); list = rel ? g_list_insert_before(list, rel, data) : g_list_prepend(list, data);` | not found -> Eina **prepends**; `g_list_insert_before(list, NULL, data)` would append |
| `eina_list_prepend_relative_list(list, data, node)` | `g_list_insert_before(list, node, data)` | `node == NULL` appends in GLib |
| `eina_list_sorted_insert(list, cmp, data)` | `g_list_insert_sorted(list, data, cmp)` | argument order differs |
| `eina_list_remove(list, data)` | `g_list_remove(list, data)` | both remove the first match. Takes the **data**; passing a `GList *` node removes nothing ([pitfalls.md](pitfalls.md#17-a-list-node-passed-where-the-data-is-expected)) |
| `eina_list_remove_list(list, node)` | `g_list_delete_link(list, node)` | takes the **node**; unlinks **and** frees it |
| `eina_list_promote_list(list, node)` | `list = g_list_remove_link(list, node); list = g_list_concat(node, list);` | move node to head |
| `eina_list_demote_list(list, node)` | `list = g_list_remove_link(list, node); list = g_list_concat(list, node);` | move node to tail |
| `eina_list_data_find(list, data)` | `g_list_find(list, data) != NULL` | Eina returns the **data**, GLib returns the **node** |
| `eina_list_data_find_list(list, data)` | `g_list_find(list, data)` | |
| `eina_list_data_idx(list, data)` | `g_list_index(list, data)` | -1 when absent |
| `eina_list_move(&to, &from, data)` | `from = g_list_remove(from, data); to = g_list_append(to, data);` | |
| `eina_list_move_list(&to, &from, node)` | `from = g_list_remove_link(from, node); to = g_list_concat(to, node);` | |
| `eina_list_free(list)` | `g_list_free(list)` | Eina returns `NULL` (`list = eina_list_free(list);`); GLib returns `void` — assign `NULL` yourself, or `g_clear_list(&list, NULL)` (since 2.64) |
| `eina_list_nth(list, n)` | `g_list_nth_data(list, n)` | |
| `eina_list_nth_list(list, n)` | `g_list_nth(list, n)` | |
| `eina_list_count(list)` | `g_list_length(list)` | O(n) in GLib |
| `eina_list_last(list)` | `g_list_last(list)` | O(n) in GLib |
| `eina_list_last_data_get(list)` | `GList *t = g_list_last(list); t ? t->data : NULL` | |
| `eina_list_next(l)` / `eina_list_prev(l)` | `l->next` / `l->prev` | the Eina inlines are NULL-safe; guard if `l` can be `NULL` (or use `g_list_next(l)` / `g_list_previous(l)`, which are) |
| `eina_list_data_get(l)` | `l->data` | Eina is NULL-safe; guard if `l` can be `NULL` |
| `eina_list_data_set(l, data)` | `l->data = data` | |
| `eina_list_reverse(list)` | `g_list_reverse(list)` | |
| `eina_list_clone(list)` | `g_list_copy(list)` | shallow in both |
| `eina_list_reverse_clone(list)` | `g_list_reverse(g_list_copy(list))` | |
| `eina_list_sort(list, limit, cmp)` | `g_list_sort(list, cmp)` | GLib has no `limit`; every caller that passes `0` or the full count maps directly |
| `eina_list_merge(left, right)` | `g_list_concat(left, right)` | |
| `eina_list_sorted_merge(left, right, cmp)` | `g_list_sort(g_list_concat(left, right), cmp)` | |
| `eina_list_search_unsorted(list, cmp, data)` | `GList *n = g_list_find_custom(list, data, cmp); n ? n->data : NULL` | |
| `eina_list_search_unsorted_list(list, cmp, data)` | `g_list_find_custom(list, data, cmp)` | |
| `eina_list_search_sorted(list, cmp, data)` / `_sorted_list` / `_sorted_near_list` | `g_list_find_custom(list, data, cmp)` (linear) | no binary search on `GList`; if the search is hot, move to a sorted `GPtrArray`/`GArray` and `g_array_binary_search` (since 2.62) |
| `eina_list_split_list`, `eina_list_shuffle` | hand-written | no equivalent |
| `eina_list_iterator_new(list)` / `eina_list_accessor_new(list)` | plain loop | see "Iterators" below |

### Loop macros

```c
// EINA_LIST_FOREACH(list, l, data) { ... }
for (GList *l = list; l != NULL; l = l->next) {
    Item *data = l->data;
    ...
}

// EINA_LIST_REVERSE_FOREACH(list, l, data) { ... }
for (GList *l = g_list_last(list); l != NULL; l = l->prev) {
    Item *data = l->data;
    ...
}

// EINA_LIST_FOREACH_SAFE(list, l, l_next, data) { ... may remove l ... }
for (GList *l = list, *l_next; l != NULL; l = l_next) {
    l_next = l->next;
    Item *data = l->data;
    if (should_drop(data))
        list = g_list_delete_link(list, l);
}

// EINA_LIST_FREE(list, data) item_free(data);
// -- only when item_free is `void item_free(T *)`
g_list_free_full(list, (GDestroyNotify)item_free);
list = NULL;                       // EINA_LIST_FREE left `list` NULL; GLib does not

// EINA_LIST_FREE(list, data) { more than a free }, or a free function that
// does not return void (e.g. one returning void * or bool): never cast it to
// GDestroyNotify (see pitfalls.md §1) -- use this form
while (list != NULL) {
    Item *data = list->data;
    list = g_list_delete_link(list, list);
    ...
}
```

Removing the current node inside the non-`SAFE` loop was already a bug with Eina,
but it often survived there (see
[pitfalls.md](pitfalls.md#5-stale-list-nodes-are-freed-immediately-now)). With `GList` it reads
freed memory immediately. Convert such loops to the `SAFE` form.

### Project-provided GLib helper macros

A project (or the host application it plugs into) may already ship its own
GList iteration / free / safety macros. Search the project's own headers and the
host's own public header directory (the `<host>` entry of `pkg-config --cflags <host>`,
not the GLib or EFL directories it also lists — those define GLib's own `G_HOOK_*`
and Eina's `EINA_SAFETY_ON_*`) first:

```sh
grep -rnE '#\s*define\s+(G_[A-Z_]*(LIST|HOOK)|GLIST_|[A-Z]+_SAFETY_ON_)' src/ include/ <host include dirs>
```

If they exist, prefer them over hand-written loops so the code matches its
neighbors. They are **project macros, not GLib API**: they are not in the GLib
headers, and they count as known symbols only because the project's header
defines them. Read each definition before using it — the shapes differ from
Eina's.

Example: Enlightenment's public header `e_types.h` defines:

| Macro (`e_types.h`) | What the definition does | Replaces |
|---|---|---|
| `G_LIST_FOREACH(list, item)` / `G_LIST_REVERSE_FOREACH(list, item)` | `for` over the nodes (reverse starts at `g_list_last`), `item = node->data` | `EINA_LIST_FOREACH(list, l, item)` / `EINA_LIST_REVERSE_FOREACH` |
| `G_LIST_FOREACH_SAFE(list, item)` / `G_LIST_REVERSE_FOREACH_SAFE(list, item)` | saves the next node before the body | `EINA_LIST_FOREACH_SAFE(list, l, l_next, item)` — there is **no node variable**, so remove with `list = g_list_remove(list, item)` (O(n)); `g_list_delete_link` has no node to take |
| `G_LIST_FREE(list, item)` | runs the body per element, then `g_list_free_1` on that node; `list = NULL` only after the last one | `EINA_LIST_FREE(list, item)` — while the body runs, `list` still points at nodes being freed: the body must not read `list` |
| `G_FREE_LIST(list, free_func)` | `free_func(node->data)` and `g_list_free_1` per node, then `list = NULL` | `EINA_LIST_FREE(list, d) free_func(d);` |
| `GLIST_FREE(list)` | frees the nodes only, then `list = NULL` | `list = eina_list_free(list);` |
| `G_LIST_HANDLER_APPEND(list, type, cb, data)`, `G_LIST_HANDLER_PREPEND`, `G_CLIENT_HOOK_APPEND`, other `G_*_HOOK_APPEND` | `e_*_add(type, cb, data)` (`e_event_handler_prepend` for `G_LIST_HANDLER_PREPEND`), `assert` on the handle, `g_list_append` / `g_list_prepend` of it | the Eina-list versions of those host macros |
| `E_SAFETY_ON_{NULL,TRUE,FALSE}_RETURN[_VAL]` | `g_return_if_fail` / `g_return_val_if_fail` | `EINA_SAFETY_ON_*_RETURN[_VAL]` |
| `E_SAFETY_ON_{NULL,TRUE,FALSE}_GOTO` | bare `if (G_UNLIKELY(...)) goto label` — **no log** | `EINA_SAFETY_ON_*_GOTO` |

Do not use `G_LIST_REVERSE_FREE` from the same header as a free loop: its
definition assigns `item` only after the body (the first pass sees the old
value), frees no node and leaves `list` unchanged.

When the host offers GList variants of getters that used to return an
`Eina_List *`, check each one's documentation or source: a getter may return a
copy (the caller frees the list) or the host's internal list (do not free it).

### Eina_List -> GQueue (when append / count / last are frequent)

`GQueue` wraps a `GList` and keeps `head`, `tail` and `length` (public fields).

| Eina | GQueue |
|---|---|
| `Eina_List *list = NULL;` (struct member) | `GQueue queue = G_QUEUE_INIT;` or `g_queue_init(&queue)` for an embedded member |
| `eina_list_append(list, data)` | `g_queue_push_tail(&queue, data)` |
| `eina_list_prepend(list, data)` | `g_queue_push_head(&queue, data)` |
| `eina_list_remove(list, data)` | `g_queue_remove(&queue, data)` |
| `eina_list_remove_list(list, node)` | `g_queue_delete_link(&queue, node)` |
| `eina_list_count(list)` | `g_queue_get_length(&queue)` or `queue.length` |
| `eina_list_last_data_get(list)` | `g_queue_peek_tail(&queue)` |
| `eina_list_data_get(list)` (first) | `g_queue_peek_head(&queue)` |
| `eina_list_data_find(list, data)` | `g_queue_find(&queue, data) != NULL` |
| `eina_list_free(list)` | `g_queue_clear(&queue)` |
| `EINA_LIST_FREE(list, d) free_fn(d);` | `g_queue_clear_full(&queue, (GDestroyNotify)free_fn)` (since 2.60) — only when `free_fn` returns `void`; otherwise pop and free in a `while` loop |
| `EINA_LIST_FOREACH(list, l, d)` | `for (GList *l = queue.head; l; l = l->next)` |

## Eina_Inlist / Eina_Clist (intrusive lists)

GLib has no intrusive-list type, but `GQueue` accepts caller-owned links, which
gives the same "no allocation per insert, O(1) unlink" property:

```c
// Eina
typedef struct { EINA_INLIST; int id; } Item;
Eina_Inlist *items = NULL;
items = eina_inlist_append(items, EINA_INLIST_GET(it));
items = eina_inlist_remove(items, EINA_INLIST_GET(it));
EINA_INLIST_FOREACH(items, it) { use(it); }

// GLib
typedef struct { GList link; int id; } Item;       // link embedded in the element
GQueue items = G_QUEUE_INIT;
it->link.data = it;                                 // once, when the item is created
g_queue_push_tail_link(&items, &it->link);
g_queue_unlink(&items, &it->link);                  // unlink only; never frees
for (GList *l = items.head; l != NULL; l = l->next) { Item *it = l->data; use(it); }
```

| Eina | GQueue with embedded link |
|---|---|
| `eina_inlist_append(list, EINA_INLIST_GET(it))` | `g_queue_push_tail_link(&q, &it->link)` |
| `eina_inlist_prepend(list, EINA_INLIST_GET(it))` | `g_queue_push_head_link(&q, &it->link)` |
| `eina_inlist_remove(list, EINA_INLIST_GET(it))` | `g_queue_unlink(&q, &it->link)` |
| `eina_inlist_promote(list, item)` | `g_queue_unlink(&q, &it->link); g_queue_push_head_link(&q, &it->link);` |
| `eina_inlist_demote(list, item)` | `g_queue_unlink(&q, &it->link); g_queue_push_tail_link(&q, &it->link);` |
| `eina_inlist_count(list)` | `q.length` (Eina's is O(n)) |
| `EINA_INLIST_CONTAINER_GET(ptr, Item)` | `link->data` |
| `EINA_INLIST_FOREACH_SAFE(list, l2, it)` | `for (GList *l = q.head, *n; l; l = n) { n = l->next; ... }` |
| `eina_clist_add_tail(&head, &it->entry)` / `eina_clist_remove(&it->entry)` | same `push_tail_link` / `unlink` pair |

With embedded links **never** call `g_queue_delete_link`, `g_queue_clear`,
`g_queue_free_full` or `g_list_free` on the queue — they free the link memory,
which lives inside your struct. Unlink each element, then free the element.

If intrusiveness is not needed, the simplest conversion is a `GList`/`GQueue` of
`Item *` and deleting the `EINA_INLIST` member.

## Eina_Array -> GPtrArray

| Eina | GPtrArray | Notes |
|---|---|---|
| `eina_array_new(step)` | `g_ptr_array_sized_new(step)` or `g_ptr_array_new()` | `step` was only a growth hint |
| `eina_array_push(arr, data)` | `g_ptr_array_add(arr, data)` | Eina rejects `NULL` data (returns `EINA_FALSE`); GLib stores it |
| `eina_array_pop(arr)` | `arr->len ? g_ptr_array_steal_index(arr, arr->len - 1) : NULL` | Eina returns `NULL` when empty; GLib logs a critical |
| `eina_array_data_get(arr, i)` | `g_ptr_array_index(arr, i)` | no bounds check in either |
| `eina_array_data_set(arr, i, data)` | `g_ptr_array_index(arr, i) = data` | |
| `eina_array_count(arr)` / `eina_array_count_get(arr)` | `arr->len` | |
| `eina_array_find(arr, data, &idx)` | `g_ptr_array_find(arr, data, &idx)` | |
| `eina_array_clean(arr)` / `eina_array_flush(arr)` | `g_ptr_array_set_size(arr, 0)` | |
| `eina_array_free(arr)` | `g_ptr_array_free(arr, TRUE)` or `g_ptr_array_unref(arr)` | elements are not freed unless the array was created with a free func |
| `eina_array_remove(arr, keep, gdata)` | reverse index loop + `g_ptr_array_remove_index(arr, i)` | `keep` returns true for elements to **keep** |
| `eina_array_foreach(arr, cb, fdata)` | index loop | `cb` returning false stops |
| `EINA_ARRAY_ITER_NEXT(arr, i, item, it)` | `for (guint i = 0; i < arr->len; i++) { item = g_ptr_array_index(arr, i); ... }` | |

```c
// eina_array_remove(arr, keep, gdata)
for (guint i = arr->len; i-- > 0; )
    if (!keep(g_ptr_array_index(arr, i), gdata))
        g_ptr_array_remove_index(arr, i);
```

`g_ptr_array_new_with_free_func(free_fn)` makes the array own its elements
(`set_size`, `remove_index` and `free` then call `free_fn`). Eina arrays never own
elements, so start with `g_ptr_array_new()` and add ownership deliberately.

## Eina_Inarray -> GArray

| Eina | GArray | Notes |
|---|---|---|
| `eina_inarray_new(sizeof(T), step)` | `g_array_new(FALSE, FALSE, sizeof(T))` | |
| `eina_inarray_push(arr, &v)` | `g_array_append_val(arr, v)` | macro: `v` must be a variable, not a literal. Eina returned the new index; that is `arr->len - 1` afterwards. |
| `eina_inarray_grow(arr, n)` | `guint old = arr->len; g_array_set_size(arr, old + n); T *p = &g_array_index(arr, T, old);` | |
| `eina_inarray_nth(arr, i)` | `&g_array_index(arr, T, i)` | Eina returns `NULL` out of range; GLib does not check |
| `eina_inarray_count(arr)` | `arr->len` | |
| `eina_inarray_insert_at(arr, i, &v)` | `g_array_insert_val(arr, i, v)` | |
| `eina_inarray_replace_at(arr, i, &v)` | `g_array_index(arr, T, i) = v` | |
| `eina_inarray_remove_at(arr, i)` | `g_array_remove_index(arr, i)` | |
| `eina_inarray_pop(arr)` | copy the last element, then `g_array_set_size(arr, arr->len - 1)` | |
| `eina_inarray_flush(arr)` | `g_array_set_size(arr, 0)` | |
| `eina_inarray_resize(arr, n)` | `g_array_set_size(arr, n)` | |
| `eina_inarray_sort(arr, cmp)` | `g_array_sort(arr, cmp)` | `cmp` gets pointers to elements in both |
| `eina_inarray_search_sorted(arr, &v, cmp)` | `g_array_binary_search(arr, &v, cmp, &idx)` | since 2.62; returns `gboolean`, index via out-param |
| `eina_inarray_search(arr, &v, cmp)` / `eina_inarray_remove(arr, &v)` | index loop | |
| `eina_inarray_foreach` / `eina_inarray_foreach_remove` | index loop (reverse when removing) | |
| `EINA_INARRAY_FOREACH(arr, p)` | `for (guint i = 0; i < arr->len; i++) { T *p = &g_array_index(arr, T, i); ... }` | |
| `eina_inarray_free(arr)` | `g_array_free(arr, TRUE)` or `g_array_unref(arr)` | |

Element pointers are invalidated by any growth in both libraries.

## Eina_Hash -> GHashTable

This is the conversion with the most behavioral differences. Read all four
subsections before converting a table.

### Constructors and key conventions

| Eina constructor | GLib constructor | How keys are passed |
|---|---|---|
| `eina_hash_string_superfast_new(free_cb)`, `eina_hash_string_djb2_new(free_cb)`, `eina_hash_string_small_new(free_cb)` | `g_hash_table_new_full(g_str_hash, g_str_equal, g_free, free_cb)` | insert with `g_strdup(key)`; look up with the plain string |
| `eina_hash_stringshared_new(free_cb)` | `g_hash_table_new_full(g_direct_hash, g_direct_equal, NULL, free_cb)` **if** keys stay interned pointers (`g_intern_string` / interned `GRefString`); otherwise the string row above | pointer identity |
| `eina_hash_pointer_new(free_cb)` | `g_hash_table_new_full(g_direct_hash, g_direct_equal, NULL, free_cb)` | Eina: `&ptr`. GLib: `ptr`. |
| `eina_hash_int32_new(free_cb)` | `g_hash_table_new_full(g_direct_hash, g_direct_equal, NULL, free_cb)` | Eina: `&value`. GLib: `GINT_TO_POINTER(value)` / `GUINT_TO_POINTER(value)`. |
| `eina_hash_int64_new(free_cb)` | `g_hash_table_new_full(g_int64_hash, g_int64_equal, g_free, free_cb)` | Eina: `&value`. GLib: a heap `gint64` for insert (`g_memdup2(&value, sizeof value)`, since 2.68), `&value` for lookup. A 64-bit value does not fit `GINT_TO_POINTER` on 32-bit targets. |
| `eina_hash_new(len_cb, cmp_cb, hash_cb, free_cb, buckets)` | `g_hash_table_new_full(my_hash, my_equal, key_free, free_cb)` | `GEqualFunc` returns `TRUE` when equal — the opposite sense of Eina's `cmp_cb` (0 when equal) |

Why the key columns differ:

- **Eina copies the key into the entry** on `eina_hash_add` (it allocates
  `key_length` extra bytes) — except in `eina_hash_stringshared_new` tables, which
  have no key-length callback and store the stringshare pointer. `GHashTable` stores the pointer you give it and never
  copies. For string keys you must `g_strdup` and register `g_free` as the key
  destroy function, or guarantee the key outlives the entry.
- **Eina pointer/int tables take the address of the key** and read `sizeof` bytes
  from it. GLib "direct" tables take the value itself, cast to a pointer.

`eina_hash_direct_add(hash, key, data)` (key not copied) corresponds to a table
created with a `NULL` key destroy function. `GHashTable` decides key ownership
**per table**, not per insert — a table that mixed `eina_hash_add` and
`eina_hash_direct_add` must be made uniform (copy every key).

### Operations

| Eina | GLib | Notes |
|---|---|---|
| `eina_hash_add(hash, key, data)` | `g_hash_table_insert(hash, g_strdup(key), data)` | Existing key: Eina stores a **second** entry and frees nothing; GLib **replaces** the value and calls the value destroy function on the old one. |
| `eina_hash_direct_add(hash, key, data)` | `g_hash_table_insert(hash, (gpointer)key, data)` | table created with `NULL` key destroy |
| `eina_hash_find(hash, key)` | `g_hash_table_lookup(hash, key)` | Eina never stores `NULL` data, so `NULL` means "absent". GLib can store `NULL`; use `g_hash_table_contains` if that matters. `NULL` table: Eina returns `NULL` silently, GLib logs a critical — guard. |
| `eina_hash_set(hash, key, data)` | steal + insert (below) | Eina returns the old data and does **not** call the free callback. Plain `g_hash_table_insert` would free it. |
| `eina_hash_modify(hash, key, data)` | same as `eina_hash_set`, guarded by `g_hash_table_contains` | only changes an existing entry |
| `eina_hash_del(hash, key, NULL)` / `eina_hash_del_by_key(hash, key)` | `g_hash_table_remove(hash, key)` | both call the value free callback |
| `eina_hash_del(hash, NULL, data)` / `eina_hash_del_by_data(hash, data)` | `g_hash_table_foreach_remove(hash, match_value, data)` | GLib removes every match; Eina removes one |
| `eina_hash_move(hash, old_key, new_key)` | steal with `g_hash_table_steal_extended`, then insert under the new key | must not run the value destroy function |
| `eina_hash_population(hash)` | `g_hash_table_size(hash)` | |
| `eina_hash_free_buckets(hash)` | `g_hash_table_remove_all(hash)` | |
| `eina_hash_free(hash)` | `g_hash_table_destroy(hash)` | `NULL` argument: Eina tolerates it, GLib logs a critical — guard |
| `eina_hash_free_cb_set(hash, cb)` | none | destroy functions are fixed at `g_hash_table_new_full` |
| `eina_hash_list_append(hash, key, data)` | lookup the `GList`, append, steal + insert the new head | the table must not have a value destroy function that frees the list on replace |
| `*_by_hash` variants (precomputed hash) | the plain call | GLib has no precomputed-hash API |

```c
// old = eina_hash_set(hash, key, data);   -- old value returned, not freed
gpointer old_key = NULL, old = NULL;
if (g_hash_table_steal_extended(hash, key, &old_key, &old))   // since 2.58
    g_free(old_key);                       // the table owned a g_strdup'ed key
if (data != NULL)
    g_hash_table_insert(hash, g_strdup(key), data);
```

### Iteration

```c
// eina_hash_foreach(hash, cb, fdata) — cb returns EINA_FALSE to stop
// Eina_Iterator from eina_hash_iterator_data_new / _key_new / _tuple_new
GHashTableIter it;
gpointer key, value;
g_hash_table_iter_init(&it, hash);
while (g_hash_table_iter_next(&it, &key, &value)) {
    if (!visit(key, value, fdata))
        break;
}
```

While iterating, the only permitted modifications are `g_hash_table_iter_remove`,
`g_hash_table_iter_steal` and `g_hash_table_iter_replace` on the current entry.
Collect keys first if the body must insert or remove other entries.

Iteration order is unspecified in both libraries and **will differ** after the
conversion. Do not let output or tests depend on it.

### Ownership summary

| | Eina_Hash | GHashTable |
|---|---|---|
| key memory | copied by `eina_hash_add` (except `eina_hash_stringshared_new` tables); borrowed by `eina_hash_direct_add` | always borrowed; freed by the key destroy function if one was given |
| value freed on delete | yes, if a free callback was set | yes, if a value destroy function was given |
| value freed on replace | no (`eina_hash_set` returns it) | **yes** (`g_hash_table_insert` / `g_hash_table_replace`) |
| `NULL` value | not allowed | allowed |

## Eina_Rbtree -> GTree

`Eina_Rbtree` is an intrusive red-black tree (`eina_rbtree_inline_insert`,
`eina_rbtree_inline_lookup`, `eina_rbtree_inline_remove`, `eina_rbtree_delete`)
where the node is embedded in the element and the caller supplies a direction
callback. `GTree` is a keyed, non-intrusive balanced tree:

| Eina | GTree |
|---|---|
| root `Eina_Rbtree *` + embedded node | `GTree *tree = g_tree_new_full(cmp, NULL, key_free, value_free)` — `cmp` is a `GCompareDataFunc` (three arguments: `a`, `b`, `user_data`) |
| `eina_rbtree_inline_insert(root, node, cmp, data)` | `g_tree_insert(tree, key, value)` |
| `eina_rbtree_inline_lookup(root, key, len, cmp, data)` | `g_tree_lookup(tree, key)` |
| `eina_rbtree_inline_remove(root, node, cmp, data)` | `g_tree_remove(tree, key)` |
| `eina_rbtree_delete(root, free_cb, data)` | `g_tree_destroy(tree)` |
| `eina_rbtree_iterator_prefix/infix/postfix` | `g_tree_foreach(tree, visit, data)` (in-order only) |

The element struct must grow an explicit key and lose its embedded node, so this
is a redesign, not a rename. If the tree was only an ordered set looked up by one
key, `GTree` fits; otherwise see
[no-glib-equivalent.md](no-glib-equivalent.md#containers).

## Iterators and accessors

`Eina_Iterator` / `Eina_Accessor` have no GLib counterpart. Three cases:

| Where the iterator appears | Conversion |
|---|---|
| Local walk: `it = eina_list_iterator_new(list); EINA_ITERATOR_FOREACH(it, data) {...} eina_iterator_free(it);` | the concrete loop for the new container (tables above) |
| A function **returns** an `Eina_Iterator *` to its caller | change the function to return the container (`GList *`, `GPtrArray *`) with a documented ownership rule, or to take a visitor callback |
| An **EFL API still in use** returns an `Eina_Iterator *` | leave it — that call site is outside this migration (see "Boundaries" in SKILL.md) |
