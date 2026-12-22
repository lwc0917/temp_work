# Pitfalls, gotchas, and outdated-doc corrections

> Verified against tizen-core 0.4.9, tizen-core-imf 0.2.32, tizen-core-wl 0.2.20 (branch `tizen`, 2026-12-15). The tcore libraries are still `since_tizen 11.0` and their public API **did change** between the previous revision of this skill (tizen-core-imf 0.2.16 / tizen-core-wl 0.1.37) and now — renamed functions, `int` return types, extra parameters. See "API changes since the previous skill revision" below. A "does not exist / no equivalent" claim can also loosen when a release *adds* an API, so if you have the devel headers reachable, those notes are worth a quick grep.

The migration guides, blog posts, and early reference patches floating around
contain symbols and signatures that **do not match the real API**. This file
lists the traps. The rule throughout: **this skill is the contract — use the
symbols exactly as given here, and never substitute a name from an old
guide/patch.** (You won't have the headers; you don't need them.)

## Symbols that do NOT exist (seen in docs/patches — do not use)

| Bogus / outdated symbol | Reality |
|---|---|
| `tizen_core_wl_get_connected_display(name, &disp)` | No such function. Use `tizen_core_wl_display_create` + `tizen_core_wl_display_connect`; handles to the same display share one connection by default (display cache, `tizen_core_wl_display_set_use_cache`). Prefer one process-wide handle ("Display ownership and teardown" in ecore-wl2.md). |
| `tizen_core_wl_window_send_rotation_change_request(...)` | Only `tizen_core_wl_window_send_rotation_change_done(window, rot)` exists. Drive rotation with `..._set_rotation_angle` / `..._set_preferred_rotation_angle`. |
| `tizen_core_wl_display_set_tizen_core(disp, core)` | Not present. Only `..._set_use_cache(disp, bool)`. |
| `tizen_core_imf_context_init()` / `tizen_core_imf_context_shutdown()` | The real names are `tizen_core_imf_init()` / `tizen_core_imf_shutdown()`. |
| `tizen_core_wl_egl_window_destory` (sic), `tizen_core_wl_window_set_baground_blur` (sic), `tizen_core_wl_display_get_default_get()` | Typos copied from a guide. Real: `tizen_core_wl_egl_window_destroy`, `tizen_core_wl_window_set_background_blur`, `tizen_core_wl_display_get_default_seat`. |
| `tizen_core_wl_window_set_keygrab(win, key, mode)` / `tizen_core_wl_window_unset_keygrab(...)` | **No singular keygrab setter/unsetter.** Keygrab is always list-based: build `tizen_core_wl_keygrab_info_h` items with `tizen_core_wl_keygrab_info_create(key, mode, &info)`, collect into a `GList*`, then `tizen_core_wl_window_set_keygrab_list(win, list)` (or `tizen_core_wl_window_set_keygrab_list_with_cb`, or display-level `tizen_core_wl_display_set_keygrab_list`). **Setting a new list does not release the keys of the previous one.** To "unset", call `tizen_core_wl_window_set_keygrab_list(win, NULL)` (ungrabs the list last set on that window), then set the remaining keys again — see "Keygrab" in ecore-wl2.md. |
| `tizen_core_wl_event_input_base_get_modifiers(ev, ...)` / `tizen_core_wl_event_input_base_get_position(ev, ...)` | **Not on input_base.** `input_base` only exposes `get_type/get_window/get_timestamp/get_device_identifier`. Modifiers/position live on the **specific** event: `tizen_core_wl_event_key_get_modifiers`, `tizen_core_wl_event_mouse_button_get_modifiers` / `tizen_core_wl_event_mouse_button_get_position`, `tizen_core_wl_event_mouse_move_get_position`, and for `MOUSE_IN`/`MOUSE_OUT` `tizen_core_wl_event_mouse_io_get_position` / `tizen_core_wl_event_mouse_io_get_modifiers`. Read them from the concrete key/mouse event, not the base. |

## API changes since the previous skill revision (code written against 0.2.16 / 0.1.37)

| Old (no longer links) | Current |
|---|---|
| `tizen_core_imf_*_callback` (add/del event, add/del input-panel event, set retrieve-surrounding, add/del global state/geometry) | `tizen_core_imf_*_cb` — same stem, `_callback` -> `_cb` |
| `tizen_core_imf_context_del_event_callback(ctx, type, cb)` (3 args) | `tizen_core_imf_context_del_event_cb(ctx, type, cb, user_data)` (4 args) |
| `tizen_core_imf_del_global_input_panel_{state,geometry}_callback(handler)` | `tizen_core_imf_del_global_input_panel_{state,geometry}_cb(handler, cb, user_data)` |
| `void *tizen_core_wl_egl_window_native_get(egl)` | `tizen_core_wl_egl_window_get_native_egl_window(egl, &native)` |
| `tizen_core_wl_display_find_window_by_wl_surface` | `tizen_core_wl_display_private_find_window_by_wl_surface` (`<tizen_core_wl_internal.h>`) |
| `tizen_core_wl_subsurface_get_native_surface` / `_place_above` / `_place_below`, `tizen_core_wl_video_shell_surface_get_native_surface` | `..._private_...` variants in `<tizen_core_wl_internal.h>` |
| `tizen_core_wl_window_get_preferred_buffer_transform_get` | `tizen_core_wl_window_get_preferred_buffer_transform` |
| `..._to_interactive_move_done` / `..._to_interactive_resize_done` (+ their getters) | `tizen_core_wl_event_window_base_to_interactive_done` + `tizen_core_wl_event_window_interactive_done_get_angle/get_geometry` |
| `tizen_core_wl_data_drag_action` | `tizen_core_wl_data_drag_action_e` |
| `TIZEN_CORE_WL_ERROR_NOT_SUPPORTED` | `TIZEN_CORE_WL_ERROR_PROTOCOL_NOT_SUPPORTED` |
| `tizen_core_wl_event_send_event(ev, data, type, free_cb)` | `tizen_core_wl_event_send_event(ev, data, type, free_cb, user_data)` |
| `tizen_core_wl_keygrab_result_cb(struct wl_surface *, ...)` | `tizen_core_wl_keygrab_result_cb(tizen_core_wl_window_h, ...)` |
| functions returning `tizen_core_imf_error_e` / `tizen_core_wl_error_e` (and `void keygrab_info_destroy`) | all return `int` with the same error values |

A link error on one of the old names is not a missing library — rename the call.

## Signature/shape changes that bite

1. **IMF `del_*` functions take the registration's `user_data`.**
   `tizen_core_imf_context_del_event_cb(ctx, type, callback, user_data)` — 4 args;
   only the registration whose type, callback **and** user data all match is removed.
   Early patches used a 2-arg form and the 0.2.16 API had a 3-arg form; both are wrong
   now. Same for `del_input_panel_event_cb` and the `del_global_*_cb` functions.

2. **IMF preedit attrs are a handle array + getters**, not a struct array.
   `get_preedit_string(ctx, &str, &attrs, &count, &cursor)` outputs
   `tizen_core_imf_preedit_attr_h *attrs`; read with
   `tizen_core_imf_preedit_attr_get_preedit_type/start_index/end_index`; free with
   `tizen_core_imf_preedit_attrs_destroy(attrs, count)`. Do not dereference
   `attrs[i]` as a struct.

3. **Callback user-data moves to the LAST parameter** everywhere.
   - IMF event cb: `(ctx, void *event_info, void *user_data)`.
   - IMF retrieve-surrounding cb now returns **`void`** (not `Eina_Bool`):
     `(ctx, char **text, int *cursor_pos, void *user_data)`.
   - WL event cb returns **`void`**: `(void *event, tizen_core_wl_event_type_e, void *user_data)`.
   - WL filter cb returns `bool`.
   A naive cast of an old `(void *data, int type, void *event)` Ecore callback to
   the new type compiles but passes the wrong pointers — fix the bodies.

4. **Error-code + out-param, not direct return.** `x = tizen_core_..._get(...)`
   will not compile. Every getter is `tizen_core_..._get(..., &x)` returning an
   `int` error code. Check the return; `TIZEN_CORE_*_ERROR_NONE == 0`.

5. **Timer interval is milliseconds** (`unsigned int`), where `ecore_timer_add`
   took seconds (`double`). Multiply by 1000.

6. **`tizen_core_wl_window_commit` dropped the flush boolean**; geometry "sync"
   serial args are gone — call `set_geometry` then `commit`.

7. **Native wl_surface / wl_display**: public `tizen_core_wl_window_get_native_surface`
   / `tizen_core_wl_display_get_native_display` return `void *` typedefs you cast to
   `struct wl_surface *` / `struct wl_display *`. The typed accessors
   `tizen_core_wl_window_private_get_wl_surface` /
   `tizen_core_wl_display_private_get_wl_display` remain in
   `<tizen_core_wl_internal.h>`. The `_private_` names are real, exported names.

8. **Window id is gone.** No `tizen_core_wl_window_id_get`. Compare opaque
   `tizen_core_wl_window_h` handles, or use `tizen_core_wl_window_get_resource_id`
   (public) / `tizen_core_wl_window_private_get_resource_id` for a numeric id. These
   are two different ids in Ecore: `ecore_wl2_window_id_get` is a client-local counter
   (`efl/src/lib/ecore_wl2/ecore_wl2_window.c:1494,1506`), so map it to a counter you
   keep yourself; only `ecore_wl2_window_resource_id_get` (`:4967`, the compositor's
   resource id) maps to `tizen_core_wl_window_get_resource_id`.

9. **Event type enum values are runtime-generated.** Map `ECORE_WL2_EVENT_*` to
   `TIZEN_CORE_WL_EVENT_*` by **name**; never hardcode or compare numeric ids.

10. **One Ecore call often becomes several tcore calls** (window create, input
    region build, resize+commit, keygrab list, DPI/transform). Don't expect a 1:1
    line replacement.

## Emulated-behavior & changed-contract traps (highest-risk — review these hardest)

These are the spots where there is **no 1:1 mapping** and you must synthesize
behavior. Empirically this is where conversions break, so review them carefully.

1. **Auto-destroy double-remove.** When a timer/idle callback returns `false`,
   tcore destroys the source itself. Do **not** also call `tizen_core_remove_source`
   on that handle — that's a stale-handle double-remove. Only null your bookkeeping
   pointer. **But** tcore destroys only the source that invoked the callback: if the
   callback restarted the timer (new source) and then returns `false`, remove the new
   source yourself or it leaks with a dangling `this` (dali-adaptor `0187b67cb`). (See
   ecore-mainloop.md "Auto-destroy contract".)
2. **Freeze/thaw via a nulled handle.** Emulating `ecore_timer_freeze/thaw` by
   nulling the source handle on pause and then guarding resume with
   `if (handle != NULL)` means resume can **never** fire. Use a dedicated
   `bool mPaused` flag. Ecore resumed with the *remaining* time; a plain re-add restarts
   the full interval. (See ecore-mainloop.md "Freeze / thaw".)
3. **Native handle vs numeric id.** `tizen_core_imf_context_set_client_window`
   wants a **pointer to the native window** (`tizen_core_wl_window_h`; the header
   documents no contract for an `Ecore_Wl2_Window*`). Legacy EFL DALi passed a numeric window id
   cast to `void*` — do **not** carry that over; passing an int-as-pointer gives the
   IME a bogus address. There is no `tizen_core_wl_window_id_get`; use the native
   handle (or `tizen_core_wl_window_private_get_resource_id` if you need a number
   for something else, not for the client window).
4. **Forgetting the internal headers exist.** Some real functions live only in
   `*_internal.h`, not the main header — so "it's not in the main header" is *not*
   proof of "no equivalent." This skill already folds the relevant ones into its
   tables; e.g. idle-enterer priority ordering is
   `tizen_core_add_idle_job_with_priority(core, TIZEN_CORE_PRIORITY_UI, ...)` from
   `<tizen_core_internal.h>` (real, just not in the main header). Trust the skill's
   tables here rather than assuming absence, and grep
   [symbol-index.md](symbol-index.md), which lists the internal headers too.
5. **fd error mask too narrow.** Test returned poll events against
   `_ERR | _HUP | _NVAL`, not just `_ERR`, or hung-up/invalid fds are missed.
6. **Comment/code drift.** If you write a comment describing the intended mapping,
   make the code match it — a correct-looking comment over wrong code is worse than
   no comment (it fools the reviewer).
7. **Source removal is not a barrier.** `tizen_core_remove_source` may return while
   that source's callback is still running on another thread; keep the callback's
   user data alive until the callback has finished (don't free it right after
   `remove_source`).
8. **Mouse in/out read with the wrong getters.** `MOUSE_IN`/`MOUSE_OUT` payloads are
   mouse_io events: `tizen_core_wl_event_mouse_button_*` / `tizen_core_wl_event_mouse_move_*`
   getters return `TIZEN_CORE_WL_ERROR_INVALID_PARAMETER` on them (they check the event
   type, `tizen_core_wl_event.c:717`), so an unchecked call leaves the position at (0,0).
   Use `tizen_core_wl_event_mouse_io_get_position` / `_get_modifiers` (dali-adaptor
   `9c0ce56a3`).
9. **Listeners are display-wide.** `tizen_core_wl_display_get_event` returns one event
   object per connected core (`tizen_core_wl_event.c:183`), so every listener sees the
   events of every window on that connection. Filter by window in each callback
   (`tizen_core_wl_event_input_base_get_window` / `tizen_core_wl_event_window_base_get_window`
   compared with your own window) — see "Display ownership and teardown" in ecore-wl2.md.
10. **Blocked signals stay blocked.** tizen-core handles SIGPIPE, SIGALRM, SIGCHLD,
   SIGUSR1/2, SIGHUP, SIGQUIT, SIGINT, SIGTERM, but `tizen_core_init()` no longer
   unblocks them. If your process (or a library before you) blocked them, unblock them
   yourself or tizen-core will not receive them.
11. **Window taken from an Ecore_Evas / Elementary object.** Code that gets its
   window via `evas_object_evas_get` -> `ecore_evas_ecore_evas_get` ->
   `ecore_evas_wayland2_window_get` (or `elm_win_wl_window_get`) has **no** way to
   obtain a `tizen_core_wl_window_h`: the window belongs to out-of-scope EFL. Casting
   the `Ecore_Wl2_Window *`, or looking its `wl_surface` up with
   `tizen_core_wl_display_private_find_window_by_wl_surface` (which only searches
   tcore-created windows), does not work. Leave a `MIGRATION-GAP` comment saying the
   window owner must provide the `tizen_core_wl_window_h`, and keep the path on Ecore
   (see "Window owned by Ecore_Evas / Elementary" in ecore-wl2.md). When the
   `Evas` / `Ecore_Evas` / `Evas_Object` is a parameter of the module's own API,
   recommend an added variant that takes a `tizen_core_wl_window_h` instead — the
   caller has the window; the EFL object was only a way to pass it.

## Lossy / collapsed mappings (re-derive semantics, don't assume)

- `maximized_set/get` + `fullscreen_set/get` collapse into
  `set_state`/`get_state` with `tizen_core_wl_window_state_e`.
- `keygrab_set/unset/list_set/list_unset` collapse into
  `tizen_core_wl_window_set_keygrab_list(win, GList*)`; "unset" is
  `set_keygrab_list(win, NULL)` followed by setting the remaining keys again. A global
  grab (`ecore_wl2_window_keygrab_set(NULL, …)`) is `tizen_core_wl_display_set_keygrab_list`.
- horizontal/vertical keyboard-repeat functions collapse into one
  `set_keyboard_repeat(seat, type, rate, delay)` with a type selector.
- IMF layout `HEX`/`TERMINAL` and preedit `SUB4..SUB7` have no equivalent.
- **Values that cross a process boundary keep Ecore numbering.** The tcore IMF enums are
  renumbered (layout has no 9/10, device subclass `REMOCON` is 1 where Ecore has 11). When
  a value goes to the IME / panel over a protocol, keep the Ecore numeric values on the
  wire — isf keeps `HEX=9`, `TERMINAL=10`, the language mode 0/1 and the autofill hints
  `0x100…` (`ism/modules/panelagent/wayland/isf_wsc_imf.h:30-55`) and fixed the subclass
  numbering in `a69aab75`.
- Device class/subclass enums are reduced — Ecore's PEN/GAMEPAD/POINTER/FINGER and
  friends collapse; some events expose only a `dev_identifier` string, so device
  class may need to be inferred.
- The `ECORE_WL2_EVENT_POINTER_CONSTRAINTS` event splits into
  `TIZEN_CORE_WL_EVENT_POINTER_LOCKED` and `TIZEN_CORE_WL_EVENT_POINTER_CONFINED`.

## Ownership / memory

- Out-param `char **` (owned): `free()` it. Out-param `const char **` (borrowed):
  do not free.
- `GList *` / array out-params: **ownership differs per getter** — some lists are
  `g_list_free`, one is `g_list_free_full(list, free)`, one must not be freed at all,
  and the string arrays need their elements freed first. Use the per-getter table
  "List and array ownership" in ecore-wl2.md; do not apply one rule to all.
- `tizen_core_imf_context_get_input_panel_data` and `get_preedit_string` **allocate**
  — free the buffer/array (attrs via `tizen_core_imf_preedit_attrs_destroy`).
- `tizen_core_wl_keygrab_info_h` must be destroyed (`tizen_core_wl_keygrab_info_destroy`,
  returns `int`); regions via `tizen_core_wl_display_destroy_region`; screen-list
  arrays freed by the caller.
- Base events: after a successful `tizen_core_event_emit`, the object is freed —
  don't destroy it. After `tizen_core_add_event`, the core owns the event handle.

## Things the reference patch did that you should NOT copy verbatim

The dali-adaptor `[DontMerge]` reference patches are useful for *patterns* but were
WIP and predate the current API. They contain: `dlsym(RTLD_DEFAULT, ...)` runtime
lookups for functions that are now in the headers (resolve them at link time
instead); the wrong `tizen_core_imf_context_init/shutdown` names; a 2-arg IMF
`del_event_callback` (now `del_event_cb` with 4 args); a `tizen_core_imf_preedit_attr_s` struct-array; a
`send_rotation_change_request` call; and several `#if 0`/stubbed event handlers and
in-diff compile bugs. Use them to understand *how* a subsystem is restructured, not
as a source of API names. For names, reconcile against this skill's tables (not the
patches).

## When an API genuinely has no tcore equivalent

Decide explicitly, per call site:
1. **Drop** the feature (if the platform no longer supports it).
2. **Re-implement on raw Wayland** using the native handles from
   `<tizen_core_wl_internal.h>`. Note each accessor is scoped to its own handle
   type: `tizen_core_wl_display_private_get_wl_display(display, &wl_display)`,
   `tizen_core_wl_window_private_get_wl_surface(window, &wl_surface)`, and
   `tizen_core_wl_seat_private_get_wl_seat(seat, &wl_seat)` (seat-scoped, not
   display-scoped). Also
   `int tizen_core_wl_display_private_bind_interface(tizen_core_wl_display_h display, const char *interface, uint32_t min_version, const struct wl_interface *wl_interface, void **data)`
   (`tizen_core_wl_internal.h:265`) to bind a global the compositor advertises — what
   dali (`zwp_input_panel_v1`, `wl_output`) and isf (`zwp_text_input_manager_v3`) use in
   place of `ecore_wl2_display_registry_get/globals_get`.
3. **Keep that path on Ecore** behind the `USE_TCORE_BACKEND` flag during a staged
   migration.

Mark the call site with a `MIGRATION-GAP` comment naming the Ecore API and the
option chosen, and list it in the final report (SKILL.md, Step 7). If the gap
affects a main feature, report it before editing (SKILL.md, Step 1).

Never invent a plausible-looking `tizen_core_*` name to fill the gap.
