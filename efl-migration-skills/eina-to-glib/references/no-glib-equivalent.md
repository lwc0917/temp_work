# Eina modules with no GLib equivalent

> Verified against efl 1.25.1 (`src/lib/eina`, Tizen fork) and GLib 2.80.5 (Tizen build sysroot) — provenance, not a version you must match.

`glib-2.0` is a general-purpose utility library. Eina also carries graphics
geometry, EFL object-model plumbing and EFL debugging hooks. For those there is
**no** `g_*` function to map to — do not invent one. Each row gives the options.

Mark every such site with a `MIGRATION-GAP` comment naming the Eina API and the
option you chose, so a reviewer can find them.

## Geometry and math

| Eina | Options |
|---|---|
| `Eina_Rectangle`, `EINA_RECTANGLE_SET`, `eina_rectangle_coords_from`, `eina_rectangles_intersect`, `eina_rectangle_intersection`, `eina_rectangle_union`, `eina_rectangle_coords_inside`, `eina_rectangle_is_empty` | a local `struct { int x, y, w, h; }` plus the helpers below. If the project already links `tizen-core-wl`, its `tizen_core_wl_rect_s` has the same four fields. |
| `Eina_Tiler` (`eina_tiler_new`, `eina_tiler_rect_add`, `eina_tiler_iterator_new`, …) — dirty-region accumulation | keep a single bounding rectangle (union) if that is enough; otherwise a small rectangle list with merge-on-insert. `cairo_region_t` is an option only if the project already depends on cairo. |
| `eina_rectangle_pool_*` (rectangle packing) | hand-written packer |
| `Eina_Matrix3` / `Eina_Matrix4`, `Eina_Quaternion`, `Eina_Vector2` / `Eina_Vector3`, `Eina_Quad`, `Eina_Bezier` | the project's own math types (a DALi-based project already has them), or copy the few functions used |
| `Eina_F32p32` / `Eina_F16p16` fixed point (`eina_f32p32_*`) | plain integer arithmetic with explicit shifts, or `double` |
| `Eina_Matrixsparse`, `Eina_QuadTree` | `GHashTable` keyed by `(row, col)` for a sparse grid; no spatial index in GLib |
| `eina_crc(...)` | zlib `crc32()` — check the polynomial/seed if the value is stored or exchanged |

Rectangle helpers with the same semantics as the Eina inlines (`w`/`h` are
extents; touching edges do **not** intersect):

```c
typedef struct { int x, y, w, h; } rect_s;

static inline bool rect_is_empty(const rect_s *r)
{ return (r->w < 1) || (r->h < 1); }

static inline bool rects_intersect(const rect_s *a, const rect_s *b)
{
    return !((b->x + b->w <= a->x) || (b->x >= a->x + a->w) ||
             (b->y + b->h <= a->y) || (b->y >= a->y + a->h));
}

/* clip dst to src; returns false (dst untouched) when they do not overlap */
static inline bool rect_intersection(rect_s *dst, const rect_s *src)
{
    if (rect_is_empty(dst) || rect_is_empty(src) || !rects_intersect(dst, src))
        return false;
    int x1 = MAX(dst->x, src->x), y1 = MAX(dst->y, src->y);
    int x2 = MIN(dst->x + dst->w, src->x + src->w);
    int y2 = MIN(dst->y + dst->h, src->y + src->h);
    dst->x = x1; dst->y = y1; dst->w = x2 - x1; dst->h = y2 - y1;
    return true;
}

/* grow dst to the bounding box of dst and src */
static inline void rect_union(rect_s *dst, const rect_s *src)
{
    int x1 = MIN(dst->x, src->x), y1 = MIN(dst->y, src->y);
    int x2 = MAX(dst->x + dst->w, src->x + src->w);
    int y2 = MAX(dst->y + dst->h, src->y + src->h);
    dst->x = x1; dst->y = y1; dst->w = x2 - x1; dst->h = y2 - y1;
}
```

## Containers

| Eina | Options |
|---|---|
| `Eina_Rbtree` used intrusively (node embedded in the element, lookup through a direction callback, no separable key) | a `GPtrArray` kept sorted with `g_ptr_array_sort` (its compare function receives **pointers to** the element pointers) and a hand-written binary search; or a small intrusive tree written for the project. `GTree` fits only when an explicit key can be added (see [containers.md](containers.md#eina_rbtree---gtree)). |

## Object-model and memory plumbing

| Eina | What it did | Options |
|---|---|---|
| `Eina_Value` (`eina_value_setup`, `eina_value_set`, `eina_value_get`, `eina_value_flush`, …) | typed variant | a plain typed variable or tagged union when the type set is small. `GVariant` is in `glib-2.0`. `GValue` needs **`gobject-2.0`**, a separate library — do not add it just for this. |
| `Eina_Promise` / `Eina_Future` (`eina_promise_new`, `eina_future_then`, `eina_future_chain`, …) | async result chaining, driven by a scheduler that EFL's main loop supplies | no `glib-2.0` equivalent (`GTask` is in `gio-2.0`). Replace with an explicit callback + user-data pair, completed from the main loop the project uses. |
| `Eina_Cow` (`eina_cow_add`, `eina_cow_write`, `eina_cow_done`, …) | copy-on-write shared structs | plain struct copy, or a reference-counted immutable struct (`g_rc_box_*`, since 2.58) replaced on write |
| `Eina_Safepointer` | generation-checked handle instead of a raw pointer | a `GHashTable` of live handles (id -> object), or raw pointers with clear ownership |
| `Eina_FreeQ` (`eina_freeq_ptr_main_add`, …) | deferred `free` to soften use-after-free | free immediately; fix the lifetime bug it was hiding |
| `Eina_Trash`, `Eina_Lalloc`, `Eina_Mempool` backends | allocation caches | `g_malloc` / `g_free` |
| `Eina_Accessor` / `Eina_Iterator` as a public abstraction | container-agnostic walk | return the concrete container or take a visitor callback |
| `Eina_Content` (`eina_content_*`), `Eina_Slice` / `Eina_Rw_Slice` | typed/untyped byte ranges | `GBytes` (owned, reference-counted) or a `{ const void *mem; size_t len; }` pair |
| `Eina_Magic` | struct type tags checked at API entry | drop, or one hand-written `unsigned int` tag |

## Parsing

| Eina | Options |
|---|---|
| `eina_simple_xml_parse(buf, len, strip, cb, data)` (SAX-style callback per token) | `GMarkupParser` + `g_markup_parse_context_new` / `g_markup_parse_context_parse` / `g_markup_parse_context_free`. The callback model differs (separate start/end/text callbacks instead of one typed callback) and `GMarkup` accepts only a strict XML subset in UTF-8 — re-test with the real inputs. |
| `eina_simple_xml_node_*` (DOM tree build/dump) | none in GLib; a real XML library if a tree is needed |

## EFL runtime hooks — delete, do not port

| Eina | Why there is nothing to port |
|---|---|
| `eina_debug_*` (efl_debugd client), `eina_evlog*` (event log) | EFL-specific tooling. On Tizen the debug connection is disabled by default anyway. Use the platform tracing API if spans are needed. |
| `eina_prefix_*` | run-time prefix discovery; use build-time paths (see [threads-and-system.md](threads-and-system.md#install-prefix-lookup-eina_prefix)) |
| `eina_vpath_*` | EFL virtual-path tokens; resolve with `g_get_user_*_dir` |
| `eina_log_*` configuration calls | replaced by dlog / GLib logging (see [types-and-macros.md](types-and-macros.md#logging)) |
| `eina_sched_prio_drop()` | `setpriority` / `pthread_setschedparam` if still wanted |
| `eina_benchmark_*`, `eina_counter_*` | test tooling |

## When the gap is large

If a module leans heavily on `Eina_Value`, `Eina_Promise`/`Eina_Future`, `Eina_Cow`
or `Eina_Tiler`, converting it is a **redesign**, not a mapping exercise. Stop and
report that to the user with the list of affected functions instead of producing a
partial conversion. Keeping that module on Eina (behind the project's backend
flag) is a legitimate outcome.

If the request already asks for a partial result, or the run is non-interactive
and nobody can answer, do not stall: leave those modules on Eina, convert the
rest, and list the modules kept (with the reason) at the top of the final report.
