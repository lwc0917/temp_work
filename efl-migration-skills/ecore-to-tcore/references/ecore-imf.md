# Ecore_IMF -> tizen-core-imf

> Verified against tizen-core-imf **0.2.32** (commit `a3292b5`, branch `tizen`, 2026-12-12), incl. its `docs/MIGRATION_GUIDE.md` and `tests/sample/`. This file is the verified contract, so you don't need the tcore headers to use it.
>
> **API changed since 0.2.16 (the previous revision of this skill).** The callback
> registration functions were renamed `*_callback` -> `*_cb` (0.2.20; the legacy
> `*_callback` wrappers were removed in 0.2.22 — tizen-core-imf `86b9778`, `63307f6`), every `del_*` function now also takes the `user_data` given at registration,
> and all functions return `int` instead of `tizen_core_imf_error_e`. Code written
> against 0.2.16 names will not link — see "Renamed since 0.2.16" below.

Header: `<tizen_core_imf.h>`. pkg-config: `tizen-core-imf` (Requires `tizen-core`).
Library: `libtizen-core-imf.so`. since_tizen 11.0. (The public header no longer carries
an `EXPORT_API` macro; visibility is handled inside the library.)

Every function returns an `int` error code — compare it against the
`tizen_core_imf_error_e` values (`TIZEN_CORE_IMF_ERROR_NONE` / `TIZEN_CORE_IMF_ERROR_INVALID_PARAMETER` /
`TIZEN_CORE_IMF_ERROR_OUT_OF_MEMORY`) — and delivers results through out-parameters.

Handles: `tizen_core_imf_context_h`, `tizen_core_imf_input_panel_handler_h`,
`tizen_core_imf_preedit_attr_h`, `tizen_core_imf_event_key_h`.

> **Questions and issues:** Please register any questions or issues related to tizen-core-imf on the issue board linked below.
> (in-house issue board; the link is in the in-house copy of this skill)

## Top corrections (older guides/patches get these wrong — verified against the header)

| Wrong (in some docs/patches) | Correct (verified) |
|---|---|
| `tizen_core_imf_context_init()` / `..._context_shutdown()` | `tizen_core_imf_init()` / `tizen_core_imf_shutdown()` |
| `tizen_core_imf_context_add_event_callback` / `..._del_event_callback` and the other `*_callback` names | renamed to `*_cb`: `tizen_core_imf_context_add_event_cb` / `tizen_core_imf_context_del_event_cb` (see "Renamed since 0.2.16") |
| `del_event_callback(ctx, type)` (2 args) or `(ctx, type, callback)` (3 args) | `tizen_core_imf_context_del_event_cb(ctx, type, callback, user_data)` — **4 args**; removes only the registration whose type, callback **and user_data** all match |
| preedit attrs as a `tizen_core_imf_preedit_attr_s` struct array (`attr.field`) | handle array `tizen_core_imf_preedit_attr_h *` + getter functions |
| retrieve-surrounding callback returns `Eina_Bool` | returns `void` (writes text/cursor via out-params) |
| reading event payloads via EFL `Ecore_IMF_Event_*` structs (e.g. `((Ecore_IMF_Event_Commit_Content*)event_info)->...`) and `#include <Ecore_IMF.h>` | **NEVER** — a tcore-only build drops `ecore-imf` from the include path (so `<Ecore_IMF.h>` won't compile) and those structs are not part of the tcore contract. See "Event payloads (`event_info`)" below. |

## Lifecycle

```c
// Ecore_IMF
ecore_imf_init();
const char *id = ecore_imf_context_default_id_get();
Ecore_IMF_Context *ctx = ecore_imf_context_add(id);
ecore_imf_context_client_window_set(ctx, (void *)window);
// ...
ecore_imf_context_del(ctx);
ecore_imf_shutdown();

// tizen-core-imf  (no module id needed)
tizen_core_imf_init();
tizen_core_imf_context_h ctx = NULL;
tizen_core_imf_context_create(&ctx);
// Pass the NATIVE WINDOW HANDLE/POINTER (a tizen_core_wl_window_h) — NOT a numeric
// window id. The header documents no contract for passing an Ecore_Wl2_Window*.
tizen_core_imf_context_set_client_window(ctx, (void *)window);
// ...
tizen_core_imf_context_destroy(ctx);
tizen_core_imf_shutdown();
```

`tizen_core_imf_init()` must be called once before any IMF use and paired with one
`tizen_core_imf_shutdown()`; the header does not allow a second `init` without an
intervening `shutdown`. Destroy every context before `shutdown`. Neither call is
thread-safe. (The 0.2.32 implementation happens to ref-count nested init/shutdown —
`src/tizen-core-imf-cpp/plugin_loader.cc:60-61,97` — but the header does not promise it:
keep one pair per process, or one per owner that you balance exactly.)

## Function mapping (verified)

All `tizen_core_imf_*` below return `int` (a `tizen_core_imf_error_e` value).

### Init / context
| Ecore_IMF | tizen-core-imf |
|---|---|
| `ecore_imf_init()` | `tizen_core_imf_init()` |
| `ecore_imf_shutdown()` | `tizen_core_imf_shutdown()` |
| `ecore_imf_context_add(id)` | `tizen_core_imf_context_create(&ctx)` |
| `ecore_imf_context_del(ctx)` | `tizen_core_imf_context_destroy(ctx)` |
| `ecore_imf_context_client_window_set(ctx, w)` | `tizen_core_imf_context_set_client_window(ctx, w)` |
| `ecore_imf_context_client_window_get(ctx)` | *(removed)* |

### Focus / reset / cursor / panel show-hide
| Ecore_IMF | tizen-core-imf |
|---|---|
| `ecore_imf_context_focus_in(ctx)` | `tizen_core_imf_context_focus_in(ctx)` |
| `ecore_imf_context_focus_out(ctx)` | `tizen_core_imf_context_focus_out(ctx)` |
| `ecore_imf_context_reset(ctx)` | `tizen_core_imf_context_reset(ctx)` |
| `ecore_imf_context_cursor_position_set(ctx, p)` | `tizen_core_imf_context_set_cursor_position(ctx, p)` |
| `ecore_imf_context_input_panel_show(ctx)` | `tizen_core_imf_context_input_panel_show(ctx)` |
| `ecore_imf_context_input_panel_hide(ctx)` | `tizen_core_imf_context_input_panel_hide(ctx)` |
| `ecore_imf_context_cursor_location_set(...)` | *(removed)* |

### Properties (all become `set_`/`get_` + out-param)
| Ecore_IMF | tizen-core-imf |
|---|---|
| `..._autocapital_type_set/get` | `tizen_core_imf_context_set_autocapital_type` / `get_autocapital_type(ctx, &type)` |
| `..._input_panel_layout_set/get` | `..._set_input_panel_layout` / `get_input_panel_layout(ctx, &layout)` |
| `..._input_panel_layout_variation_set/get` | `..._set_input_panel_layout_variation(ctx, int)` / `get_input_panel_layout_variation(ctx, &int)` — values from the variation enums under "Enum mapping" |
| `..._input_panel_imdata_set(ctx, d, len)` | `..._set_input_panel_data(ctx, (const unsigned char*)d, len)` |
| `..._input_panel_imdata_get(ctx, buf, &len)` | `..._get_input_panel_data(ctx, &data, &len)` — **allocates**, caller `free()`s |
| `..._input_panel_return_key_type_set/get` | `..._set/get_input_panel_return_key_type` |
| `..._input_panel_return_key_disabled_set/get` | `..._set/get_input_panel_return_key_disabled(ctx, bool)` |
| `..._input_panel_caps_lock_mode_set/get` | `..._set/get_input_panel_caps_lock_mode(ctx, bool)` |
| `..._input_panel_geometry_get(ctx,&x,&y,&w,&h)` | `..._get_input_panel_geometry(ctx, &x, &y, &w, &h)` |
| `..._input_panel_state_get(ctx)` | `..._get_input_panel_state(ctx, &state)` |
| `..._input_panel_language_locale_get(ctx,&l)` | `..._get_input_panel_language_locale(ctx, &locale)` (owned `char*`, `free()`) |
| `..._input_panel_language_set/get` (`Ecore_IMF_Input_Panel_Lang`: `ECORE_IMF_INPUT_PANEL_LANG_AUTOMATIC` / `_ALPHABET`) | **no equivalent** — it selects an automatic vs. alphabet keyboard, not a locale (`efl/src/lib/ecore_imf/Ecore_IMF.h:381-383`). Keep the value locally so the getter still answers (dali-adaptor does this: "Tizen Core IMF has no input panel language API, so the value is only kept here", `input-method-context-impl-tcore-wl.cpp:1754-1756`). Do **not** map it to `set_input_panel_language_locale`. |
| *(new; no Ecore setter)* | `tizen_core_imf_context_set_input_panel_language_locale(ctx, "ko_KR")` (locale string) |
| `..._input_hint_set/get` | `..._set_input_hint(ctx, hint)` / `get_input_hint(ctx, &hints)` |
| `..._prediction_allow_set/get` | no direct API — emulate with the hint, as EFL itself does (`efl/src/lib/ecore_imf/ecore_imf_context.c:439-446` toggles `ECORE_IMF_INPUT_HINT_AUTO_COMPLETE`): `get_input_hint`, set or clear `TIZEN_CORE_IMF_INPUT_HINTS_AUTO_COMPLETE`, `set_input_hint`; the getter tests that bit (dali `AllowTextPrediction`, `input-method-context-impl-tcore-wl.cpp:1686,1703`) |
| `..._bidi_direction_set` | `..._set_bidi_direction(ctx, dir)` — **no getter** |
| `..._keyboard_mode_get` | `..._get_keyboard_mode(ctx, &mode)` — **no setter** |
| `..._prediction_hint_set` | `..._set_prediction_hint(ctx, const char*)` |
| `..._mime_type_accept_set` | `..._set_mime_type_accept(ctx, const char*)` |
| `..._input_panel_position_set(ctx,x,y)` | `..._set_input_panel_position(ctx, x, y)` |
| `..._input_panel_position_align_set(ctx,x,y,a)` | `..._set_input_panel_position_align(ctx, x, y, align)` |
| `..._input_panel_enabled_set/get` | `..._set/get_input_panel_enabled(ctx, bool)` |

### Surrounding text
| Ecore_IMF | tizen-core-imf |
|---|---|
| `ecore_imf_context_surrounding_get(ctx,&text,&pos)` | `tizen_core_imf_context_get_surrounding(ctx, &text, &cursor_pos)` — `text` is owned by the caller: `free()` it |
| `ecore_imf_context_retrieve_surrounding_callback_set(ctx,fn,d)` | `tizen_core_imf_context_set_retrieve_surrounding_cb(ctx, cb, user_data)` — in the callback, `*text` must be heap-allocated (e.g. `strdup()`); the framework frees it (`tizen_core_imf.h:376-377`). Do not hand it a static or borrowed string. |

### Preedit (handle array + getters)
| Ecore_IMF | tizen-core-imf |
|---|---|
| `ecore_imf_context_preedit_string_get(...)` | *(removed — use the with-attributes form)* |
| `ecore_imf_context_preedit_string_with_attributes_get(ctx,&s,&attrs,&pos)` | `tizen_core_imf_context_get_preedit_string(ctx, &str, &attrs, &attrs_count, &cursor_pos)` |
| `attr->preedit_type` (struct field) | `tizen_core_imf_preedit_attr_get_preedit_type(attrs[i], &type)` |
| `attr->start_index` | `tizen_core_imf_preedit_attr_get_start_index(attrs[i], &start)` |
| `attr->end_index` | `tizen_core_imf_preedit_attr_get_end_index(attrs[i], &end)` |
| `EINA_LIST_FREE(attrs, a) free(a)` | `tizen_core_imf_preedit_attrs_destroy(attrs, attrs_count)` |

### Callbacks
| Ecore_IMF | tizen-core-imf |
|---|---|
| `ecore_imf_context_event_callback_add(ctx,type,fn,d)` | `tizen_core_imf_context_add_event_cb(ctx, type, cb, user_data)` |
| `ecore_imf_context_event_callback_del(ctx,type,fn)` | `tizen_core_imf_context_del_event_cb(ctx, type, cb, user_data)` — pass the **same `user_data`** used at registration |
| `ecore_imf_context_input_panel_event_callback_add(ctx,type,fn,d)` | `tizen_core_imf_context_add_input_panel_event_cb(ctx, type, cb, user_data)` |
| `ecore_imf_context_input_panel_event_callback_del(ctx,type,fn)` | `tizen_core_imf_context_del_input_panel_event_cb(ctx, type, cb, user_data)` — same `user_data` as registration |

### Filter event (key/mouse)
| Ecore_IMF | tizen-core-imf |
|---|---|
| `ecore_imf_context_filter_event(ctx, type, ev)` (returns `Eina_Bool`) | `tizen_core_imf_context_filter_event(ctx, type, ev, &result)` (`bool *result`) |

Only `KEY_DOWN`/`KEY_UP`/`MOUSE_DOWN`/`MOUSE_UP` are accepted. For mouse events the
payload is currently not interpreted (only the type is forwarded to the IME module),
but the `event` pointer must still be non-`NULL`.

### Global input panel handler (new)
`tizen_core_imf_input_panel_handler_create(&handler)` / `..._destroy(handler)`;
`tizen_core_imf_add_global_input_panel_state_cb(handler, cb, ud)` /
`tizen_core_imf_del_global_input_panel_state_cb(handler, cb, ud)`;
`tizen_core_imf_get_global_input_panel_state(&state)`;
`tizen_core_imf_add_global_input_panel_geometry_cb(handler, cb, ud)` /
`tizen_core_imf_del_global_input_panel_geometry_cb(handler, cb, ud)`;
`tizen_core_imf_get_global_input_panel_geometry(int angle, &x, &y, &w, &h)`.
(The `del_global_*` functions used to take only the handler; they now take the same
callback and user data that were registered.)

## Callback signature changes

The **user-data pointer moves to the last parameter**, and the context is first.

```c
// Event callback (commit, preedit_changed, ...)
// Ecore:  void cb(void *data, Ecore_IMF_Context *ctx, void *event_info)
// tcore:  void cb(tizen_core_imf_context_h ctx, void *event_info, void *user_data)
typedef void (*tizen_core_imf_event_cb)(tizen_core_imf_context_h ctx, void *event_info, void *user_data);

// Input-panel event callback (state/language/geometry/keyboard-mode)
// Ecore:  void cb(void *data, Ecore_IMF_Context *ctx, int value)
// tcore:  void cb(tizen_core_imf_context_h ctx, int value, void *user_data)
typedef void (*tizen_core_imf_input_panel_event_cb)(tizen_core_imf_context_h ctx, int value, void *user_data);

// Retrieve-surrounding callback  (NOTE: returns void now, not Eina_Bool)
// Ecore:  Eina_Bool cb(void *data, Ecore_IMF_Context *ctx, char **text, int *cursor_pos)
// tcore:  void      cb(tizen_core_imf_context_h ctx, char **text, int *cursor_pos, void *user_data)
typedef void (*tizen_core_imf_retrieve_surrounding_cb)(tizen_core_imf_context_h ctx, char **text, int *cursor_pos, void *user_data);

// Global input-panel callbacks (no ctx)
typedef void (*tizen_core_imf_global_input_panel_state_cb)(tizen_core_imf_input_panel_state_e state, void *user_data);
typedef void (*tizen_core_imf_global_input_panel_geometry_cb)(int x, int y, int w, int h, void *user_data);
```

## Event payloads (`event_info`) — what each callback delivers

The event callback is `void cb(tizen_core_imf_context_h ctx, void *event_info, void *user_data)`.
`event_info` is an **opaque `void*`**; tizen-core-imf exposes a *typed accessor* for only
two cases. **Do not cast `event_info` to EFL `Ecore_IMF_Event_*` structs and do not
`#include <Ecore_IMF.h>`** — that does not compile in a tcore-only build (no `ecore-imf` on
the include path) and those structs are not part of the tcore contract. This is the single
most common build-breaking mistake when migrating IMF.

| Callback (`TIZEN_CORE_IMF_CALLBACK_*`) | What `event_info` is in tizen-core-imf | How to read it |
|---|---|---|
| `COMMIT` | `char *` — the committed UTF-8 string | `const char *s = (const char *)event_info;` (verified by the official sample; isf's backend passes a C string, `tcore_imcontext.cpp:842,1777`) |
| `PREEDIT_CHANGED` / `PREEDIT_START` / `PREEDIT_END` | unused — ignore `event_info` | call `tizen_core_imf_context_get_preedit_string(ctx, &str, &attrs, &n, &cursor)` |
| `DELETE_SURROUNDING` | **not a string** — a C++ struct pointer; **no typed getter/struct in the public C API** | see below |
| `SELECTION_SET` | **not a string** — a C++ struct pointer; **no typed getter/struct in the public C API** | see below |
| `COMMIT_CONTENT` | **not a string** — a C++ struct pointer; **no typed getter/struct in the public C API** | see below |
| `PRIVATE_COMMAND_SEND` / `TRANSACTION_START` / `TRANSACTION_END` | opaque `void*` — no typed accessor (isf's backend passes a `const char *` command for `PRIVATE_COMMAND_SEND` and `NULL` for `TRANSACTION_*`, `tcore_imcontext.cpp:1966,2081-2082`; the header documents no type) | handle field-free |

For `DELETE_SURROUNDING` (offset / n_chars), `SELECTION_SET` (start / end), and
`COMMIT_CONTENT` (content-uri / mime / description), tizen-core-imf 0.2.32 still provides
**no typed payload getter** (the header declares 83 functions; the only payload getters
are `tizen_core_imf_event_key_get_*` for key events and `tizen_core_imf_preedit_attr_get_*`
for preedit). The header only says `event_info` must not be released and is valid only
inside the callback (copy it to keep it). Therefore:

- If your migrated code only needs to know the event fired, handle it **without dereferencing
  `event_info`**.
- If you genuinely need those payload fields, the public API does not expose them in this
  version. Either **keep that one feature on Ecore behind `USE_TCORE_BACKEND`**, or coordinate
  with the IME/tcore-imf owners — **never fabricate a struct cast** (`(Ecore_IMF_Event_*)event_info`)
  to "read" them; it won't build and isn't a supported contract. **Do not cast it to
  `char *` either**: dali-adaptor HEAD does that for these three events and therefore reads
  garbage / emits offset 0, n_chars 0 (`input-method-context-impl-tcore-wl.cpp:1059-1081,
  1116-1164`) — a live regression against its Ecore backend.

What the payload really is (facts, for the report — not a recommendation): the backend
module (isf `tcore_immodule`, `tcore_imcontext.cpp:1856-1862`, `:1948-1953`, `:2126-2135`)
passes a pointer to `tizen_core_imf::ImfContext::EventDeleteSurrounding`
(`{ ImfContext *ctx; int offset; int n_chars; }`), `EventSelection`
(`{ ImfContext *ctx; int start; int end; }`) or `EventCommitContent`
(`{ ImfContext *ctx; std::string content_uri; std::string description; std::string mime_types; }`).
These C++ types are declared in `<tizen_core_imf_internal.h>` (`:425`, `:439`, `:453`), which
the devel package installs (`tizen-core-imf/CMakeLists.txt:108-112`) but which is an
internal, C++-only header with no stability promise; C code has no contract at all. A C++
module *can* include it and `static_cast<const tizen_core_imf::ImfContext::EventDeleteSurrounding *>(event_info)`
— that is an **option that must be reported** (it depends on the backend module's
behaviour, not on the public API), never the default. Even then do not read `->ctx`: isf
leaves it unset for `DELETE_SURROUNDING` and `COMMIT_CONTENT` (`tcore_imcontext.cpp:1856-1862`,
`:2126-2135`). The default stays: handle the event
without dereferencing, or keep that feature on Ecore.

```c
// CORRECT (compiles in tcore-only):
static void on_commit(tizen_core_imf_context_h ctx, void *event_info, void *user_data) {
    const char *s = (const char *)event_info;          // commit string
    if (s) entry_append(user_data, s);
}
static void on_delete_surrounding(tizen_core_imf_context_h ctx, void *event_info, void *user_data) {
    // No public typed payload in tizen-core-imf (checked up to 0.2.32) — do NOT cast to Ecore_IMF_Event_Delete_Surrounding.
    // Handle the notification, or keep this feature on ecore behind USE_TCORE_BACKEND if you need offset/n_chars.
}

// WRONG (will NOT compile in a tcore-only build, and is not a tcore contract):
//   #include <Ecore_IMF.h>
//   Ecore_IMF_Event_Delete_Surrounding *e = (Ecore_IMF_Event_Delete_Surrounding *)event_info;  // ✗
```

## Key-event filtering: build an event_key handle

Ecore filled an `Ecore_IMF_Event_Key_Down` struct directly. tcore builds an opaque
`tizen_core_imf_event_key_h` with setters, then frees it.

```c
tizen_core_imf_event_key_h key_ev = NULL;
tizen_core_imf_event_key_create(&key_ev);
tizen_core_imf_event_key_set_keyname(key_ev, keyname);
tizen_core_imf_event_key_set_key(key_ev, key);
tizen_core_imf_event_key_set_string(key_ev, string);
tizen_core_imf_event_key_set_compose(key_ev, compose);
tizen_core_imf_event_key_set_modifiers(key_ev, TIZEN_CORE_IMF_KEYBOARD_MODIFIERS_NONE);
tizen_core_imf_event_key_set_locks(key_ev, TIZEN_CORE_IMF_KEYBOARD_LOCKS_NONE);
tizen_core_imf_event_key_set_device_name(key_ev, dev_name);
tizen_core_imf_event_key_set_device_class(key_ev, TIZEN_CORE_IMF_DEVICE_CLASS_KEYBOARD);
tizen_core_imf_event_key_set_device_subclass(key_ev, TIZEN_CORE_IMF_DEVICE_SUBCLASS_NONE);
tizen_core_imf_event_key_set_keycode(key_ev, keycode);
tizen_core_imf_event_key_set_timestamp(key_ev, timestamp);

bool filtered = false;
tizen_core_imf_context_filter_event(ctx, TIZEN_CORE_IMF_EVENT_TYPE_KEY_DOWN, (void *)key_ev, &filtered);
tizen_core_imf_event_key_destroy(key_ev);
if (filtered) return;   // consumed by IMF
```

Full set/get pairs exist for: `keyname`, `key`, `string`, `compose`,
`device_name`, `modifiers`, `locks`, `device_class`, `device_subclass`,
`timestamp`, `keycode` (e.g. `tizen_core_imf_event_key_get_keycode(key_ev, &kc)`).

The sample hard-codes `NONE`; in real code convert the key event's
`tizen_core_wl_event_key_get_modifiers` mask bit by bit — the values differ
(dali `TcoreInputModifierToImfModifier` / `TcoreInputModifierToImfLock`,
`input-method-context-impl-tcore-wl.cpp:2112-2160`):

| `tizen_core_wl_modifier_e` bit | IMF value |
|---|---|
| `TIZEN_CORE_WL_MODIFIER_SHIFT` (0x0001) | `TIZEN_CORE_IMF_KEYBOARD_MODIFIERS_SHIFT` (1 << 2) |
| `TIZEN_CORE_WL_MODIFIER_CTRL` (0x0002) | `TIZEN_CORE_IMF_KEYBOARD_MODIFIERS_CTRL` (1 << 0) |
| `TIZEN_CORE_WL_MODIFIER_ALT` (0x0004) | `TIZEN_CORE_IMF_KEYBOARD_MODIFIERS_ALT` (1 << 1) |
| `TIZEN_CORE_WL_MODIFIER_WIN` (0x0008) | `TIZEN_CORE_IMF_KEYBOARD_MODIFIERS_WIN` (1 << 3) |
| `TIZEN_CORE_WL_MODIFIER_ALTGR` (0x080) | `TIZEN_CORE_IMF_KEYBOARD_MODIFIERS_ALTGR` (1 << 4) |
| `TIZEN_CORE_WL_LOCK_NUM` (0x0200) | `TIZEN_CORE_IMF_KEYBOARD_LOCKS_NUM` (1 << 0) |
| `TIZEN_CORE_WL_LOCK_CAPS` (0x0400) | `TIZEN_CORE_IMF_KEYBOARD_LOCKS_CAPS` (1 << 1) |
| `TIZEN_CORE_WL_LOCK_SCROLL` (0x0100) | `TIZEN_CORE_IMF_KEYBOARD_LOCKS_SCROLL` (1 << 2) |

## Enum mapping (verified members)

### Callback type (`tizen_core_imf_callback_type_e`)
`ECORE_IMF_CALLBACK_PREEDIT_START/END/CHANGED`, `COMMIT`, `DELETE_SURROUNDING`,
`SELECTION_SET`, `PRIVATE_COMMAND_SEND`, `COMMIT_CONTENT`, `TRANSACTION_START`,
`TRANSACTION_END` -> `TIZEN_CORE_IMF_CALLBACK_*` (same suffixes).

### Filter event type (`tizen_core_imf_event_type_e`)
`ECORE_IMF_EVENT_MOUSE_DOWN/UP` -> `TIZEN_CORE_IMF_EVENT_TYPE_MOUSE_DOWN/UP`;
`ECORE_IMF_EVENT_KEY_DOWN/UP` -> `TIZEN_CORE_IMF_EVENT_TYPE_KEY_DOWN/UP`.
**Removed:** `MOUSE_IN`, `MOUSE_OUT`, `MOUSE_MOVE`, `MOUSE_WHEEL`.

### Preedit type (`tizen_core_imf_preedit_type_e`)
`NONE`; `ECORE_IMF_PREEDIT_TYPE_SUB1/SUB2/SUB3` ->
`TIZEN_CORE_IMF_PREEDIT_TYPE_UNDERLINE/REVERSE/HIGHLIGHT`. `SUB4`–`SUB7` removed.

### Input panel layout (`tizen_core_imf_input_panel_layout_e`, non-contiguous values)
Prefix `TIZEN_CORE_IMF_INPUT_PANEL_LAYOUT_`: `NORMAL=0, NUMBER=1, EMAIL=2, URL=3, PHONENUMBER=4, IP=5, MONTH=6, NUMBERONLY=7,
PASSWORD=11, DATETIME=12, EMOTICON=13, VOICE=14`.
**Removed:** `INVALID`, `HEX`, `TERMINAL` (map `HEX`->`NUMBERONLY`,
`TERMINAL`->`NORMAL` if needed — but not on a wire to the IME, see the next note).

> **Values that cross a process boundary keep Ecore numbering.** The tcore IMF enums are
> renumbered or shortened (no layout 9/10; device subclass `REMOCON` is 1 here, 11 in
> Ecore — `efl/src/lib/ecore_imf/Ecore_IMF.h:502-516`). When a value is sent to the IME /
> panel over a protocol, keep the Ecore numeric values: isf keeps `HEX` = 9, `TERMINAL` = 10,
> the language mode 0/1 and the autofill hints 0x100…0xB00
> (`ism/modules/panelagent/wayland/isf_wsc_imf.h:30-55`) and had to fix the subclass
> numbering afterwards (isf `a69aab75`).

### Layout variation (`tizen_core_imf_layout_*_variation_e`, `tizen_core_imf.h:67-95`)
For `set/get_input_panel_layout_variation` (an `int`):
- `TIZEN_CORE_IMF_LAYOUT_NORMAL_VARIATION_NORMAL` = 0, `TIZEN_CORE_IMF_LAYOUT_NORMAL_VARIATION_FILENAME`,
  `TIZEN_CORE_IMF_LAYOUT_NORMAL_VARIATION_PERSON_NAME`.
- `TIZEN_CORE_IMF_LAYOUT_NUMBERONLY_VARIATION_NORMAL` = 0, `TIZEN_CORE_IMF_LAYOUT_NUMBERONLY_VARIATION_SIGNED`,
  `TIZEN_CORE_IMF_LAYOUT_NUMBERONLY_VARIATION_DECIMAL`, `TIZEN_CORE_IMF_LAYOUT_NUMBERONLY_VARIATION_SIGNED_AND_DECIMAL`.
- `TIZEN_CORE_IMF_LAYOUT_PASSWORD_VARIATION_NORMAL` = 0, `TIZEN_CORE_IMF_LAYOUT_PASSWORD_VARIATION_NUMBERONLY`.

### Input panel state (`tizen_core_imf_input_panel_state_e`)
Prefix `TIZEN_CORE_IMF_INPUT_PANEL_STATE_`: `SHOW=0, HIDE, WILL_SHOW`. (No `WILL_HIDE`.)

### Input panel event (`tizen_core_imf_input_panel_event_e`, non-contiguous)
Prefix `TIZEN_CORE_IMF_INPUT_PANEL_EVENT_`: `STATE=0, LANGUAGE=1, SHIFT_MODE=2, GEOMETRY=3, KEYBOARD_MODE=6`. (Ecore's
`CANDIDATE_PANEL_*` events removed.) Word order flips:
`ECORE_IMF_INPUT_PANEL_STATE_EVENT` -> `TIZEN_CORE_IMF_INPUT_PANEL_EVENT_STATE`.

### Other enums (same members, renamed prefix)
The prefix is `TIZEN_CORE_IMF_` in place of `ECORE_IMF_`; `{A,B}` lists the suffixes (every
full name is in [symbol-index.md](symbol-index.md)).
- Autocapital: `TIZEN_CORE_IMF_AUTOCAPITAL_TYPE_{NONE,WORD,SENTENCE,ALLCHARACTER}`.
- Return key: `TIZEN_CORE_IMF_INPUT_PANEL_RETURN_KEY_TYPE_{DEFAULT,DONE,GO,JOIN,LOGIN,NEXT,SEARCH,SEND,SIGNIN}`.
- Input hints (bitflags): `TIZEN_CORE_IMF_INPUT_HINTS_{NONE,AUTO_COMPLETE,SENSITIVE_DATA,MULTILINE,FULLSCREEN_MODE}`. `AUTOFILL_*` removed.
- BiDi: `TIZEN_CORE_IMF_BIDI_DIRECTION_{NEUTRAL,LTR,RTL}`.
- Keyboard mode: `ECORE_IMF_INPUT_PANEL_{HW,SW}_KEYBOARD_MODE` -> `TIZEN_CORE_IMF_INPUT_PANEL_KEYBOARD_MODE_{HW,SW}`.
- Align (9): `TIZEN_CORE_IMF_INPUT_PANEL_ALIGN_{TOP,MIDDLE,BOTTOM}_{LEFT,CENTER,RIGHT}`.
- Modifiers (bitflags): `TIZEN_CORE_IMF_KEYBOARD_MODIFIERS_{NONE,CTRL,ALT,SHIFT,WIN,ALTGR}`.
- Locks (bitflags): `TIZEN_CORE_IMF_KEYBOARD_LOCKS_{NONE,NUM,CAPS,SCROLL}`.
- Mouse flags (bitflags): `TIZEN_CORE_IMF_MOUSE_FLAGS_{NONE,DOUBLE_CLICK,TRIPLE_CLICK}`.
- Device class: `TIZEN_CORE_IMF_DEVICE_CLASS_{NONE,SEAT,KEYBOARD,MOUSE,TOUCH}` (PEN/POINTER/GAMEPAD removed).
- Device subclass: `TIZEN_CORE_IMF_DEVICE_SUBCLASS_{NONE,REMOCON,VIRTUAL_KEYBOARD,VIRTUAL_REMOCON,VIRTUAL_MOUSE}` — renumbered against Ecore (see the note above).

## Renamed since 0.2.16 (update code written against the older names)

| 0.2.16 name / signature | Current (0.2.32) |
|---|---|
| `tizen_core_imf_context_add_event_callback(ctx, type, cb, ud)` | `tizen_core_imf_context_add_event_cb(ctx, type, cb, ud)` |
| `tizen_core_imf_context_del_event_callback(ctx, type, cb)` | `tizen_core_imf_context_del_event_cb(ctx, type, cb, ud)` |
| `tizen_core_imf_context_add_input_panel_event_callback(ctx, type, cb, ud)` | `tizen_core_imf_context_add_input_panel_event_cb(ctx, type, cb, ud)` |
| `tizen_core_imf_context_del_input_panel_event_callback(ctx, type, cb)` | `tizen_core_imf_context_del_input_panel_event_cb(ctx, type, cb, ud)` |
| `tizen_core_imf_context_set_retrieve_surrounding_callback(ctx, cb, ud)` | `tizen_core_imf_context_set_retrieve_surrounding_cb(ctx, cb, ud)` |
| `tizen_core_imf_add_global_input_panel_state_callback(h, cb, ud)` | `tizen_core_imf_add_global_input_panel_state_cb(h, cb, ud)` |
| `tizen_core_imf_del_global_input_panel_state_callback(h)` | `tizen_core_imf_del_global_input_panel_state_cb(h, cb, ud)` |
| `tizen_core_imf_add_global_input_panel_geometry_callback(h, cb, ud)` | `tizen_core_imf_add_global_input_panel_geometry_cb(h, cb, ud)` |
| `tizen_core_imf_del_global_input_panel_geometry_callback(h)` | `tizen_core_imf_del_global_input_panel_geometry_cb(h, cb, ud)` |
| return type `tizen_core_imf_error_e` | `int` (same values; `tizen_core_imf_error_e x = f(...)` still compiles in C) |

The callback typedefs (`tizen_core_imf_event_cb`, `..._input_panel_event_cb`,
`..._retrieve_surrounding_cb`, `..._global_input_panel_state_cb`,
`..._global_input_panel_geometry_cb`) are unchanged.

## Removed APIs (no tcore equivalent — redesign or drop)

Module/canvas: `ecore_imf_context_available_ids_get`, `..._default_id_get`,
`..._info_by_id_get`, `..._info_get`, `ecore_imf_module_register`,
`..._client_canvas_set/get`. (IMF **backend modules** — the code that implements an
Ecore_IMF module, such as isf's immodule — are out of scope for this skill: a tcore IMF
backend is a C++ subclass of `tizen_core_imf::ImfContext` from `<tizen_core_imf_internal.h>`
loaded by `TCORE_IMF_INITIALIZE` / `TCORE_IMF_CREATE_CONTEXT` (`src/tizen-core-imf-cpp/plugin_loader.cc:42,49`).
Report such code instead of converting it.)
Input mode / prediction toggles: `..._input_mode_set/get`,
`..._prediction_hint_hash_set/del/get`. (`..._prediction_allow_set/get` is emulated via the
`AUTO_COMPLETE` hint — see the Properties table.)
Input panel language mode: `..._input_panel_language_set/get` (keep the value locally —
see the Properties table).
Preedit/cursor: `..._use_preedit_set`, `..._cursor_location_set`.
Selection: `..._retrieve_selection_callback_set`, `..._selection_get`.
Candidate panel: `..._candidate_panel_geometry_get` and `CANDIDATE_PANEL_*` events.
Show-on-demand: `..._input_panel_show_on_demand_set/get`.
Deprecated `*_event_add` helpers, `ecore_imf_context_show/hide`,
`control_panel_show/hide`, and module-internal `_new`/`_data_set`/`_data_get`.

## Worked example (commit + preedit + key filter)

```c
#include <tizen_core_imf.h>

static void on_commit(tizen_core_imf_context_h ctx, void *event_info, void *user_data) {
    MyEntry *en = user_data;
    const char *s = event_info;                 // committed UTF-8 string
    if (s) entry_append(en, s);
}

static void on_preedit_changed(tizen_core_imf_context_h ctx, void *event_info, void *user_data) {
    MyEntry *en = user_data;
    char *str = NULL; int cursor = 0, n = 0;
    tizen_core_imf_preedit_attr_h *attrs = NULL;
    tizen_core_imf_context_get_preedit_string(ctx, &str, &attrs, &n, &cursor);
    for (int i = 0; i < n; i++) {
        tizen_core_imf_preedit_type_e t; unsigned int a, b;
        tizen_core_imf_preedit_attr_get_preedit_type(attrs[i], &t);
        tizen_core_imf_preedit_attr_get_start_index(attrs[i], &a);
        tizen_core_imf_preedit_attr_get_end_index(attrs[i], &b);
        /* apply styling t over [a,b) */
    }
    entry_set_preedit(en, str, cursor);
    if (attrs) tizen_core_imf_preedit_attrs_destroy(attrs, n);
    free(str);
}

void setup(MyEntry *en, void *window) {
    tizen_core_imf_init();
    tizen_core_imf_context_create(&en->ctx);
    tizen_core_imf_context_set_client_window(en->ctx, window);
    tizen_core_imf_context_add_event_cb(en->ctx, TIZEN_CORE_IMF_CALLBACK_COMMIT, on_commit, en);
    tizen_core_imf_context_add_event_cb(en->ctx, TIZEN_CORE_IMF_CALLBACK_PREEDIT_CHANGED, on_preedit_changed, en);
    tizen_core_imf_context_set_input_panel_layout(en->ctx, TIZEN_CORE_IMF_INPUT_PANEL_LAYOUT_NORMAL);
    tizen_core_imf_context_focus_in(en->ctx);
}

void teardown(MyEntry *en) {
    // del_* must pass the same user_data that was registered (en), or nothing is removed.
    tizen_core_imf_context_del_event_cb(en->ctx, TIZEN_CORE_IMF_CALLBACK_COMMIT, on_commit, en);
    tizen_core_imf_context_del_event_cb(en->ctx, TIZEN_CORE_IMF_CALLBACK_PREEDIT_CHANGED, on_preedit_changed, en);
    tizen_core_imf_context_destroy(en->ctx);
    tizen_core_imf_shutdown();
}
```
