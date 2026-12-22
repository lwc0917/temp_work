# Ecore_Wl2 -> tizen-core-wl

> Verified against tizen-core-wl **0.2.20** (commit `3611272`, branch `tizen`, 2026-12-15; 256 functions in `tizen_core_wl.h`). This file is the verified contract, so you don't need the tcore headers to use it.
>
> **API changed since 0.1.37 (the previous revision of this skill).** All functions now
> return `int`; several native-resource accessors were renamed or moved to the internal
> header; the interactive move/resize-done event handles were merged; drag action became
> `tizen_core_wl_data_drag_action_e`; `TIZEN_CORE_WL_ERROR_NOT_SUPPORTED` was replaced.
> See "Renamed / changed since 0.1.37" at the end of this file.

Header: `<tizen_core_wl.h>` (native-handle bridge: `<tizen_core_wl_internal.h>`).
pkg-config: `tizen-core-wl` (Requires `tizen-core`, `wayland-client`, `glib-2.0`).
Library: `libtizen-core-wl.so`. since_tizen 11.0. The public headers no longer carry
`EXPORT_API` (only `<tizen_core_wl_internal.h>` still does).
The main header declares 256 functions; this file maps the surface apps actually
use. For a symbol not mapped here, grep [symbol-index.md](symbol-index.md) (every
function, enum and callback typedef of all tcore headers, with its exact prototype). If
it is not there either, it does not exist — don't derive a name from the naming
convention, and don't reach for an old-guide symbol from [pitfalls.md](pitfalls.md).

Every function returns an `int` error code (a `tizen_core_wl_error_e` value) and
delivers results through out-params — **no exceptions** any more (the old
`void *`-returning `egl_window_native_get` is gone, and `keygrab_info_destroy` now
returns `int` too).

`tizen_core_wl_error_e`: `TIZEN_CORE_WL_ERROR_NONE`, `TIZEN_CORE_WL_ERROR_INVALID_PARAMETER`,
`TIZEN_CORE_WL_ERROR_OUT_OF_MEMORY`, `TIZEN_CORE_WL_ERROR_PERMISSION_DENIED`,
`TIZEN_CORE_WL_ERROR_NOT_CONNECTED`, `TIZEN_CORE_WL_ERROR_NO_RESOURCE_AVAILABLE`,
`TIZEN_CORE_WL_ERROR_PROTOCOL_NOT_SUPPORTED`
(= `TIZEN_ERROR_PROTOCOL_NOT_SUPPORTED`; replaces the removed `TIZEN_CORE_WL_ERROR_NOT_SUPPORTED`).

> **Questions and issues:** Please register any questions or issues related to tizen-core-wl on the issue board linked below.
> (in-house issue board; the link is in the in-house copy of this skill)

## Handle and type mapping

| Ecore_Wl2 | tizen-core-wl |
|---|---|
| `Ecore_Wl2_Display *` | `tizen_core_wl_display_h` |
| `Ecore_Wl2_Window *` | `tizen_core_wl_window_h` — only for windows the module creates itself; a window taken from an `Ecore_Evas` / Elementary has no tcore handle, see [Window owned by Ecore_Evas / Elementary](#window-owned-by-ecore_evas--elementary-no-tcore-equivalent--leave-a-migration-gap-comment) |
| `Ecore_Wl2_Input *` | `tizen_core_wl_seat_h` (renamed Input -> Seat) |
| `Ecore_Wl2_Output *` | `tizen_core_wl_output_h` |
| `Ecore_Wl2_Screen *` | `tizen_core_wl_screen_h` |
| `Ecore_Wl2_Offer *` | `tizen_core_wl_data_offer_h` |
| (DnD/clipboard on Input) | `tizen_core_wl_data_h` (from the seat) |
| EGL window (raw `wl_egl_window`) | `tizen_core_wl_egl_window_h` |
| input region (coords / `Eina_Rectangle`) | `tizen_core_wl_region_h` + `tizen_core_wl_rect_s {int x,y,w,h;}` |
| keygrab info struct | `tizen_core_wl_keygrab_info_h` |
| input device | `tizen_core_wl_input_device_h` |
| `Ecore_Wl2_Event_* *` (public structs) | opaque `tizen_core_wl_event_*_h` + getter functions |
| `Eina_List *` (lists) | `GList *` |

## Top corrections (verified — older guides/patches are wrong here)

| Wrong (in docs / early dali patch) | Correct (verified in header) |
|---|---|
| `tizen_core_wl_get_connected_display(name, &disp)` | **does not exist** — use `tizen_core_wl_display_create(&disp)` + `tizen_core_wl_display_connect(disp, name)`; handles that connect to the same display share one connection by default (display cache, `tizen_core_wl_display_set_use_cache`). Better: one display handle per process, see [Display ownership and teardown](#display-ownership-and-teardown) |
| `tizen_core_wl_window_send_rotation_change_request(...)` | **does not exist** — only `tizen_core_wl_window_send_rotation_change_done(window, rot)`; to drive rotation use `..._set_rotation_angle` / `..._set_preferred_rotation_angle` |
| `tizen_core_wl_display_set_tizen_core(disp, core)` | **does not exist** — only `..._set_use_cache` |
| `tizen_core_wl_window_surface_get(win)` / `ecore_wl2_window_surface_get` | public `tizen_core_wl_window_get_native_surface(win, &native)` (cast to `struct wl_surface *`), or `tizen_core_wl_window_private_get_wl_surface(win, &surface)` in `<tizen_core_wl_internal.h>` |
| `tizen_core_wl_display_get(disp)` for native `wl_display` | public `tizen_core_wl_display_get_native_display(disp, &native)` (cast to `struct wl_display *`), or `tizen_core_wl_display_private_get_wl_display(disp, &wl)` in `<tizen_core_wl_internal.h>` |
| `tizen_core_wl_egl_window_native_get(egl)` (returned `void *`) | **removed** — `tizen_core_wl_egl_window_get_native_egl_window(egl, &native)` |
| `tizen_core_wl_display_find_window_by_wl_surface(...)` | **moved** — `tizen_core_wl_display_private_find_window_by_wl_surface(disp, surface, &win)` in `<tizen_core_wl_internal.h>` |

## Init / display / connection

```c
// Ecore_Wl2
ecore_wl2_init();
Ecore_Wl2_Display *disp = ecore_wl2_display_connect(NULL);
// ...
ecore_wl2_display_disconnect(disp);
ecore_wl2_shutdown();

// tizen-core-wl (create + connect are separate steps)
tizen_core_wl_init();
tizen_core_wl_display_h disp = NULL;
tizen_core_wl_display_create(&disp);
tizen_core_wl_display_connect(disp, NULL);          // NULL = default ("wayland-0")
// ...
tizen_core_wl_display_disconnect(disp);
tizen_core_wl_display_destroy(disp);                // must also destroy the handle
tizen_core_wl_shutdown();
```

| Ecore_Wl2 | tizen-core-wl |
|---|---|
| `ecore_wl2_init()` / `ecore_wl2_shutdown()` | `tizen_core_wl_init()` / `tizen_core_wl_shutdown()` |
| `ecore_wl2_display_connect(name)` | `tizen_core_wl_display_create(&disp)` + `tizen_core_wl_display_connect(disp, name)` |
| `ecore_wl2_display_disconnect(disp)` | `tizen_core_wl_display_disconnect(disp)` + `tizen_core_wl_display_destroy(disp)` |
| `ecore_wl2_display_flush(disp)` | `tizen_core_wl_display_flush(disp)` |
| `ecore_wl2_display_sync(disp)` | `tizen_core_wl_display_sync(disp)` |
| `ecore_wl2_display_inputs_get(disp)` | `tizen_core_wl_display_get_seat_list(disp, &GList)` |
| `ecore_wl2_display_window_list_get(disp)` | `tizen_core_wl_display_get_window_list(disp, &GList)` |
| `ecore_wl2_display_window_find_by_surface(disp,s)` | `tizen_core_wl_display_private_find_window_by_wl_surface(disp, surface, &win)` (`<tizen_core_wl_internal.h>`) |
| `ecore_wl2_display_screens_get(disp)` | `tizen_core_wl_display_get_screen_list(disp, &screens, &num)` |
| `ecore_wl2_display_keymap_unload(disp)` | `tizen_core_wl_display_keymap_unload(disp)` |
| `ecore_wl2_connected_display_get(name)` | *(no direct API)* — keep one process-wide display handle and hand it out (see [Display ownership and teardown](#display-ownership-and-teardown)); this is what dali-adaptor ended up with |
| `ecore_wl2_display_globals_get/registry_get/compositor_get/shm_get` | *(removed)* — bind a global with `tizen_core_wl_display_private_bind_interface` (internal, below); `tizen_core_wl_display_private_get_wl_shm` for shm |

## Display ownership and teardown

What the header and the real ports show (tizen-core-wl 0.2.20; dali-adaptor `8b2383227`,
`c5713307a`, `0187b67cb`):

- **One display handle per process (or per loop thread), owned by one component and handed
  out.** dali-adaptor first gave every window its own display, then moved to one shared
  handle, then to a single display owned by its window system, which notifies observers
  (windows, clipboard, DnD) to release their resources before it disconnects
  (`window-system-tcore-wl.cpp:170-196`). The display cache (on by default) makes several
  handles share one connection, and the 0.2.20 header says those handles are equal and can
  be disconnected/destroyed in any order (`tizen_core_wl_display_destroy` /
  `_disconnect` remarks, `tizen_core_wl.h:1293`, `:1397`) — but a single owner is simpler
  to tear down correctly.
- **A listener sees only the windows of its own connection.** Window events go to the
  listeners registered on a display handle that shares the window's connection. A handle
  connected after `tizen_core_wl_display_set_use_cache(disp, false)` is a separate
  connection (`tizen_core_wl_display.c`, connect: "always allocate if use_cache is
  false") with its own windows and events. So do not rely on another library's listeners
  for your windows. Example: app-core's tcore `AppCoreMultiWindowBase` connects uncached
  (`app-core-multi-window-tcore-cpp/tcore_handler_private.cc`), so its
  `OnShow` / `OnHide` / `OnLower` / `OnVisibility` hooks do not fire for windows that DALi
  or your own code created on the cached connection; with the Ecore version they did,
  because Ecore events were process-wide. Register your own listeners for the events the
  original handlers received.
- **Connect on a thread that has a tizen-core context** — `display_connect` attaches its
  event source to `tizen_core_find_from_this_thread()` (remark above `:1356`). See "Who
  owns the loop" in [ecore-mainloop.md](ecore-mainloop.md).
- **Listeners are display-wide.** `tizen_core_wl_display_get_event` returns one event
  object per connected core (library source `tizen_core_wl_event.c:183`), so a listener
  registered for one window also receives every other window's events. In each callback,
  read the event's window (`tizen_core_wl_event_input_base_get_window` for input events,
  `tizen_core_wl_event_window_base_get_window` for `WINDOW_*` events) and return early if it
  is not yours — dali does this in every handler.
- **Teardown order** (header: windows must be destroyed before their display is
  disconnected or destroyed; dali `ReleaseNativeResources`, `window-base-tcore-wl.cpp:999-1077`):
  1. `tizen_core_wl_event_remove_listener` for every listener of this window, and destroy
     any proxy you bound with `tizen_core_wl_display_private_bind_interface`;
  2. `tizen_core_wl_egl_window_destroy` (or your raw `wl_egl_window_destroy`);
  3. `tizen_core_wl_window_set_keygrab_list(win, NULL)` if keys were grabbed;
  4. `tizen_core_wl_window_set_input_region(win, NULL)`, then
     `tizen_core_wl_display_destroy_region(disp, region)` — the window keeps a pointer to the
     region it was given (library source `tizen_core_wl_region.c:232-233`);
  5. `tizen_core_wl_window_destroy(win)` — skip it if the display was already destroyed;
  6. when the last window is gone: `tizen_core_wl_display_disconnect`,
     `tizen_core_wl_display_destroy`, `tizen_core_wl_shutdown`.

## Native handle bridging

For EGL/rendering and any raw-Wayland interop you need the native objects.

**Public getters (`<tizen_core_wl.h>`)** — return opaque `void *` typedefs that you cast:

| Getter | Out type | Cast to |
|---|---|---|
| `tizen_core_wl_display_get_native_display(disp, &out)` | `tizen_core_wl_native_display_h` | `struct wl_display *` |
| `tizen_core_wl_window_get_native_surface(win, &out)` | `tizen_core_wl_native_surface_h` | `struct wl_surface *` |
| `tizen_core_wl_egl_window_get_native_egl_window(egl, &out)` | `tizen_core_wl_native_egl_window_h` | native EGL window (`EGLNativeWindowType`) |
| `tizen_core_wl_seat_get_native_keymap(seat, &out)` | `tizen_core_wl_native_keymap_h` | `struct xkb_keymap *` |
| `tizen_core_wl_window_get_resource_id(win, &id)` | `unsigned int` | — |

**Internal header (`<tizen_core_wl_internal.h>`, still installed with the devel
package)** — typed `struct wl_*` accessors and helpers:

```c
#include <tizen_core_wl_internal.h>

struct wl_display *wl = NULL;
tizen_core_wl_display_private_get_wl_display(disp, &wl);

struct wl_surface *surface = NULL;
tizen_core_wl_window_private_get_wl_surface(win, &surface);

struct wl_seat *seat_native = NULL;
tizen_core_wl_seat_private_get_wl_seat(seat, &seat_native);

unsigned int resource_id = 0;
tizen_core_wl_window_private_get_resource_id(win, &resource_id);   // or the public tizen_core_wl_window_get_resource_id
```

The internal header also has `tizen_core_wl_display_private_find_window_by_wl_surface`,
`tizen_core_wl_display_private_get_global_id`, `tizen_core_wl_display_private_get_global_version`,
`tizen_core_wl_display_private_get_wl_shm`, and the subsurface / video-shell surface
accessors `tizen_core_wl_subsurface_private_get_native_surface`,
`tizen_core_wl_subsurface_private_place_above/below`,
`tizen_core_wl_video_shell_surface_private_get_native_surface` (these moved here from
the public subsurface/video-shell headers).

Raw Wayland globals (replaces `ecore_wl2_display_registry_get` / `globals_get` + your own
`wl_registry_bind`):

```c
// tizen_core_wl_internal.h:265
int tizen_core_wl_display_private_bind_interface(tizen_core_wl_display_h display,
        const char *interface, uint32_t min_version,
        const struct wl_interface *wl_interface, void **data);

struct zwp_input_panel_v1 *panel = NULL;
tizen_core_wl_display_private_bind_interface(disp, "zwp_input_panel_v1", 1,
        &zwp_input_panel_v1_interface, (void **)&panel);   // dali window-base-tcore-wl.cpp:4166
```

dali binds `zwp_input_panel_v1` and `wl_output` this way, isf binds
`zwp_text_input_manager_v3`. The bound proxy is yours to destroy (dali calls
`wl_proxy_destroy` / `wl_output_destroy` in its teardown). It is an internal-header API:
list it in the final report.

## Window owned by Ecore_Evas / Elementary (no tcore equivalent — leave a `MIGRATION-GAP` comment)

Most modules do not create their own `Ecore_Wl2_Window`. They take the one that
belongs to the canvas of an Evas object and then call `ecore_wl2_*` on it:

```c
Evas *evas = evas_object_evas_get(obj);                        /* or an Evas * already at hand */
Ecore_Evas *ee = ecore_evas_ecore_evas_get(evas);
Ecore_Wl2_Window *win = ecore_evas_wayland2_window_get(ee);
/* same window, Elementary flavour: */
Ecore_Wl2_Window *win = (Ecore_Wl2_Window *)elm_win_wl_window_get(elm_win);

ecore_wl2_window_xxx(win, ...);
```

That window is created and owned by `Ecore_Evas` (and Elementary on top of it),
which are out of scope and run on ecore-wl2. **There is no API that returns a
`tizen_core_wl_window_h` for an Evas object, an `Evas *` or an `Ecore_Evas *`**, and
tizen-core-wl cannot adopt a window it did not create:

- `tizen_core_wl_display_private_find_window_by_wl_surface` searches only the
  windows created through tizen-core-wl display handles that share the same display
  core. Passing the `wl_surface` of an `Ecore_Wl2_Window` finds nothing.
- An `Ecore_Wl2_Window *` is not a `tizen_core_wl_window_h`. Never cast one to the
  other.
- Do not invent a bridge such as `ecore_evas_tcore_window_get`,
  `elm_win_tcore_window_get` or `tizen_core_wl_window_from_ecore`. None exists.

So the `tizen_core_wl_window_h` this code needs has to be **provided by whoever owns
the window** (Ecore_Evas / Elementary, or the toolkit that replaces them for the
module). Until such a getter exists:

1. At **every place that obtains the window** this way (the getter chain above, not
   each `ecore_wl2_*` call that follows), leave a `MIGRATION-GAP` comment stating
   that a way to obtain the `tizen_core_wl_window_h` must be provided:

   ```c
   /* MIGRATION-GAP: Ecore_Wl2_Window is taken from the Ecore_Evas of an Evas object
    *   (evas_object_evas_get() -> ecore_evas_ecore_evas_get() -> ecore_evas_wayland2_window_get()).
    * No API returns a tizen_core_wl_window_h for an Evas object / Ecore_Evas.
    * The window owner (Ecore_Evas / Elementary, or the toolkit replacing it) must
    * provide a way to obtain the tizen_core_wl_window_h for this window.
    * Until then this path stays on Ecore behind USE_TCORE_BACKEND. */
   ```

   Name the chain actually used at that site (`elm_win_wl_window_get()`, an `Evas *`
   received as a parameter, a stored `Ecore_Evas *`, …).
2. Keep that code path on Ecore behind the backend flag (Step 7 option 3). Do not
   convert the following `ecore_wl2_*` calls to `tizen_core_wl_window_*` against a
   handle you cannot obtain, and do not stub the lookup to return `NULL` — that
   compiles and silently disables the feature.
3. List every such site in the final report, grouped by the window owner, so the
   owner knows which getter is being asked for and how many call sites depend on it.
   Point the user to the Native OneUI App Migration guide and the VD UIFW contacts
   (SKILL.md, Step 1, "When the stop is caused by out-of-scope EFL").

This applies equally to any other EFL-owned window you reach through an
out-of-scope object (`Elementary` widgets, `Edje` objects, `Ecore_Evas` handles
passed in from another module). It does **not** apply to windows the module creates
itself with `ecore_wl2_window_new` — those map to `tizen_core_wl_create_window` per
the tables in this file. When the EFL object arrives through the module's own
interface, recommend an interface change first (next subsection).

### Evas / Ecore_Evas / Evas_Object passed in through the module's interface — recommend a `tizen_core_wl_window_h` parameter

A frequent variant: the EFL object is not something the module owns — the
**caller hands it in** through the module's own API, and the module only uses it to
reach the window:

```c
/* public header of the module */
int foo_prepare_with_evas(foo_h h, void *evas);          /* or Evas *, Ecore_Evas *, Evas_Object * */

/* implementation */
Ecore_Evas *ee = ecore_evas_ecore_evas_get((Evas *)evas);
Ecore_Wl2_Window *win = ecore_evas_wayland2_window_get(ee);
ecore_wl2_window_keygrab_set(win, key, 0, 0, 0, ECORE_WL2_WINDOW_KEYGRAB_TOPMOST);
```

Here the gap is in the **interface**, not in the module: the caller has the window,
and the EFL object is only a way to pass it. **Recommend changing the interface so
the caller passes the window itself as a `tizen_core_wl_window_h`:**

```c
#include <tizen_core_wl.h>

int foo_prepare_with_window(foo_h h, tizen_core_wl_window_h window);

/* implementation: no Evas, no Ecore_Evas, no gap */
tizen_core_wl_keygrab_info_h info = NULL;
tizen_core_wl_keygrab_info_create(key, TIZEN_CORE_WL_KEYGRAB_TOPMOST, &info);
GList *infos = g_list_append(NULL, info);
tizen_core_wl_window_set_keygrab_list(window, infos);
```

Rules for recommending it:

1. **It is a public API change — propose it, do not apply it on your own.** Put it in
   the Step 1 report: the affected functions, the proposed signatures, the callers
   you found (grep the workspace for the function names), and what happens to the old
   function. Apply only after the user or module owner agrees.
2. **Cover the whole set.** Functions come in pairs (`prepare_with_evas` /
   `unprepare_with_evas` / `destroy_with_evas`, `set` / `unset`, …). Every member that
   takes the EFL object needs a window variant, so that teardown uses the same window
   the setup used.
3. **Add, do not replace.** Keep the old Evas-based function so existing callers
   keep compiling and linking. In the build that keeps EFL (for example
   `BUILD_TCORE_ENABLE=0`) it stays exactly as it is. In the EFL-free build its body
   cannot reach the window: leave a `MIGRATION-GAP` comment that points to the new
   function, mark the old one deprecated in the header documentation, and let the
   user decide its behavior there (fail with an error, or fall back to a non-window
   path). Do not change its behavior silently.
4. **Use the typed handle, not `void *`.** The public header then includes
   `<tizen_core_wl.h>`, and the package's `.pc` file must list `tizen-core-wl` in
   `Requires` so consumers find that header. If the new function should exist only in
   the EFL-free build, guard its declaration with a configuration header generated by
   the build — consumers do not pass the module's build flags, so a bare `-D` used
   while building the module does not reach them.
5. **The handle is borrowed.** Document that the module does not destroy it and that
   it must stay valid until the matching teardown call (`unprepare` / `destroy` /
   `unset`).
6. **Name it after the existing API** (`*_with_evas` → `*_with_window`) unless the
   module has another convention.
7. **If the caller cannot obtain a `tizen_core_wl_window_h` either** (it is itself an
   Evas / Elementary application), the gap has only moved to the caller: report it
   with the migration guide and contacts from SKILL.md, Step 1.
8. **A `void *` handle selected by a type value is the same case.** When the interface
   is `set_display(type, void *handle)` and the type value says what the handle is
   (an `Evas_Object *`, an `Ecore_Wl2_Window *` ...), add a **new type value** for the
   `tizen_core_wl_window_h` (as mm-display did with `MM_DISPLAY_TYPE_TCORE_OVERLAY`).
   Never change what an existing type value's handle means, neither outright nor
   behind a build flag: a caller that still passes the EFL handle would have it read
   as a tizen-core handle, and through `void *` the compiler cannot notice. The
   branches of the existing type values keep their EFL code (with a `MIGRATION-GAP`
   comment); the tizen-core code goes only in the branch of the new value.

If the EFL object is **not** an input — the module looks it up itself, from its own
widgets or canvas — the interface cannot help; use the `MIGRATION-GAP` rule above.

## Window lifecycle and properties

```c
// create / show / hide / destroy
tizen_core_wl_window_h win = NULL;
tizen_core_wl_create_window(disp, /*parent*/ NULL, x, y, w, h, &win);
tizen_core_wl_window_show(win);
tizen_core_wl_window_hide(win);
tizen_core_wl_window_destroy(win);
```

| Ecore_Wl2 | tizen-core-wl |
|---|---|
| `ecore_wl2_window_new(disp,p,x,y,w,h)` | `tizen_core_wl_create_window(disp, p, x, y, w, h, &win)` |
| `ecore_wl2_window_free(win)` | `tizen_core_wl_window_destroy(win)` |
| `ecore_wl2_window_show/hide(win)` | `tizen_core_wl_window_show/hide(win)` |
| `ecore_wl2_window_raise(win)` | `tizen_core_wl_window_raise(win)` |
| `ecore_wl2_window_lower(win)` | `tizen_core_wl_window_lower(win)` |
| `ecore_wl2_window_activate(win)` | `tizen_core_wl_window_activate(win)` |
| `ecore_wl2_window_commit(win, flush)` | `tizen_core_wl_window_commit(win)` (no flush arg) |
| `ecore_wl2_window_display_get(win)` | `tizen_core_wl_window_get_display(win, &disp)` |
| `ecore_wl2_window_alpha_set(win, a)` | `tizen_core_wl_window_set_alpha(win, a)` |
| `ecore_wl2_window_title_set/get(win, t)` | `tizen_core_wl_window_set_title(win, t)` / `get_title(win, &t)` |
| `ecore_wl2_window_class_set/get(win, c)` | `tizen_core_wl_window_set_app_id(win, c)` / `get_app_id(win, &c)` (class -> app_id) |
| `ecore_wl2_window_type_set(win, t)` | `tizen_core_wl_window_set_type(win, t)` |
| `ecore_wl2_window_type_get(win)` | `tizen_core_wl_window_get_type(win, &type)` |
| `ecore_wl2_window_transparent_set(win, b)` | `tizen_core_wl_window_set_transparent(win, b)` (clears / sets the opaque region) |
| `ecore_wl2_window_position_set(win,x,y)` | `tizen_core_wl_window_set_position(win, x, y)` |
| `ecore_wl2_window_geometry_set/get(win,...)` | `tizen_core_wl_window_set_geometry(win,x,y,w,h)` / `get_geometry(win,&x,&y,&w,&h)` |
| `ecore_wl2_window_minimum_size_set(win,w,h)` | `tizen_core_wl_window_set_min_size(win, w, h)` |
| `ecore_wl2_window_maximum_size_set(win,w,h)` | `tizen_core_wl_window_set_max_size(win, w, h)` |
| `ecore_wl2_window_conformant_set(win,c)` | `tizen_core_wl_window_set_conformant(win, c)` (bool) |
| `ecore_wl2_window_aux_hint_add(win,id,k,v)` | `tizen_core_wl_window_set_aux_hint(win, hint, value)` |
| `ecore_wl2_window_aux_hint_del(win,id)` | `tizen_core_wl_window_unset_aux_hint(win, hint)` |
| `ecore_wl2_window_aux_hints_supported_get(win)` | `tizen_core_wl_window_get_supported_aux_hints(win, &arr, &count)` |
| `ecore_wl2_window_id_get(win)` | *(no equivalent)* — Ecore's id is a client-local counter (`efl/src/lib/ecore_wl2/ecore_wl2_window.c:1494,1506`), not the compositor's id: keep your own counter, or compare `tizen_core_wl_window_h` handles |
| `ecore_wl2_window_resource_id_get(win)` | `tizen_core_wl_window_get_resource_id(win, &id)` (public), or `tizen_core_wl_window_private_get_resource_id` |

### State (maximize/fullscreen/iconify)

```c
// maximize: set
tizen_core_wl_window_set_state(win, TIZEN_CORE_WL_WINDOW_STATE_MAXIMIZED);
// query
tizen_core_wl_window_state_e st;
tizen_core_wl_window_get_state(win, &st);
bool maximized = (st == TIZEN_CORE_WL_WINDOW_STATE_MAXIMIZED);
```

| Ecore_Wl2 | tizen-core-wl |
|---|---|
| `ecore_wl2_window_maximized_set(win,b)` | `tizen_core_wl_window_set_state(win, MAXIMIZED or NONE)` |
| `ecore_wl2_window_maximized_get(win)` | `tizen_core_wl_window_get_state(win, &st)` -> `== MAXIMIZED` |
| `ecore_wl2_window_fullscreen_set(win,b)` | `tizen_core_wl_window_set_state(win, FULLSCREEN or NONE)` |
| `ecore_wl2_window_fullscreen_get(win)` | `tizen_core_wl_window_get_state(win, &st)` -> `== FULLSCREEN` |
| `ecore_wl2_window_iconified_set(win,b)` | `tizen_core_wl_window_set_iconify_state(win, b)` (bool) |
| `ecore_wl2_window_iconified_get(win)` | `tizen_core_wl_window_get_iconify_state(win, &b)` |

### Stack / parent / interaction

| Ecore_Wl2 | tizen-core-wl |
|---|---|
| `ecore_wl2_window_parent_set(win,p)` | `tizen_core_wl_window_set_parent_window(win, p)` |
| `ecore_wl2_window_transient_parent_set(win,p,below)` | `tizen_core_wl_window_set_transient_for_parent_window(win, p, below)` |
| `ecore_wl2_window_stack_mode_set(win,m)` | `tizen_core_wl_window_set_stack_mode(win, m)` |
| `ecore_wl2_window_move(win,input)` | `tizen_core_wl_window_start_drag_move(win, seat)` |
| `ecore_wl2_window_resize(win,input,loc)` | `tizen_core_wl_window_start_drag_resize(win, seat, mode)` |
| `ecore_wl2_window_pointer_warp(win,x,y)` | `tizen_core_wl_window_warp_pointer(win, x, y)` |

### Rotation

| Ecore_Wl2 | tizen-core-wl |
|---|---|
| `ecore_wl2_window_rotation_set(win,deg)` | `tizen_core_wl_window_set_rotation_angle(win, angle_e)` |
| `ecore_wl2_window_rotation_get(win)` | `tizen_core_wl_window_get_rotation_angle(win, &angle_e)` |
| `ecore_wl2_window_preferred_rotation_set(win,deg)` | `tizen_core_wl_window_set_preferred_rotation_angle(win, angle_e)` |
| `ecore_wl2_window_available_rotations_set(win,r,n)` | `tizen_core_wl_window_set_available_rotation_angle_list(win, angles, count)` |
| `ecore_wl2_window_rotation_geometry_set(win,r,...)` | `tizen_core_wl_window_set_geometry_hint_of_rotation_angle(win, angle, x, y, w, h)` |
| `ecore_wl2_window_rotation_change_done_send(win,rot,w,h)` | `tizen_core_wl_window_send_rotation_change_done_with_size(win, angle_e, w, h)`; or `tizen_core_wl_window_send_rotation_change_done(win, int rot_degrees)` to use the current geometry |

Both `send_rotation_change_done*` functions acknowledge the compositor first and then
emit `TIZEN_CORE_WL_EVENT_WINDOW_ROTATION_CHANGE_DONE` (read it with
`tizen_core_wl_event_window_base_to_window_rotation`). Because the acknowledgement is
sent before the event payload is allocated, an out-of-memory error can be returned
after the compositor was already acknowledged.

Angle enum `tizen_core_wl_window_angle_e`: `TIZEN_CORE_WL_WINDOW_ANGLE_{0,90,180,270}`
(values 0/90/180/270).

### Blur / dim / screen

| Ecore_Wl2 | tizen-core-wl |
|---|---|
| `ecore_wl2_window_background_blur_set(win,r,rx,ry)` | `tizen_core_wl_window_set_background_blur(win, radius, rx, ry)` |
| *(new: several blur regions)* | `tizen_core_wl_window_add_background_blur_rect(win, radius, x, y, w, h, rx, ry)` / `tizen_core_wl_window_clear_background_blur_rects(win)` |
| `ecore_wl2_window_behind_blur_set(win,r)` | `tizen_core_wl_window_set_behind_blur(win, radius)` |
| `ecore_wl2_window_behind_dim_set(win,e,r,g,b,a)` | `tizen_core_wl_window_set_behind_dim(win, enable, r, g, b, a)` |
| `ecore_wl2_screen_window_assign(screen,win)` | `tizen_core_wl_window_set_screen(win, screen)` |

*(blur/dim `*_get` variants were removed.)*

## Tizen window extensions

Tizen-specific window features. A key model change: panel geometries
(indicator / virtual keyboard / clipboard) were *queried* in Ecore_Wl2 but in
tcore arrive **server -> app** through the conformant-change event.

### Window policy flags (verified present)

| Ecore_Wl2 | tizen-core-wl |
|---|---|
| `ecore_wl2_window_focus_skip_set(win,b)` | `tizen_core_wl_window_set_focus_skip(win, b)` / `get_focus_skip(win, &b)` |
| (modal) | `tizen_core_wl_window_set_modal(win, b)` / `get_modal(win, &b)` |
| (pin) | `tizen_core_wl_window_set_pin_mode(win, b)` / `get_pin_mode(win, &b)` |
| `ecore_wl2_window_layout_set(win,...)` | `tizen_core_wl_window_set_layout(win, num_cols, num_rows, column, row, col_span, row_span)` |

### Conformant + indicator / keyboard / clipboard areas

Enable conformant: `tizen_core_wl_window_set_conformant(win, bool)`. The
geometry/visibility of the indicator, virtual-keyboard, and clipboard areas is
delivered via the `TIZEN_CORE_WL_EVENT_WINDOW_CONFORMANT_CHANGE` event:

```c
// in the conformant-change listener:
tizen_core_wl_event_window_conformant_change_h ev = event;
tizen_core_wl_conformant_part_e part;        // UNKNOWN / INDICATOR / KEYBOARD / CLIPBOARD
bool visible; int x, y, w, h;
tizen_core_wl_event_window_conformant_change_get_part(ev, &part);
tizen_core_wl_event_window_conformant_change_get_visible(ev, &visible);
tizen_core_wl_event_window_conformant_change_get_geometry(ev, &x, &y, &w, &h);
// which window? there is no conformant-specific getter; the payload starts with the
// window-base header, so read it through the base view (dali window-base-tcore-wl.cpp:2326):
tizen_core_wl_window_h target = NULL;
tizen_core_wl_event_window_base_get_window((tizen_core_wl_event_window_base_h)ev, &target);
```

The conformant handle is the callback's `event` itself (no `..._to_...` converter, unlike
visibility / effect / aux / configure). This replaces
`ecore_wl2_window_{indicator,keyboard,clipboard}_geometry_get` and the corresponding
`*_state_get` queries. Part enum `tizen_core_wl_conformant_part_e`:
`TIZEN_CORE_WL_CONFORMANT_PART_UNKNOWN`, `TIZEN_CORE_WL_CONFORMANT_PART_INDICATOR`,
`TIZEN_CORE_WL_CONFORMANT_PART_KEYBOARD`, `TIZEN_CORE_WL_CONFORMANT_PART_CLIPBOARD`.

### Window-property header (`<tizen_core_wl_window_property.h>`)

| Feature | tizen-core-wl |
|---|---|
| screen always-on / screen mode (privilege: display) | `tizen_core_wl_window_set_screen_mode(win, mode)` / `get_screen_mode(win, &mode)` — `tizen_core_wl_screen_mode_e`: `TIZEN_CORE_WL_SCREEN_MODE_DEFAULT`, `TIZEN_CORE_WL_SCREEN_MODE_ALWAYS_ON` |
| brightness (privilege: display) | `tizen_core_wl_window_set_brightness(win, int)` / `get_brightness(win, &int)` |
| opaque state | `tizen_core_wl_window_set_opaque_state(win, int)` |

### Notification level (`<tizen_core_wl_notification.h>`)

`tizen_core_wl_notification_set_level(win, level)` / `get_level(win, &level)` —
`tizen_core_wl_notification_level_e` (prefix `TIZEN_CORE_WL_NOTIFICATION_LEVEL_`):
`NONE=-1, DEFAULT=10, MEDIUM=20, HIGH=30, TOP=40` (privilege: `window.priority.set`). Replaces the EFL notification-window
level / `efl_util_set_notification_window_level`.

### Aux hints / aux messages

`tizen_core_wl_window_set_aux_hint(win, hint, value)`,
`tizen_core_wl_window_unset_aux_hint(win, hint)`,
`tizen_core_wl_window_get_supported_aux_hints(win, &arr, &count)` (`g_free()` each hint,
then `free(arr)`). Aux messages arrive via `TIZEN_CORE_WL_EVENT_WINDOW_AUX_MESSAGE`:
convert the base event first, then read it.

```c
tizen_core_wl_event_window_aux_message_h aux = NULL;
tizen_core_wl_event_window_base_to_aux_message((tizen_core_wl_event_window_base_h)event, &aux);
char *key = NULL, *val = NULL; GList *options = NULL;
tizen_core_wl_event_window_aux_message_get_key(aux, &key);       // owned: free()
tizen_core_wl_event_window_aux_message_get_val(aux, &val);       // owned: free()
tizen_core_wl_event_window_aux_message_get_options(aux, &options); // owned by the event: do NOT free
/* ... */
free(key); free(val);
```

### Resource id

`tizen_core_wl_window_get_resource_id(win, &id)` (public) or
`tizen_core_wl_window_private_get_resource_id(win, &id)` (`<tizen_core_wl_internal.h>`)
— replaces `ecore_wl2_window_resource_id_get` (not `ecore_wl2_window_id_get`, a client-local
counter — see the window table).

### Other window extensions added since 0.1.37

- `tizen_core_wl_window_set_video_mode(win, bool has_video)` — tells the compositor
  whether the window shows video (power / display optimization).
- `tizen_core_wl_window_get_app_screen_size(win, &w, &h)` — the application's base
  output resolution for the window's surface. It does a synchronous round trip,
  must be called from the thread that owns the window, and needs
  `tizen_launch_appinfo` v3+ on the compositor.
- `tizen_core_wl_window_get_preferred_buffer_transform(win, &transform)` — out type
  `tizen_core_wl_transform_e` (`NORMAL, 90, 180, 270, FLIPPED, FLIPPED_90,
  FLIPPED_180, FLIPPED_270` = 0..7).

### No public equivalent (decide: drop / native / via event)

| Ecore_Wl2 | tcore approach |
|---|---|
| `ecore_wl2_window_sync_geometry_set(win,...)` | use `set_geometry` + `commit` (serial-based sync dropped) |
| `ecore_wl2_window_indicator/keyboard/clipboard_geometry_set` / `*_state_set` | no app-side setter — consume the conformant-change event |
| `ecore_wl2_window_screen_get` | no getter — emulate: remember the screen you assigned with `tizen_core_wl_window_set_screen`, or take `tizen_core_wl_display_get_preferred_screen(disp, &screen)` (dali caches it at window creation, `window-base-tcore-wl.cpp:1230,1287`); listen to `TIZEN_CORE_WL_EVENT_WINDOW_SCREEN_ASSIGNED` for changes |
| `ecore_wl2_window_output_find` | no per-window lookup — emulate with the output list: `tizen_core_wl_display_get_output_device_list(disp, &list)` and take the first entry (dali does this for DPI, `window-base-tcore-wl.cpp:3863`); see "Output / screen" |
| `ecore_wl2_input_display_get` | `tizen_core_wl_window_get_display(win, &disp)` |
| `ecore_wl2_input_keymap_get` (raw `xkb_keymap`) | `tizen_core_wl_seat_get_native_keymap(seat, &keymap)` (cast to `struct xkb_keymap *`); for name/code lookup prefer `tizen_core_wl_seat_get_keyname_from_keycode` / `..._get_keycode_from_keyname` |
| `ecore_wl2_window_ignore_output_transform_get` | no equivalent |
| `ecore_wl2_window_maximized_set_with_size(win, b, w, h)` | no direct API — emulate: store the restore size, `tizen_core_wl_window_set_state(win, b ? TIZEN_CORE_WL_WINDOW_STATE_MAXIMIZED : TIZEN_CORE_WL_WINDOW_STATE_NONE)`, and apply the stored size when the unmaximize configure arrives (dali `MaximizeWithRestoreSize`, `window-base-tcore-wl.cpp:3001-3024`) |
| `ecore_wl2_window_floating_mode_set/get` | no direct API — emulate: `tizen_core_wl_window_set_type(win, TIZEN_CORE_WL_WINDOW_TYPE_FLOATING)` to enable, restore the previous type to disable, keep a local flag for the getter (dali `EnableFloatingMode`, `window-base-tcore-wl.cpp:4297-4320`) |

Emulations change behaviour at the edges: mark each with a `MIGRATION-GAP` comment that
names the emulation.

## Device class / subclass / name (from `Ecore_Device`)

Ecore exposed `ecore_device_class_get` / `ecore_device_subclass_get` /
`ecore_device_name_get` on an `Ecore_Device` carried by input events. tcore input
events carry only a **device identifier string**; resolve full device info via the
seat's input-device list and match on the identifier:

```c
// in an input event callback:
char *dev_id = NULL;   // owned: free() it (header remark above tizen_core_wl.h:1003)
tizen_core_wl_event_input_base_get_device_identifier((tizen_core_wl_event_input_base_h)ev, &dev_id);

GList *devices = NULL;
tizen_core_wl_seat_get_input_device_list(seat, &devices);
for (GList *l = devices; l; l = l->next) {
    tizen_core_wl_input_device_h d = l->data;
    const char *id = NULL, *name = NULL;
    tizen_core_wl_device_class_e cls; tizen_core_wl_device_subclass_e sub;
    tizen_core_wl_input_device_get_identifier(d, &id);
    if (id && dev_id && strcmp(id, dev_id) == 0) {
        tizen_core_wl_input_device_get_name(d, &name);
        tizen_core_wl_input_device_get_class(d, &cls);
        tizen_core_wl_input_device_get_subclass(d, &sub);
        break;
    }
}
g_list_free(devices);   // list only; the device handles are borrowed
free(dev_id);
```

For `DEVICE_ADD` / `DEVICE_DEL` / `DEVICE_UPDATE` the payload is a
`tizen_core_wl_event_device_info_h` with its own getters (`_get_name`, `_get_identifier` —
both owned `char *`, `free()` them — `_get_class`, `_get_subclass`, `_get_window`), see
"Event handle families".

## EGL window

```c
tizen_core_wl_egl_window_h egl = NULL;
tizen_core_wl_create_egl_window(win, w, h, &egl);
tizen_core_wl_native_egl_window_h native = NULL;           // void * typedef
tizen_core_wl_egl_window_get_native_egl_window(egl, &native); // -> EGLNativeWindowType
tizen_core_wl_egl_window_resize(egl, w, h);
tizen_core_wl_egl_window_destroy(egl);
```

| Ecore_Wl2 | tizen-core-wl |
|---|---|
| `ecore_wl2_egl_window_create(win,w,h)` | `tizen_core_wl_create_egl_window(win, w, h, &egl)` |
| `ecore_wl2_egl_window_destroy(egl)` | `tizen_core_wl_egl_window_destroy(egl)` |
| `ecore_wl2_egl_window_native_get(egl)` | `tizen_core_wl_egl_window_get_native_egl_window(egl, &native)` (out-param; the old `tizen_core_wl_egl_window_native_get` was removed) |
| `ecore_wl2_egl_window_resize_with_rotation(...)` | `tizen_core_wl_egl_window_resize(egl,w,h)` + `..._set_window_transform(egl,t)` |
| `ecore_wl2_window_render_sync_fd_create(win,t)` | `tizen_core_wl_egl_window_create_sync_fd(egl, sync_type, &fd)` — `sync_type` is `TIZEN_CORE_WL_EGL_WINDOW_SYNC_COMMIT` or `TIZEN_CORE_WL_EGL_WINDOW_SYNC_PRESENT` (note the `_WINDOW_` infix; not `TIZEN_CORE_WL_EGL_SYNC_*`) |
| *(new)* | `tizen_core_wl_egl_window_set_buffer_transform(egl, t)`, `tizen_core_wl_egl_window_set_frontbuffer_rendering(egl, on)` |

`tizen_core_wl_create_egl_window` plus the seven `tizen_core_wl_egl_window_*` functions
cover creation, destroy, native handle, resize, window/buffer transform, sync fd and
front-buffer rendering — and nothing else (all are in [symbol-index.md](symbol-index.md)).
There is no rotation-with-resize, capability or serial API. dali-adaptor's tcore backend
therefore creates its EGL window with the raw `wl_egl_window_create` on the surface from
`tizen_core_wl_window_private_get_wl_surface` and drives rotation with
`wl_egl_window_tizen_set_rotation` (`window-base-tcore-wl.cpp:2545`, `:2614`), keeping the
`wayland-egl` / `wayland-egl-tizen` build dependencies. Do the same if you need
`ecore_wl2_egl_window_resize_with_rotation` semantics beyond resize + transform.

## Seat / input / cursor

The Ecore_Wl2 "Input" concept is renamed "Seat". Cursor APIs move from
input/window onto the **seat**.

```c
tizen_core_wl_seat_h seat = NULL;
tizen_core_wl_display_get_default_seat(disp, &seat);
int x, y; tizen_core_wl_seat_get_position(seat, &x, &y);
```

| Ecore_Wl2 | tizen-core-wl |
|---|---|
| `ecore_wl2_input_default_input_get(disp)` | `tizen_core_wl_display_get_default_seat(disp, &seat)` |
| `ecore_wl2_input_pointer_xy_get(in,&x,&y)` | `tizen_core_wl_seat_get_position(seat, &x, &y)` |
| `ecore_wl2_window_input_get(win)` | `tizen_core_wl_window_get_seat(win, &seat)` |
| `ecore_wl2_input_keyboard_repeat_set(in,r,d)` | `tizen_core_wl_seat_set_keyboard_repeat(seat, type, rate, delay)` |
| `ecore_wl2_input_keyboard_repeat_get(in,&r,&d)` | `tizen_core_wl_seat_get_keyboard_repeat(seat, type, &rate, &delay)` |
| `..._horizontal_way_repeat_set` | `..._set_keyboard_repeat(seat, TIZEN_CORE_WL_KEYBOARD_REPEAT_HORIZONTAL, ...)` |
| `..._vertical_way_repeat_set` | `..._set_keyboard_repeat(seat, TIZEN_CORE_WL_KEYBOARD_REPEAT_VERTICAL, ...)` |
| `ecore_wl2_input_cursor_from_name_set(in,c)` | `tizen_core_wl_seat_set_cursor_name(seat, c)` |
| `ecore_wl2_window_cursor_from_name_set(win,c)` | `tizen_core_wl_seat_set_cursor_name(seat, c)` |
| `ecore_wl2_input_cursor_theme_name_set(in,t)` | `tizen_core_wl_seat_set_cursor_theme(seat, t)` |
| `ecore_wl2_window_cursor_visible_set(win,v)` | `tizen_core_wl_seat_set_cursor_visible(seat, v)` |
| *(new)* | `tizen_core_wl_seat_set_cursor_shape(seat, shape_name)` (cursor-shape-v1) |

Keyboard repeat type (`tizen_core_wl_keyboard_repeat_type_e`, bitflags):
`TIZEN_CORE_WL_KEYBOARD_REPEAT_{DEFAULT,HORIZONTAL,VERTICAL}` (note the function
takes it as `unsigned int type`). Keyname helpers (new):
`tizen_core_wl_seat_get_keyname_from_keycode(seat, code, &name)`,
`..._get_keycode_from_keyname(seat, name, &code)`.

Input device (new): `tizen_core_wl_seat_get_input_device_list(seat, &GList)`,
`tizen_core_wl_input_device_get_name/identifier/class/subclass/seat_name(device, &out)`.

## Keygrab

```c
tizen_core_wl_keygrab_info_h info = NULL;
tizen_core_wl_keygrab_info_create("XF86AudioLowerVolume", TIZEN_CORE_WL_KEYGRAB_TOPMOST, &info);
GList *infos = g_list_append(NULL, info);
tizen_core_wl_window_set_keygrab_list(win, infos);
// the library copies the list (library source tizen_core_wl_keygrab.c:244-245: "The caller
// owns infos and may free it right after this call"), so free yours right away:
tizen_core_wl_keygrab_info_destroy(info);   // returns int
g_list_free(infos);
```

`ecore_wl2_window_keygrab_set/unset/list_set/list_unset` all collapse into
`tizen_core_wl_window_set_keygrab_list(win, GList*)` (or `..._with_cb` for a result
callback, or the display-level `tizen_core_wl_display_set_keygrab_list`).
Mode enum `tizen_core_wl_keygrab_mode_e`:
`TIZEN_CORE_WL_KEYGRAB_{UNKNOWN,SHARED,TOPMOST,OVERRIDE_EXCLUSIVE,EXCLUSIVE}`.

**Unset / clear** (migrating `keygrab_unset` / `keygrab_list_unset`): there is no
per-key unset. `tizen_core_wl_window_set_keygrab_list(win, NULL)` ungrabs the list **last
set** on that window (the library keeps one stored copy per window and sends the ungrab
for it, `tizen_core_wl_keygrab.c:359-373`). Setting a new non-NULL list sends a grab for
the new list and replaces the stored copy — it does **not** ungrab the keys of the
previous list (`:231-260`). So, to drop keys:

```c
tizen_core_wl_window_set_keygrab_list(win, NULL);        // ungrab everything set before
if (remaining)                                           // GList of the keys to keep
    tizen_core_wl_window_set_keygrab_list(win, remaining);
```

This is what dali-adaptor's `ApplyKeyGrabs` does (`window-base-tcore-wl.cpp:3667-3719`:
NULL first, then the new list, and re-apply the old list if setting the new one fails).
Keep the full current key list yourself: grabbing one more key also means NULL + the
whole list again.

**Global grab (no window).** `ecore_wl2_window_keygrab_set(NULL, …)` /
`keygrab_list_set` with a NULL window maps to the display-level
`tizen_core_wl_display_set_keygrab_list(display, infos)` (or `..._with_cb`), called after
`tizen_core_wl_display_connect`. `tizen_core_wl_window_set_keygrab_list(NULL, …)` returns
`TIZEN_CORE_WL_ERROR_INVALID_PARAMETER` (`tizen_core_wl_keygrab.c:338-342`) — starter's
`hw_key.c:143` makes exactly this call, unchecked. A display-level `NULL` likewise ungrabs
the display's stored list (`:470`).
**Per-key result:** the plain `set_keygrab_list` returns only one overall
`tizen_core_wl_error_e`. For **true per-key results, use**
`tizen_core_wl_window_set_keygrab_list_with_cb(win, infos, cb, user_data)` (display
variant: `tizen_core_wl_display_set_keygrab_list_with_cb`). Its callback
`tizen_core_wl_keygrab_result_cb(tizen_core_wl_window_h window, uint32_t key, uint32_t mode, uint32_t error, void *user_data)` (the first parameter was a `struct wl_surface *` before 0.2.x)
fires **once per key** with that key's `error` (`0` = success); match `key` back to
your index to fill a per-key result vector. **It is asynchronous** (the callback runs
when the compositor responds, not before the call returns). So if you are migrating a
*synchronous* API that must return results immediately — e.g. DALi's `GrabKeyList`,
whose `result` vector is returned synchronously — you may instead fill the vector
uniformly from the overall error (all-true on success / all-false on error). The
shipped human `window-base-tcore-wl` takes that synchronous-uniform path; the
`_with_cb` route is the option when you can handle async per-key results.

## Pointer constraints / grabs

| Ecore_Wl2 | tizen-core-wl |
|---|---|
| `ecore_wl2_window_pointer_constraints_lock_pointer(win)` | `tizen_core_wl_window_lock_pointer(win)` |
| `..._unlock_pointer(win)` | `tizen_core_wl_window_unlock_pointer(win)` |
| `ecore_wl2_window_locked_pointer_region_set(win,...)` | `tizen_core_wl_window_locked_pointer_set_region(win, region)` |
| `..._locked_pointer_cursor_position_hint_set(win,x,y)` | `tizen_core_wl_window_locked_pointer_set_cursor_position_hint(win, x, y)` |
| `ecore_wl2_window_keyboard_grab(win,sub)` | `tizen_core_wl_window_grab_keyboard(win, subtype)` |
| `ecore_wl2_window_keyboard_ungrab(win)` | `tizen_core_wl_window_ungrab_keyboard(win)` |
| `ecore_wl2_window_relative_motion_grab(win,b)` | `tizen_core_wl_window_grab_pointer_relative_move(win, boundary)` |
| `ecore_wl2_window_relative_motion_ungrab(win)` | `tizen_core_wl_window_ungrab_pointer_relative_move(win)` |

Boundary enum `tizen_core_wl_pointer_boundary_e`:
`TIZEN_CORE_WL_POINTER_BOUNDARY_{NONE,TOP,RIGHT,BOTTOM,LEFT}`.

## Input region

```c
tizen_core_wl_region_h region = NULL;
tizen_core_wl_display_create_region(disp, &region);
tizen_core_wl_rect_s rect = { x, y, w, h };
tizen_core_wl_region_add_rect(region, rect);          // or _subtract_rect
tizen_core_wl_window_set_input_region(win, region);
tizen_core_wl_window_commit(win);
// keep `region` alive while it is set: the window stores the pointer
// (library source tizen_core_wl_region.c:232-233; tizen_core_wl_window_get_input_region returns it)
// ... later, when replacing it or tearing down:
tizen_core_wl_window_set_input_region(win, NULL);
tizen_core_wl_display_destroy_region(disp, region);
```

`ecore_wl2_window_input_region_set/rect_set/rect_add/rect_subtract` ->
build a `tizen_core_wl_region_h` and `tizen_core_wl_window_set_input_region`.
`opaque_region_*` were removed.

## DnD / clipboard (data)

DnD/clipboard moves from the input onto a `tizen_core_wl_data_h` obtained from the
seat.

```c
tizen_core_wl_data_h data = NULL;
tizen_core_wl_seat_get_data(seat, &data);
tizen_core_wl_data_set_drag_types(data, types);
uint32_t serial = 0;
tizen_core_wl_data_start_drag(data, window, drag_window, &serial);
```

| Ecore_Wl2 | tizen-core-wl |
|---|---|
| `ecore_wl2_dnd_drag_types_set(in,t)` | `tizen_core_wl_data_set_drag_types(data, t)` |
| `ecore_wl2_dnd_drag_start(in,w,dw)` | `tizen_core_wl_data_start_drag(data, w, dw, &serial)` |
| `ecore_wl2_dnd_selection_set(in,t)` | `tizen_core_wl_data_set_selection(data, types, &serial)` |
| `ecore_wl2_dnd_selection_get(in)` | `tizen_core_wl_data_get_selection(data, &offer)` |
| `ecore_wl2_offer_mimes_get(offer)` | `tizen_core_wl_data_get_mimes(offer, &mimes, &count)` |
| `ecore_wl2_offer_mimes_set(offer,m)` | `tizen_core_wl_data_set_mimes(offer, mimes)` |
| `ecore_wl2_offer_accept(offer,m)` | `tizen_core_wl_data_accept(offer, mime_type)` |
| `ecore_wl2_offer_receive(offer,m)` | `tizen_core_wl_data_receive(offer, mime)` |

Drag action enum `tizen_core_wl_data_drag_action_e` (the type gained the `_e` suffix;
it used to be `tizen_core_wl_data_drag_action`):
`TIZEN_CORE_WL_DATA_DRAG_ACTION_NONE=0, _COPY=1, _MOVE=2, _ASK=4` (bit values).
Data events can also report the seat: `tizen_core_wl_event_data_ready_get_seat` /
`tizen_core_wl_event_data_seat_selection_get_seat(ev, &seat_id)`.

## Output / screen

A `tizen_core_wl_output_h` comes only from the display's output list:

```c
GList *outputs = NULL;   // g_list_free only; the handles are borrowed (tizen_core_wl.h:1451 remark)
if (tizen_core_wl_display_get_output_device_list(disp, &outputs) == TIZEN_CORE_WL_ERROR_NONE && outputs) {
    tizen_core_wl_output_h out = outputs->data;     // first output, as dali does
    int dpi = 0, w = 0, h = 0, transform = 0;
    tizen_core_wl_output_device_get_dpi(out, &dpi);
    tizen_core_wl_output_device_get_geometry(out, &w, &h);
    tizen_core_wl_output_device_get_transform(out, &transform);   // int *
    g_list_free(outputs);
}
```

| Ecore_Wl2 | tizen-core-wl |
|---|---|
| obtaining an `Ecore_Wl2_Output *` (e.g. `ecore_wl2_window_output_find`) | `int tizen_core_wl_display_get_output_device_list(tizen_core_wl_display_h display, GList **list)` (`:1451`) |
| `ecore_wl2_output_dpi_get(out)` | `tizen_core_wl_output_device_get_dpi(out, &dpi)` |
| `ecore_wl2_output_transform_get(out)` | `tizen_core_wl_output_device_get_transform(out, &t)` |
| `ecore_wl2_display_screen_size_get(disp,&w,&h)` | `tizen_core_wl_output_device_get_geometry(out, &w, &h)` |
| `ecore_wl2_screen_size_get(scr,&w,&h)` | `tizen_core_wl_screen_get_geometry(scr, &x, &y, &w, &h)` |
| `ecore_wl2_screen_name_get(scr)` | `tizen_core_wl_screen_get_name(scr, &name)` |
| `ecore_wl2_display_default_screen_set(disp,s)` | `tizen_core_wl_display_set_preferred_screen(disp, s)` |
| `ecore_wl2_display_default_screen_get(disp)` | `tizen_core_wl_display_get_preferred_screen(disp, &s)` |
| *(new)* | `tizen_core_wl_screen_get_type(scr, &type)` / `tizen_core_wl_screen_set_type(scr, type)` (`tizen_core_wl_screen_type_e`) |

## List and array ownership (per getter)

There is no single rule. From the header remarks at 0.2.20:

| Getter | Free the container with | Elements |
|---|---|---|
| `tizen_core_wl_display_get_window_list`, `tizen_core_wl_display_get_seat_list`, `tizen_core_wl_display_get_output_device_list`, `tizen_core_wl_seat_get_input_device_list` | `g_list_free(list)` | not released (borrowed handles) |
| `tizen_core_wl_seat_get_cursor_theme_list` (`:3280`), `tizen_core_wl_seat_get_cursor_name_list` (`:3312`) | **header and library disagree:** the remark says `g_list_free(list)`, but the 0.2.20 source fills both lists with `strdup()` copies (library source `tizen_core_wl_cursor.c:122`, `:254`) that nobody else frees. Use `g_list_free_full(list, free)` and report the mismatch on the tizen-core-wl board | owned copies (per source) |
| `tizen_core_wl_region_get_rect_list` (`:3826`) | `g_list_free_full(list, free)` | freed by that call |
| `tizen_core_wl_event_window_aux_message_get_options` (`:6269`) | **do not free** — owned by the event, valid only until the callback returns | — |
| `tizen_core_wl_event_data_seat_selection_get_types` (`:5295`) | **do not free** — valid only until the callback returns | — |
| `tizen_core_wl_data_get_mimes` (`:4175`) | `free(array)` | `free()` each string first |
| `tizen_core_wl_window_get_supported_aux_hints` (`:6069`) | `free(array)` | `g_free()` each string first |
| `tizen_core_wl_display_get_screen_list` (`:1548`) | `free(array)` | screen handles not released |

Single strings follow the usual rule: `char **` out-params of the event getters
(`tizen_core_wl_event_key_get_keyname`, `tizen_core_wl_event_input_base_get_device_identifier`,
`tizen_core_wl_event_window_aux_message_get_key` / `_get_val`,
`tizen_core_wl_event_data_source_send_get_type`, …) are owned — `free()` them;
`const char **` / `void **` getters (`tizen_core_wl_event_data_ready_get_mimetype`,
`tizen_core_wl_event_data_ready_get_data`) are owned by the event.

## Event system

This is the largest structural change. In Ecore_Wl2 you used
`ecore_event_handler_add(ECORE_WL2_EVENT_*, cb, data)` and read public event
struct fields. In tizen-core-wl you:

1. get the event channel from the display (a base `tizen_core_event_h`);
2. register listeners keyed by `tizen_core_wl_event_type_e`;
3. read event data through getter functions on opaque event handles.

```c
tizen_core_event_h ev = NULL;
tizen_core_wl_display_get_event(disp, &ev);

tizen_core_wl_event_listener_h listener = NULL;
tizen_core_wl_event_add_listener(ev, TIZEN_CORE_WL_EVENT_FOCUS_IN,
                                 on_focus_in, user_data, &listener);
// ...
tizen_core_wl_event_remove_listener(ev, listener);
```

Listener/filter API (all take the `tizen_core_event_h` from `display_get_event`):

| Ecore | tizen-core-wl |
|---|---|
| `ecore_event_handler_add(type, fn, d)` | `tizen_core_wl_event_add_listener(ev, type, cb, ud, &listener)` |
| `ecore_event_handler_prepend(type, fn, d)` | `tizen_core_wl_event_prepend_listener(ev, type, cb, ud, &listener)` |
| `ecore_event_handler_del(h)` | `tizen_core_wl_event_remove_listener(ev, listener)` |
| `ecore_event_filter_add(...)` | `tizen_core_wl_event_add_filter(ev, type, filter_cb, ud, &filter)` |
| `ecore_event_filter_del(f)` | `tizen_core_wl_event_remove_filter(ev, filter)` |
| `ecore_event_add(type, e, free, d)` | `tizen_core_wl_event_send_event(ev, data, type, free_cb, user_data)` — `free_cb` is `void (*)(void *event_data, void *user_data)` |

Callback signature (note: returns `void`, payload first, user-data last):

```c
// Ecore:  Eina_Bool cb(void *data, int type, void *event)   // return ECORE_CALLBACK_PASS_ON
// tcore:
typedef void (*tizen_core_wl_event_cb)(void *event, tizen_core_wl_event_type_e event_type, void *user_data);
// filter callback returns bool:
typedef bool (*tizen_core_wl_event_filter_cb)(void *event, tizen_core_wl_event_type_e event_type, void *user_data);
```

Inside the callback, cast `event` to the right event handle and use getters:

```c
static void on_focus_in(void *event, tizen_core_wl_event_type_e type, void *user_data) {
    tizen_core_wl_event_focus_io_h ev = event;
    tizen_core_wl_window_h window = NULL;
    uint32_t timestamp = 0;
    tizen_core_wl_event_input_base_get_window((tizen_core_wl_event_input_base_h)ev, &window);
    tizen_core_wl_event_input_base_get_timestamp((tizen_core_wl_event_input_base_h)ev, &timestamp);
}
```

> The event-loop dispatch is driven by the tizen-core main loop: the display's
> event source is integrated with `tizen_core` (see
> [ecore-mainloop.md](ecore-mainloop.md)). You do not poll the wl fd yourself.

> **Every listener receives every window's events** on that connection (one event object
> per connected core). Where Ecore code read `ev->win`, read the window with the getter
> below and compare it with your own before doing anything — see
> [Display ownership and teardown](#display-ownership-and-teardown).

### Which handle each event delivers

The callback's `void *event` is the handle below; cast it, then use that family's getters.

| Event types (`TIZEN_CORE_WL_EVENT_*`) | `event` is | Target window / `ev->win` |
|---|---|---|
| `CONNECT`, `DISCONNECT` | `tizen_core_wl_event_connection_h` | — (`tizen_core_wl_event_connection_get_display`) |
| `DEVICE_ADD`, `DEVICE_DEL`, `DEVICE_UPDATE` | `tizen_core_wl_event_device_info_h` | `tizen_core_wl_event_device_info_get_window` |
| `SEAT_KEYMAP_CHANGED`, `SEAT_KEYREPEAT_CHANGED` | `tizen_core_wl_event_seat_changed_h` | — (`tizen_core_wl_event_seat_changed_get_display` / `_get_seat_id`) |
| `FOCUS_*`, `KEY_*`, `MOUSE_*`, `POINTER_LOCKED`, `POINTER_CONFINED`, `DETENT_ROTATE` | an input event; every family getter takes it as `tizen_core_wl_event_input_base_h` | `tizen_core_wl_event_input_base_get_window` — the header documents it only for key, focus and mouse in/out/move/button/frame/wheel (`:935-936`); the 0.2.20 source also accepts pointer-constraint and detent events (`tizen_core_wl_event.c:560-583`), but check the return value there |
| `WINDOW_*` (all of them, including `WINDOW_CONFORMANT_CHANGE`) | `tizen_core_wl_event_window_base_h`; for visibility / pre-visibility / configure / iconify / rotation / effect / aux / interactive-done call the matching `tizen_core_wl_event_window_base_to_*` converter; the conformant handle is the event itself | `tizen_core_wl_event_window_base_get_window(base, &win)` |
| `DATA_ENTER`, `DATA_LEAVE`, `DATA_MOTION`, `DATA_DROP` | `tizen_core_wl_event_data_base_h` (+ `_data_enter_h` / `_data_motion_h` / `_data_drop_h` for position) | `tizen_core_wl_event_data_base_get_window` |
| `DATA_SOURCE_SEND`, `DATA_SOURCE_END`, `DATA_SOURCE_DROP` | `tizen_core_wl_event_data_source_base_h` (+ `_data_source_send_h` / `_end_h` / `_drop_h`) | `tizen_core_wl_event_data_source_base_get_window` |
| `DATA_READY` | `tizen_core_wl_event_data_ready_h` | `tizen_core_wl_event_data_ready_get_window` |
| `DATA_SEAT_SELECTION` | `tizen_core_wl_event_data_seat_selection_h` | `tizen_core_wl_event_data_base_get_window` |

The base views work because each specific payload starts with its family's base header
(library source `src/tizen-core-wl/tizen_core_wl_intern.h:816-920` at `3611272`). Some
getters check the event type and return `TIZEN_CORE_WL_ERROR_INVALID_PARAMETER` for the wrong
family (the mouse_button getters, the window-base converters), others do not — so cast to
the family the table names, and check return values.

### Event handle families and key getters

- **Input base** (`tizen_core_wl_event_input_base_h`) — the COMMON fields only:
  `..._get_type/get_window/get_timestamp/get_device_identifier`. **`modifiers`,
  `position`, radius/pressure/etc. are NOT on input_base** — read them from the
  specific key/mouse getter below. (Frequent slip:
  `tizen_core_wl_event_input_base_get_modifiers` and `..._get_position` do **not**
  exist; use `..._mouse_button_get_position` / `..._key_get_modifiers`, etc.)
- **Key** (`tizen_core_wl_event_key_*`): `..._get_keyname`, `..._get_keycode`,
  `..._get_modifiers`, `..._get_keysymbol`, `..._get_compose`, `..._get_event_flags`,
  and `tizen_core_wl_event_key_set_event_flags(event, unsigned int)` (`:4753`). The
  `char **` outputs are owned (`free()`). `_get_modifiers` returns a
  `tizen_core_wl_modifier_e` bit mask (modifier **and** lock bits, see "Enum mapping"),
  `_get_event_flags` a `tizen_core_wl_event_flag_e` mask.
- **Mouse in / out** (`MOUSE_IN`, `MOUSE_OUT`): `tizen_core_wl_event_mouse_io_get_position(event, &x, &y)`
  (`:4765`) and `tizen_core_wl_event_mouse_io_get_modifiers(event, &mods)` (`:4777`).
  **Not** the mouse_button / mouse_move getters: they check the event type and return
  `TIZEN_CORE_WL_ERROR_INVALID_PARAMETER` for a mouse_io event (dali bug `9c0ce56a3`:
  touch delivered at (0,0)).
- **Mouse button** (`tizen_core_wl_event_mouse_button_*`): `..._get_position`,
  `..._get_buttons`, `..._get_modifiers`, `..._get_double_click`,
  `..._get_triple_click`, `..._get_touch_id`, `..._get_radius_x`, `..._get_radius_y`,
  `..._get_pressure`, `..._get_angle`.
- **Mouse move** (`tizen_core_wl_event_mouse_move_*`): `..._get_position`,
  `..._get_touch_id`, `..._get_radius_x`, `..._get_radius_y`, `..._get_pressure`,
  `..._get_angle`. **radius/pressure/angle DO exist on both button and move events —
  don't stub them to 0.** **Wheel**: `tizen_core_wl_event_mouse_wheel_get_direction`,
  `_get_z`, `_get_position`, `_get_modifiers`.
  **Relative move**: `tizen_core_wl_event_mouse_relative_move_get_delta` and
  `tizen_core_wl_event_mouse_relative_move_get_delta_unaccel(event, &dx, &dy)`.
- **Detent** (`tizen_core_wl_event_detent_rotate_*`): `..._get_direction(ev, &dir)`
  where `dir` is a **`tizen_core_wl_circular_direction_e`**
  (`TIZEN_CORE_WL_CIRCULAR_DIRECTION_CLOCKWISE` = 0 /
  `TIZEN_CORE_WL_CIRCULAR_DIRECTION_COUNTER_CLOCKWISE` = 1, `tizen_core_wl.h:676-677`) — note the enum is
  named **circular_direction**, not "detent_direction". There is no detent-specific
  `_get_timestamp`; read the timestamp from input_base.
- **Pointer constraints** (`tizen_core_wl_event_pointer_constraints_*`):
  `..._get_locked`, `..._get_confined`, `..._get_position`. **No `_get_window`** —
  get the window via the input_base view if needed.
- **Window base** (`tizen_core_wl_event_window_base_h`) — the target window of every
  `WINDOW_*` event (Ecore's `ev->win`) is
  `tizen_core_wl_event_window_base_get_window(const tizen_core_wl_event_window_base_h event, tizen_core_wl_window_h *window)`
  (`:5487`). For the payload use the `tizen_core_wl_event_window_base_to_<specific>(base, &specific)`
  converters then the specific getters:
  `tizen_core_wl_event_window_base_to_configure` + `tizen_core_wl_event_window_configure_get_geometry` /
  `_get_state` / `_get_edges` (`unsigned int *`, `:6395`),
  `tizen_core_wl_event_window_base_to_iconify_state_change` +
  `tizen_core_wl_event_window_iconify_state_change_get_iconified` / `_get_force` (both `unsigned int *`),
  `tizen_core_wl_event_window_base_to_visibility_change` (`:5524`) +
  `tizen_core_wl_event_window_visibility_change_get_fully_obscured` (`bool *`, `:5577`),
  `tizen_core_wl_event_window_base_to_pre_visibility_change` (`:5561`) +
  `tizen_core_wl_event_window_pre_visibility_change_get_option` (`uint32_t *`, `:5593`),
  `tizen_core_wl_event_window_base_to_effect` (`:5772`, `WINDOW_EFFECT_START` / `_END`) +
  `tizen_core_wl_event_window_effect_get_type` (`unsigned int *`, `:5861`),
  `tizen_core_wl_event_window_base_to_aux_message` (`:6162`) + the aux getters above
  (`tizen_core_wl_event_window_aux_message_get_display` too),
  `tizen_core_wl_event_window_base_to_window_rotation(base, &rot)` (out type
  `tizen_core_wl_event_window_rotation_h`) +
  `tizen_core_wl_event_window_rotation_get_angle(rot, &angle)` (`tizen_core_wl_window_angle_e *`),
  `tizen_core_wl_event_window_rotation_get_size(rot, &w, &h)` (`int *`, either may be `NULL`),
  `tizen_core_wl_event_window_rotation_get_resize(rot, &resize)` (`bool *`, whether the
  rotation includes a resize),
  `..._to_interactive_done` + `..._window_interactive_done_get_angle(ev, &int32)` /
  `..._get_geometry(ev, &x, &y, &w, &h)` (x/y `int32_t`, w/h `uint32_t`) — **one**
  converter/handle now serves both `INTERACTIVE_MOVE_DONE` and
  `INTERACTIVE_RESIZE_DONE` (the separate `_move_done` / `_resize_done` handles and
  getters were removed). It exposes `_get_angle` / `_get_geometry` only; for the window
  call `tizen_core_wl_event_window_base_get_window` on the base event.
  `..._to_window_rotation` also accepts `WINDOW_ROTATION_CHANGE_DONE` events.
- **Data** (DnD/clipboard): base `tizen_core_wl_event_data_base_get_window` / `_get_source` /
  `_get_offer` / `_get_seat`; `tizen_core_wl_event_data_enter_get_position`,
  `tizen_core_wl_event_data_motion_get_position`, `tizen_core_wl_event_data_drop_get_position`;
  source side `tizen_core_wl_event_data_source_base_get_window` / `_get_source` / `_get_seat` /
  `_get_serial`, `tizen_core_wl_event_data_source_send_get_type` (owned, `free()`) / `_get_fd`,
  `tizen_core_wl_event_data_source_end_get_action` / `_get_cancelled`,
  `tizen_core_wl_event_data_source_drop_get_action`;
  `tizen_core_wl_event_data_ready_get_offer` / `_get_data` / `_get_len` / `_get_mimetype` /
  `_get_window` / `_get_seat`; `tizen_core_wl_event_data_seat_selection_get_num_types` /
  `_get_types` (do not free) / `_get_seat`.
- **Device info** (`DEVICE_ADD` / `_DEL` / `_UPDATE`):
  `tizen_core_wl_event_device_info_get_name` / `_get_identifier` (owned `char *`, `free()`),
  `_get_class`, `_get_subclass`, `_get_window`.
- **Seat changed** (`SEAT_KEYMAP_CHANGED` / `SEAT_KEYREPEAT_CHANGED`):
  `tizen_core_wl_event_seat_changed_get_display`, `tizen_core_wl_event_seat_changed_get_seat_id`
  (`unsigned int *`).
- **Connection** (`CONNECT` / `DISCONNECT`): `tizen_core_wl_event_connection_get_display`.

### Event-type table (`tizen_core_wl_event_type_e`)

Map by **name**, not by value — the underlying ids are generated at runtime.

| Ecore_Wl2 | tizen-core-wl |
|---|---|
| `ECORE_WL2_EVENT_CONNECT` / `_DISCONNECT` | `TIZEN_CORE_WL_EVENT_CONNECT` / `TIZEN_CORE_WL_EVENT_DISCONNECT` |
| `ECORE_WL2_EVENT_FOCUS_IN` / `_FOCUS_OUT` | `TIZEN_CORE_WL_EVENT_FOCUS_IN` / `TIZEN_CORE_WL_EVENT_FOCUS_OUT` |
| key down/up (via Ecore_Event) | `TIZEN_CORE_WL_EVENT_KEY_DOWN` / `TIZEN_CORE_WL_EVENT_KEY_UP` |
| `ECORE_EVENT_MOUSE_IN/OUT/MOVE` | `TIZEN_CORE_WL_EVENT_MOUSE_IN` / `TIZEN_CORE_WL_EVENT_MOUSE_OUT` / `TIZEN_CORE_WL_EVENT_MOUSE_MOVE` |
| `ECORE_EVENT_MOUSE_BUTTON_DOWN/UP` | `TIZEN_CORE_WL_EVENT_MOUSE_BUTTON_DOWN` / `TIZEN_CORE_WL_EVENT_MOUSE_BUTTON_UP` |
| `ECORE_EVENT_MOUSE_WHEEL` | `TIZEN_CORE_WL_EVENT_MOUSE_WHEEL` |
| `ECORE_EVENT_MOUSE_FRAME` | `TIZEN_CORE_WL_EVENT_MOUSE_FRAME` |
| `ECORE_EVENT_MOUSE_RELATIVE_MOVE` | `TIZEN_CORE_WL_EVENT_MOUSE_RELATIVE_MOVE` |
| `ECORE_EVENT_DETENT_ROTATE` | `TIZEN_CORE_WL_EVENT_DETENT_ROTATE` |
| `ECORE_WL2_EVENT_WINDOW_CONFIGURE` | `TIZEN_CORE_WL_EVENT_WINDOW_CONFIGURE` |
| `..._WINDOW_CONFIGURE_COMPLETE` | `TIZEN_CORE_WL_EVENT_WINDOW_CONFIGURE_COMPLETE` |
| `..._WINDOW_SHOW/HIDE/LOWER` | `TIZEN_CORE_WL_EVENT_WINDOW_SHOW` / `TIZEN_CORE_WL_EVENT_WINDOW_HIDE` / `TIZEN_CORE_WL_EVENT_WINDOW_LOWER` |
| `..._WINDOW_ACTIVATE/DEACTIVATE` | `TIZEN_CORE_WL_EVENT_WINDOW_ACTIVATE` / `TIZEN_CORE_WL_EVENT_WINDOW_DEACTIVATE` |
| `..._WINDOW_DESTROY` | `TIZEN_CORE_WL_EVENT_WINDOW_DESTROY` |
| `..._WINDOW_ICONIFY_STATE_CHANGE` | `TIZEN_CORE_WL_EVENT_WINDOW_ICONIFY_STATE_CHANGE` |
| `..._WINDOW_VISIBILITY_CHANGE` | `TIZEN_CORE_WL_EVENT_WINDOW_VISIBILITY_CHANGE` |
| `..._WINDOW_PRE_VISIBILITY_CHANGE` | `TIZEN_CORE_WL_EVENT_WINDOW_PRE_VISIBILITY_CHANGE` |
| `..._WINDOW_ROTATE` | `TIZEN_CORE_WL_EVENT_WINDOW_ROTATION` |
| `..._WINDOW_ROTATION_CHANGE_DONE` | `TIZEN_CORE_WL_EVENT_WINDOW_ROTATION_CHANGE_DONE` (tcore emits it after `send_rotation_change_done*`) |
| `..._CONFORMANT_CHANGE` | `TIZEN_CORE_WL_EVENT_WINDOW_CONFORMANT_CHANGE` |
| `..._EFFECT_START/END` | `TIZEN_CORE_WL_EVENT_WINDOW_EFFECT_START` / `TIZEN_CORE_WL_EVENT_WINDOW_EFFECT_END` |
| `..._WINDOW_INTERACTIVE_MOVE_DONE` | `TIZEN_CORE_WL_EVENT_WINDOW_INTERACTIVE_MOVE_DONE` |
| `..._WINDOW_INTERACTIVE_RESIZE_DONE` | `TIZEN_CORE_WL_EVENT_WINDOW_INTERACTIVE_RESIZE_DONE` |
| `..._WINDOW_SCREEN_ASSIGNED` | `TIZEN_CORE_WL_EVENT_WINDOW_SCREEN_ASSIGNED` |
| `..._AUX_MESSAGE` | `TIZEN_CORE_WL_EVENT_WINDOW_AUX_MESSAGE` |
| `..._DND_ENTER/LEAVE/MOTION/DROP` | `TIZEN_CORE_WL_EVENT_DATA_ENTER` / `TIZEN_CORE_WL_EVENT_DATA_LEAVE` / `TIZEN_CORE_WL_EVENT_DATA_MOTION` / `TIZEN_CORE_WL_EVENT_DATA_DROP` |
| `..._OFFER_DATA_READY` | `TIZEN_CORE_WL_EVENT_DATA_READY` |
| `..._SEAT_SELECTION` | `TIZEN_CORE_WL_EVENT_DATA_SEAT_SELECTION` |
| `..._DATA_SOURCE_SEND/END/DROP` | `TIZEN_CORE_WL_EVENT_DATA_SOURCE_SEND` / `TIZEN_CORE_WL_EVENT_DATA_SOURCE_END` / `TIZEN_CORE_WL_EVENT_DATA_SOURCE_DROP` |
| `..._DEVICE_ADDED/REMOVED` | `TIZEN_CORE_WL_EVENT_DEVICE_ADD` / `TIZEN_CORE_WL_EVENT_DEVICE_DEL` |
| `..._SEAT_KEYMAP_CHANGED` | `TIZEN_CORE_WL_EVENT_SEAT_KEYMAP_CHANGED` |
| `..._SEAT_KEYBOARD_REPEAT_CHANGED` | `TIZEN_CORE_WL_EVENT_SEAT_KEYREPEAT_CHANGED` |
| `..._POINTER_CONSTRAINTS` | `TIZEN_CORE_WL_EVENT_POINTER_LOCKED` / `TIZEN_CORE_WL_EVENT_POINTER_CONFINED` (split) |

Also new with no Ecore_Wl2 equivalent: `TIZEN_CORE_WL_EVENT_DEVICE_UPDATE`,
`TIZEN_CORE_WL_EVENT_MOUSE_BUTTON_CANCEL`,
`TIZEN_CORE_WL_EVENT_WINDOW_PREFERRED_BUFFER_TRANSFORM_CHANGE`.

**The resource id moved to its own event.** Ecore_Wl2 has no resource-id event: when
the compositor assigns the id it posts `ECORE_WL2_EVENT_WINDOW_SHOW` again, with the id
in `ev->data[0]` (`ecore_wl2_window.c`, `_tizen_resource_cb_resource_id`). tizen-core-wl
sends `TIZEN_CORE_WL_EVENT_WINDOW_SHOW` from the show call itself, without the id (the id
is requested at window create and may not have arrived yet), and reports the id in a
separate `TIZEN_CORE_WL_EVENT_WINDOW_RESOURCE_ID`
(`tizen_core_wl_surface.c`, same callback name). So a SHOW handler that reads
`ev->data[0]` (aul group id, a window-id lookup table) must be split: keep the show
logic in the WINDOW_SHOW listener and move the id logic to a WINDOW_RESOURCE_ID
listener that calls `tizen_core_wl_window_get_resource_id(win, &id)`. Until that event
the getter gives `0`; treat `0` as "not assigned yet", never as a key to match.

**Look windows up by handle, not by the old integer id.** The event getters give a
`tizen_core_wl_window_h`. A lookup that used the Ecore_Wl2 integer window id (`ev->win`,
`ecore_wl2_window_id_get`) has nothing to compare with unless you stored the handle or
the resource id for each window yourself. Check that whatever the lookup compares
against is really filled in on the tizen-core path; an id field that only the Ecore
code path sets stays `0` and the lookup silently matches nothing (or the first entry).
**Removed (no equivalent):** `GLOBAL_ADDED/REMOVED`, `SYNC_DONE`,
`OUTPUT_TRANSFORM`, `WINDOW_CREATE`, `WINDOW_OFFSCREEN`, `WINDOW_REDRAW_REQUEST`,
`AUX_HINT_ALLOWED/SUPPORTED`, `WINDOW_ROTATION_CHANGE_PREPARE`,
`WINDOW_ROTATION_CHANGE_PREPARE_DONE`, `WINDOW_ROTATION_CHANGE_REQUEST`,
`SEAT_NAME_CHANGED`, `SEAT_CAPABILITIES_CHANGED`, `DND_END`.

## Enum mapping (verified members)

Where a list below gives only suffixes, the full name is the prefix named in that bullet +
the suffix; grep [symbol-index.md](symbol-index.md) for the exact spelling.

- **Window type** (`tizen_core_wl_window_type_e`, prefix `TIZEN_CORE_WL_WINDOW_TYPE_`): `NONE, TOPLEVEL, MENU, DND,
  CUSTOM, NOTIFICATION, UTILITY, DIALOG, DOCK, SPLASH, DESKTOP, FLOATING, LAST`.
- **Window state** (`tizen_core_wl_window_state_e`, prefix `TIZEN_CORE_WL_WINDOW_STATE_`): `NONE=0, MAXIMIZED=1,
  FULLSCREEN=2, LAST`.
- **Stack mode** (`tizen_core_wl_window_stack_mode_e`, used by
  `tizen_core_wl_window_set_stack_mode`): members are
  `TIZEN_CORE_WL_WINDOW_STACK_MODE_NONE=0`, `TIZEN_CORE_WL_WINDOW_STACK_MODE_ABOVE=1`,
  `TIZEN_CORE_WL_WINDOW_STACK_MODE_BELOW=2` (note the `_MODE_` infix; not `TIZEN_CORE_WL_WINDOW_STACK_BELOW`).
- **Resize mode** (`tizen_core_wl_window_resize_mode_e`, bitflags; members are
  `TIZEN_CORE_WL_WINDOW_RESIZE_MODE_` + the suffix): `TOP, BOTTOM, LEFT, TOP_LEFT,
  BOTTOM_LEFT, RIGHT, TOP_RIGHT, BOTTOM_RIGHT` (e.g.
  `TIZEN_CORE_WL_WINDOW_RESIZE_MODE_TOP_LEFT`).
- **Modifiers / locks** (`tizen_core_wl_modifier_e`, bitflags, `tizen_core_wl.h:619`) — the
  bits behind `tizen_core_wl_event_key_get_modifiers` /
  `tizen_core_wl_event_mouse_*_get_modifiers`: `TIZEN_CORE_WL_MODIFIER_NONE` = 0x0000,
  `TIZEN_CORE_WL_MODIFIER_SHIFT` = 0x0001, `TIZEN_CORE_WL_MODIFIER_CTRL` = 0x0002,
  `TIZEN_CORE_WL_MODIFIER_ALT` = 0x0004, `TIZEN_CORE_WL_MODIFIER_WIN` = 0x0008,
  `TIZEN_CORE_WL_MODIFIER_SCROLL` = 0x0010, `TIZEN_CORE_WL_MODIFIER_NUM` = 0x0020,
  `TIZEN_CORE_WL_MODIFIER_CAPS` = 0x0040, `TIZEN_CORE_WL_MODIFIER_ALTGR` = 0x080,
  `TIZEN_CORE_WL_LOCK_SCROLL` = 0x0100, `TIZEN_CORE_WL_LOCK_NUM` = 0x0200,
  `TIZEN_CORE_WL_LOCK_CAPS` = 0x0400, `TIZEN_CORE_WL_LOCK_SHIFT` = 0x0800. The bit values
  differ from Ecore's and from the IMF `TIZEN_CORE_IMF_KEYBOARD_MODIFIERS_*` /
  `TIZEN_CORE_IMF_KEYBOARD_LOCKS_*` values — convert bit by bit (ecore-imf.md, key filtering).
- **Event flags** (`tizen_core_wl_event_flag_e`, bitflags, `:806`):
  `TIZEN_CORE_WL_EVENT_FLAG_NONE` = 0, `TIZEN_CORE_WL_EVENT_FLAG_ON_HOLD` = 1 << 0,
  `TIZEN_CORE_WL_EVENT_FLAG_ON_SCROLL` = 1 << 1, `TIZEN_CORE_WL_EVENT_FLAG_CANCEL` = 1 << 2,
  `TIZEN_CORE_WL_EVENT_FLAG_REPEAT` = 1 << 3.
- **Circular direction** (`tizen_core_wl_circular_direction_e`):
  `TIZEN_CORE_WL_CIRCULAR_DIRECTION_CLOCKWISE` = 0,
  `TIZEN_CORE_WL_CIRCULAR_DIRECTION_COUNTER_CLOCKWISE` = 1.
- **Angle** (`tizen_core_wl_window_angle_e`, prefix `TIZEN_CORE_WL_WINDOW_ANGLE_`): `0/90/180/270`.
- **Device class** (`tizen_core_wl_device_class_e`, prefix `TIZEN_CORE_WL_DEVICE_CLASS_`): `NONE, SEAT, KEYBOARD, MOUSE,
  TOUCH`. **Subclass** (prefix `TIZEN_CORE_WL_DEVICE_SUBCLASS_`): `NONE, REMOCON, VIRTUAL_KEYBOARD, VIRTUAL_REMOCON,
  VIRTUAL_MOUSE`.
- **Keygrab mode** (prefix `TIZEN_CORE_WL_KEYGRAB_`): `UNKNOWN, SHARED, TOPMOST, OVERRIDE_EXCLUSIVE, EXCLUSIVE`.
- **Drag action** (`tizen_core_wl_data_drag_action_e`, prefix `TIZEN_CORE_WL_DATA_DRAG_ACTION_`): `NONE=0, COPY=1, MOVE=2, ASK=4`.
- **Transform** (`tizen_core_wl_transform_e`, prefix `TIZEN_CORE_WL_TRANSFORM_`): `NORMAL, 90, 180, 270, FLIPPED, FLIPPED_90, FLIPPED_180, FLIPPED_270` (0..7).
- **Pointer boundary** (prefix `TIZEN_CORE_WL_POINTER_BOUNDARY_`): `NONE, TOP, RIGHT, BOTTOM, LEFT`.
- **Screen type** (`tizen_core_wl_screen_type_e`, prefix `TIZEN_CORE_WL_SCREEN_TYPE_`): `UNKNOWN=0, DEFAULT=1, SECONDARY=2`.

## Unsupported / removed (decide: drop, native re-impl, or keep on ecore)

Common Ecore_Wl2 calls with **no tizen-core-wl public equivalent**:
`ecore_wl2_window_alpha_get`, `ecore_wl2_window_conformant_get`,
`ecore_wl2_window_preferred_rotation_get`,
`ecore_wl2_window_available_rotations_get`, opaque-region APIs,
most `ecore_wl2_offer_*` advanced ops (`offer_finish`, `offer_proxy_receive`,
`offer_actions_*`, `offer_supports_mime`), `ecore_wl2_dnd_drag_end/set_actions`,
`ecore_wl2_display_registry_get/compositor_get/globals_get/shm_get` (use
`<tizen_core_wl_internal.h>`: `tizen_core_wl_display_private_bind_interface`, see "Native
handle bridging"). When this skill marks a
symbol absent, treat it as absent: re-implement on raw Wayland via the native
handles or keep that code path on Ecore behind the build flag.

## Renamed / changed since 0.1.37 (update code written against the older API)

| 0.1.37 symbol / signature | Current (0.2.20) |
|---|---|
| every function returned `tizen_core_wl_error_e` | returns `int` (same values) |
| `void *tizen_core_wl_egl_window_native_get(egl)` | `tizen_core_wl_egl_window_get_native_egl_window(egl, &native)` |
| `tizen_core_wl_display_find_window_by_wl_surface(disp, s, &win)` | `tizen_core_wl_display_private_find_window_by_wl_surface(disp, s, &win)` (`<tizen_core_wl_internal.h>`) |
| `tizen_core_wl_subsurface_get_native_surface` / `_place_above` / `_place_below` | `tizen_core_wl_subsurface_private_get_native_surface` / `_private_place_above` / `_private_place_below` (internal header) |
| `tizen_core_wl_video_shell_surface_get_native_surface` | `tizen_core_wl_video_shell_surface_private_get_native_surface` (internal header) |
| `tizen_core_wl_window_get_preferred_buffer_transform_get(...)` | `tizen_core_wl_window_get_preferred_buffer_transform(win, &tizen_core_wl_transform_e)` |
| `tizen_core_wl_event_window_base_to_interactive_move_done` / `_to_interactive_resize_done` and `..._interactive_{move,resize}_done_get_angle/get_geometry` | `tizen_core_wl_event_window_base_to_interactive_done` + `tizen_core_wl_event_window_interactive_done_get_angle/get_geometry` |
| `tizen_core_wl_data_drag_action` | `tizen_core_wl_data_drag_action_e` |
| `TIZEN_CORE_WL_ERROR_NOT_SUPPORTED` | `TIZEN_CORE_WL_ERROR_PROTOCOL_NOT_SUPPORTED` |
| `void tizen_core_wl_keygrab_info_destroy(info)` | `int tizen_core_wl_keygrab_info_destroy(info)` |
| `tizen_core_wl_keygrab_result_cb(struct wl_surface *surface, ...)` | `tizen_core_wl_keygrab_result_cb(tizen_core_wl_window_h window, ...)` |
| `tizen_core_wl_event_send_event(ev, data, type, free_cb)`; `free_cb(void *data, void *user_data)` | `tizen_core_wl_event_send_event(ev, data, type, free_cb, user_data)`; `free_cb(void *event_data, void *user_data)` |
| gesture callbacks `(void *user_data, int mode, ...)` (`<tizen_core_wl_gesture.h>`) | user data moved last and `mode`/`edge` typed: e.g. `tizen_core_wl_gesture_tap_cb(tizen_core_wl_gesture_mode_e mode, int fingers, int repeats, void *user_data)` |
| `tizen_core_wl_display_core_h` / `_s` | removed (no replacement needed) |

New public API worth knowing: `tizen_core_wl_display_get_native_display`,
`tizen_core_wl_window_get_native_surface`, `tizen_core_wl_seat_get_native_keymap`,
`tizen_core_wl_window_get_resource_id`, `tizen_core_wl_window_get_type`,
`tizen_core_wl_window_set_transparent`, `tizen_core_wl_window_set_video_mode`,
`tizen_core_wl_window_get_app_screen_size`,
`tizen_core_wl_window_add_background_blur_rect` / `..._clear_background_blur_rects`,
`tizen_core_wl_window_send_rotation_change_done_with_size` +
`TIZEN_CORE_WL_EVENT_WINDOW_ROTATION_CHANGE_DONE`,
`tizen_core_wl_input_generator_create_with_cb`, and the subsurface video helpers
`tizen_core_wl_subsurface_prepare_video_surface` / `..._set_video_destination` /
`..._set_video_rotation` (`tizen_core_wl_subsurface_rotation_e`).
