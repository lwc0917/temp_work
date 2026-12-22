# Eina -> Tizen Core types

> Verified against tizen-core 0.4.9, tizen-core-imf 0.2.32, tizen-core-wl 0.2.20 (branch `tizen`, 2026-12-15) and efl 1.25.1 — provenance, not a version you must match. The tcore types used on this page did not change since the previous revision; this file is the verified contract, so you don't need the tcore headers to use it.

tcore has **no Eina layer**. EFL container/utility types are replaced by C99
types, GLib (`GList`) where tizen-core-wl returns collections, or plain
array+count pairs. There is no single "eina-core" library to link — the
replacements come from libc, GLib (already a tcore dependency), and the relevant
tcore component.

> This page covers only the Eina types that surface at tcore API boundaries. To
> remove Eina from a module entirely (lists, hashes, stringshare, strbuf, locks,
> threads, logging, `eina_init`), use the companion `eina-to-glib` skill.

## Type mapping (verified)

| Eina | Replacement | Notes |
|---|---|---|
| `Eina_Bool` | `bool` | from `<stdbool.h>`; all tcore booleans are C99 `bool`. |
| `EINA_TRUE` / `EINA_FALSE` | `true` / `false` | |
| `Eina_List *` (returned by a tizen-core-wl API) | `GList *` | tizen-core-wl list getters output `GList **`. **How to free depends on the getter** (`g_list_free`, `g_list_free_full(list, free)`, or not at all) — see "List and array ownership" in [ecore-wl2.md](ecore-wl2.md#list-and-array-ownership-per-getter). |
| `Eina_List *` (IMF preedit attrs) | array + `int count` | `tizen_core_imf_preedit_attr_h *attrs` + `int attrs_count` from `tizen_core_imf_context_get_preedit_string(...)`. IMF's **only** mime API is the single-string setter `tizen_core_imf_context_set_mime_type_accept(ctx, const char *mime_type)` — there is no IMF mime array+count API. |
| `Eina_Array *` / mime lists | `char **` + count | DnD/clipboard/data-offer mime lists are `char ***` + `int *`: `tizen_core_wl_data_get_mimes(offer, char ***mimetypes, int *types_num)` (a tizen-core-**wl** API; `free()` each string, then `free()` the array — `tizen_core_wl.h` remark above `:4175`). |
| `Eina_Stringshare *` / shared strings | `const char *` (borrowed) or `char *` (owned) | getters that output `const char **` are borrowed (do not free); getters that output `char **` are owned (call `free()`). Check the per-function ownership note. |
| `Eina_Rectangle` | `tizen_core_wl_rect_s` | `typedef struct { int x; int y; int w; int h; } tizen_core_wl_rect_s;` (defined in `tizen_core_wl.h`). Or pass discrete `x, y, w, h` ints, which most APIs do. |
| `Eina_Hash` | GLib `GHashTable` | not surfaced at any tcore boundary; replace internally. |
| `Eina_Iterator` | `GList` walk or array index loop | tcore never returns an iterator. |
| `Eina_Stringshare` add/del | `strdup()` / `free()` or GLib `g_strdup`/`g_free` | |
| `Eina_Value` / `eina_value_get` | GLib `GValue` (`g_value_get_*`) or a plain typed variable | low-frequency; not surfaced at any tcore boundary. |
| `Eina_Rw_Slice` / `Eina_Slice` | `GBytes` or a plain `{ void *mem; size_t len; }` buffer | used for DnD/clipboard payloads; replace with an owned buffer + length. |

> tizen-core **base** (`tizen_core.h`) exposes no list/array collection type at
> all — its "collections" are modeled as handles you receive one item at a time
> (channels) or register handlers on (events). Only **tizen-core-wl** uses `GList`.

## `EINA_LIST_FOREACH` -> GList / index loop

```c
// Eina_List walk
Eina_List *l;
void *data;
EINA_LIST_FOREACH(list, l, data) { use(data); }

// GList walk (tizen-core-wl list getters)
GList *list = NULL;
tizen_core_wl_display_get_window_list(display, &list);   // outputs GList*
for (GList *l = list; l != NULL; l = l->next) {
    tizen_core_wl_window_h win = (tizen_core_wl_window_h)l->data;
    use(win);
}
g_list_free(list);   // window list: free the list only; the handles are borrowed
```

```c
// Eina_List of structs (IMF preedit) -> array + count + getters
char *str = NULL;
tizen_core_imf_preedit_attr_h *attrs = NULL;
int attrs_count = 0, cursor_pos = 0;
tizen_core_imf_context_get_preedit_string(ctx, &str, &attrs, &attrs_count, &cursor_pos);

for (int i = 0; i < attrs_count; i++) {
    tizen_core_imf_preedit_type_e type;
    unsigned int start, end;
    tizen_core_imf_preedit_attr_get_preedit_type(attrs[i], &type);
    tizen_core_imf_preedit_attr_get_start_index(attrs[i], &start);
    tizen_core_imf_preedit_attr_get_end_index(attrs[i], &end);
    use(type, start, end);
}
tizen_core_imf_preedit_attrs_destroy(attrs, attrs_count);   // frees the array
free(str);                                                  // free the string
```

## Booleans and error codes

`Eina_Bool`-returning predicates become error-code + `bool *` out-param:

```c
// Eina
Eina_Bool ok = ecore_wl2_window_iconified_get(win);

// tcore
bool iconified = false;
tizen_core_wl_window_get_iconify_state(win, &iconified);
```

## Ownership reminders

- `GList *` out-params: **per getter**, not one rule. Most display/seat lists are
  `g_list_free` with borrowed elements, `tizen_core_wl_region_get_rect_list` is
  `g_list_free_full(list, free)`, and `tizen_core_wl_event_window_aux_message_get_options`
  must **not** be freed. Table: "List and array ownership" in ecore-wl2.md.
- `char **` (owned string) out-params: `free()` the string.
- `const char **` out-params: borrowed; do **not** free.
- Array out-params (`tizen_core_imf_preedit_attr_h **`, `char ***` mime lists):
  free with the dedicated destroy function where one exists
  (`tizen_core_imf_preedit_attrs_destroy`). String arrays need their **elements** freed
  first: `tizen_core_wl_data_get_mimes` -> `free()` each, then `free()` the array;
  `tizen_core_wl_window_get_supported_aux_hints` -> `g_free()` each, then `free()` the
  array. `tizen_core_wl_display_get_screen_list` -> `free()` the array only (the screen
  handles are borrowed).
