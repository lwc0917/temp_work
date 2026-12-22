# Eina base types, macros, safety checks, logging, init -> C99 / GLib / dlog

> Verified against efl 1.25.1 (`src/lib/eina`, Tizen fork) and GLib 2.80.5 (Tizen build sysroot) — provenance, not a version you must match. GLib symbols newer than 2.58 carry a "since" note.

## Booleans

| Eina | Replacement | Notes |
|---|---|---|
| `Eina_Bool` that holds a **truth value** | `bool` (`<stdbool.h>`) | `Eina_Bool` is `unsigned char` (1 byte). C99 `bool` is also 1 byte, so struct layout is unchanged. |
| `Eina_Bool` used as **flags or a small integer** (OR-ed with flags, shifted, compared with values other than 0/1, incremented, or assigned a mask result) | `unsigned char` / `uint8_t` (same width, same values), or a wider flags type if the project defines one | `bool` turns every non-zero value into 1: after `x \|= 32;` the test `x & 32` is false. Find these fields before converting — grep in [pitfalls.md](pitfalls.md#bool-holds-only-0-and-1). |
| `EINA_TRUE` / `EINA_FALSE` | `true` / `false` | |
| `Eina_Bool x : 1;` (bitfield) | `bool x : 1;` or `unsigned int x : 1;` | Never `gboolean x : 1;`: a plain-`int` bit-field is signed under GCC, so `TRUE` reads back as -1 and `x == TRUE` is false. |
| `Eina_Bool` in a **GLib callback signature** (`GSourceFunc`, `GHRFunc`, `GEqualFunc`, …) | `gboolean` / `TRUE` / `FALSE` | `gboolean` is `int` (4 bytes). Use it only where a GLib typedef demands it. |

Do **not** blanket-replace `Eina_Bool` with `gboolean`: the width changes from 1 to 4
bytes, which changes struct layout, breaks `Eina_Bool *` out-parameters that are
passed a `gboolean *`, and changes any public ABI that carried the type. See
[pitfalls.md](pitfalls.md#1-eina_bool-is-1-byte-gboolean-is-4).

Do **not** blanket-replace `Eina_Bool` with `bool` either: `Eina_Bool` is an
integer type and some code stores flag bits or counts in it. Those fields keep an
unsigned integer type.

## Callback typedefs

| Eina | GLib | Compatible as-is? |
|---|---|---|
| `Eina_Free_Cb` — `void (*)(void *data)` | `GDestroyNotify` — `void (*)(gpointer data)` | yes |
| `Eina_Compare_Cb` — `int (*)(const void *a, const void *b)` | `GCompareFunc` — `gint (*)(gconstpointer a, gconstpointer b)` | yes |
| `Eina_Each_Cb` — `Eina_Bool (*)(const void *container, void *data, void *fdata)`; returning `EINA_FALSE` stops the walk | `GFunc` — `void (*)(gpointer data, gpointer user_data)` | **no** — different arity, no early stop. Rewrite as a loop. |
| `Eina_Hash_Foreach` — `Eina_Bool (*)(const Eina_Hash *hash, const void *key, void *data, void *fdata)`; `EINA_FALSE` stops | `GHFunc` — `void (*)(gpointer key, gpointer value, gpointer user_data)` | **no** — rewrite with `GHashTableIter` (see [containers.md](containers.md#iteration)). |
| `EINA_FREE_CB(f)` / `EINA_COMPARE_CB(f)` casts | `(GDestroyNotify)(f)` / `(GCompareFunc)(f)` | |

## Attribute and helper macros

| Eina | GLib / C | Notes |
|---|---|---|
| `EINA_UNUSED` | `G_GNUC_UNUSED` | |
| `EINA_LIKELY(x)` / `EINA_UNLIKELY(x)` | `G_LIKELY(x)` / `G_UNLIKELY(x)` | |
| `EINA_C_ARRAY_LENGTH(arr)` | `G_N_ELEMENTS(arr)` | |
| `EINA_WARN_UNUSED_RESULT` | `G_GNUC_WARN_UNUSED_RESULT` | |
| `EINA_MALLOC` | `G_GNUC_MALLOC` | |
| `EINA_PURE` / `EINA_CONST` | `G_GNUC_PURE` / `G_GNUC_CONST` | |
| `EINA_PRINTF(fmt, arg)` | `G_GNUC_PRINTF(fmt, arg)` | same argument meaning |
| `EINA_SCANF(fmt, arg)` | `G_GNUC_SCANF(fmt, arg)` | |
| `EINA_FORMAT(fmt)` | `G_GNUC_FORMAT(fmt)` | |
| `EINA_SENTINEL` | `G_GNUC_NULL_TERMINATED` | |
| `EINA_NOINSTRUMENT` | `G_GNUC_NO_INSTRUMENT` | |
| `EINA_DEPRECATED` | `G_DEPRECATED` | place it **before** the declaration (GLib style), not after |
| `EINA_FALLTHROUGH;` | `G_GNUC_FALLTHROUGH;` | since 2.60 |
| `EINA_ARG_NONNULL(1, 2)` | `__attribute__((nonnull(1, 2)))` | no GLib macro; or simply drop it |
| `EINA_HOT` / `EINA_COLD` | `__attribute__((hot))` / `__attribute__((cold))` | no GLib macro |
| `EINA_PREFETCH(p)` | `__builtin_prefetch(p)` | no GLib macro; usually just delete |
| `EAPI` | the project's own export macro, e.g. `__attribute__((visibility("default")))` | `EAPI` comes from the EFL headers; it disappears with them |
| `EINA_DBL_EQ(a, b)` / `EINA_FLT_EQ(a, b)` | `fabs((double)(a) - (double)(b)) <= DBL_EPSILON` / `fabsf((float)(a) - (float)(b)) <= FLT_EPSILON` | exactly what the Eina macros expand to. `G_APPROX_VALUE(a, b, DBL_EPSILON)` (since 2.58) is close but uses a strict `<`. |
| `EINA_DBL_NONZERO(a)` / `EINA_FLT_NONZERO(a)` | `fpclassify((double)(a)) != FP_ZERO` / `fpclassify((float)(a)) != FP_ZERO` (`<math.h>`) | exactly what the Eina macros expand to: true for **any** non-zero value (also tiny values and NaN), the same as `(a) != 0.0`. It is **not** an epsilon test — do not write `fabs(a) > DBL_EPSILON`. |
| `eina_dbl_exact(a, b)` / `eina_flt_exact(a, b)` | `memcmp(&a, &b, sizeof a) == 0` (`a`, `b` are variables of the same type) | Eina compares the **bytes**, not with `==`: `0.0` vs `-0.0` is false and a NaN equals itself. Plain `a == b` differs only in those two cases. |
| `eina_swap16/32/64(x)` | `GUINT16_SWAP_LE_BE(x)` / `GUINT32_SWAP_LE_BE(x)` / `GUINT64_SWAP_LE_BE(x)` | |
| `eina_htonl(x)` / `eina_ntohl(x)` / `eina_htons(x)` / `eina_ntohs(x)` | `g_htonl(x)` / `g_ntohl(x)` / `g_htons(x)` / `g_ntohs(x)` | |
| `eina_htonll(x)` / `eina_ntohll(x)` | `GUINT64_TO_BE(x)` / `GUINT64_FROM_BE(x)` | |
| `MIN` / `MAX` / `CLAMP` (often used alongside eina) | `MIN` / `MAX` / `CLAMP` from `<glib.h>` | |

## Safety checks

Eina's checks log through `eina_log` and return. The closest GLib macros are
`g_return_if_fail` / `g_return_val_if_fail`, which log a `g_critical` and return.

| Eina | GLib |
|---|---|
| `EINA_SAFETY_ON_NULL_RETURN(p);` | `g_return_if_fail(p != NULL);` |
| `EINA_SAFETY_ON_NULL_RETURN_VAL(p, v);` | `g_return_val_if_fail(p != NULL, v);` |
| `EINA_SAFETY_ON_TRUE_RETURN(cond);` | `g_return_if_fail(!(cond));` |
| `EINA_SAFETY_ON_TRUE_RETURN_VAL(cond, v);` | `g_return_val_if_fail(!(cond), v);` |
| `EINA_SAFETY_ON_FALSE_RETURN(cond);` | `g_return_if_fail(cond);` |
| `EINA_SAFETY_ON_FALSE_RETURN_VAL(cond, v);` | `g_return_val_if_fail(cond, v);` |
| `EINA_SAFETY_ON_NULL_GOTO(p, label);` | `if (G_UNLIKELY(p == NULL)) { /* log */ goto label; }` |
| `EINA_SAFETY_ON_TRUE_GOTO(cond, label);` | `if (G_UNLIKELY(cond)) { /* log */ goto label; }` |
| `EINA_SAFETY_ON_FALSE_GOTO(cond, label);` | `if (G_UNLIKELY(!(cond))) { /* log */ goto label; }` |

Note the **inverted condition** for the `ON_TRUE` family: Eina states the failure
condition, GLib states the condition that must hold.

Two behaviors to know before choosing `g_return_*`:

- They compile to nothing when the build defines `G_DISABLE_CHECKS`. Eina's checks
  are compiled in (`EINA_SAFETY_CHECKS` is set by the EFL build). If a check guards
  real control flow (not just a programming error), write an explicit `if`.
- The message goes to GLib's default log handler (stderr), **not** dlog. On a Tizen
  target that output is normally not visible. If the log matters, write the
  explicit form with dlog (next section).

```c
// Eina
EINA_SAFETY_ON_NULL_RETURN_VAL(win, EINA_FALSE);

// explicit form, visible in dlog
if (G_UNLIKELY(win == NULL)) {
    LOGE("win is NULL");
    return false;
}
```

## Logging

Eina log domains have no GLib object counterpart. Pick one target per module:

| Eina | Tizen dlog (recommended on device) | Plain GLib |
|---|---|---|
| `eina_log_domain_register("name", color)` + `_log_dom` variable | `#define LOG_TAG "NAME"` before `#include <dlog.h>` | `-DG_LOG_DOMAIN=\"name\"` in the build flags |
| `eina_log_domain_unregister(dom)` | delete | delete |
| `EINA_LOG_DOM_CRIT(dom, ...)` / `EINA_LOG_CRIT(...)` | `LOGE(...)` | `g_critical(...)` |
| `EINA_LOG_DOM_ERR(dom, ...)` / `EINA_LOG_ERR(...)` | `LOGE(...)` | `g_critical(...)` |
| `EINA_LOG_DOM_WARN(dom, ...)` / `EINA_LOG_WARN(...)` | `LOGW(...)` | `g_warning(...)` |
| `EINA_LOG_DOM_INFO(dom, ...)` / `EINA_LOG_INFO(...)` | `LOGI(...)` | `g_info(...)` |
| `EINA_LOG_DOM_DBG(dom, ...)` / `EINA_LOG_DBG(...)` | `LOGD(...)` | `g_debug(...)` |
| project-local `ERR(...)` / `WRN(...)` / `INF(...)` / `DBG(...)` / `CRI(...)` wrappers | redefine the wrapper once on top of `LOGE` / `LOGW` / `LOGI` / `LOGD` | redefine on top of `g_critical` / `g_warning` / `g_info` / `g_debug` |
| `eina_log_level_set()` / `eina_log_domain_level_set()` | delete (dlog filtering is external) | delete (`G_MESSAGES_DEBUG` env controls info/debug) |
| `eina_log_print_cb_set(cb, data)` | delete | `g_log_set_default_handler(handler, data)` |

Rules:

- **Do not map anything to `g_error()`** — it aborts the process. Eina's `CRIT`
  level only aborts when `EINA_LOG_ABORT` is set.
- Most EFL-style code already funnels through local `ERR`/`DBG` macros. Redefine
  those wrappers in one header instead of touching every call site.
- dlog needs `pkgconfig(dlog)` in the build files. The format string must not end
  with `\n` for dlog (Eina added the newline itself; so does dlog).
- `g_info` / `g_debug` are dropped by the default GLib handler unless
  `G_MESSAGES_DEBUG` names the domain.

```c
// before
static int _log_dom = -1;
#define ERR(...) EINA_LOG_DOM_ERR(_log_dom, __VA_ARGS__)
#define DBG(...) EINA_LOG_DOM_DBG(_log_dom, __VA_ARGS__)
/* in init */  _log_dom = eina_log_domain_register("mymod", EINA_COLOR_BLUE);
/* in exit */  eina_log_domain_unregister(_log_dom);

// after (dlog)
#undef  LOG_TAG
#define LOG_TAG "MYMOD"
#include <dlog.h>
#define ERR(...) LOGE(__VA_ARGS__)
#define DBG(...) LOGD(__VA_ARGS__)
/* init/exit lines deleted */
```

## Init / shutdown

| Eina | Replacement |
|---|---|
| `eina_init()` / `eina_shutdown()` | delete — GLib needs no library init |
| `eina_threads_init()` / `eina_threads_shutdown()` | delete — GLib is always thread-aware |
| `eina_main_loop_is()` | compare against a `GThread *` saved at startup (see [threads-and-system.md](threads-and-system.md#main-thread-check)) |
| `eina_main_loop_define()` | re-save that `GThread *` |

Delete `eina_init()` **only when no Eina call remains in the binary**. Every Eina
API requires it (the Tizen fork returns `NULL` from list allocation instead of
crashing when it was never called, which hides the mistake). If an init function
used the `eina_init()` return value as its own refcount, keep a plain `int`
counter.

## Errors

| Eina | Replacement | Notes |
|---|---|---|
| `Eina_Error` | `int` (errno-style) or `GError *` | |
| `eina_error_set(err)` / `eina_error_get()` | `errno` or an explicit return code | Eina's value is thread-local; so is `errno`. |
| `eina_error_msg_register("msg")` / `eina_error_msg_static_register("msg")` | an `enum` + a `const char *` table, or `g_set_error(&error, domain, code, "msg")` | |
| `eina_error_msg_get(err)` | `g_strerror(err)` for errno values, `error->message` for `GError` | |

## Magic and refcount helpers

| Eina | Replacement | Notes |
|---|---|---|
| `EINA_MAGIC` field, `EINA_MAGIC_SET(obj, m)`, `EINA_MAGIC_CHECK(obj, m)`, `EINA_MAGIC_FAIL(obj, m)` | delete | No GLib equivalent. These were use-after-free tripwires; after removal a stale pointer is not detected. Keep a hand-written `unsigned int magic` field only if the module relied on the check at an API boundary. |
| `EINA_REFCOUNT;` field | `grefcount ref;` (or `gatomicrefcount ref;` when shared across threads) | since 2.58 |
| `EINA_REFCOUNT_INIT(obj)` | `g_ref_count_init(&obj->ref)` / `g_atomic_ref_count_init(&obj->ref)` | |
| `EINA_REFCOUNT_REF(obj)` | `g_ref_count_inc(&obj->ref)` / `g_atomic_ref_count_inc(&obj->ref)` | |
| `EINA_REFCOUNT_UNREF(obj) { free code }` | `if (g_ref_count_dec(&obj->ref)) { free code }` | `g_ref_count_dec` returns `TRUE` when the count reached zero |
| `EINA_REFCOUNT_GET(obj)` | no accessor — keep a plain `int` field instead if the code reads the count | |
