# Build & packaging: ecore -> tcore

> Verified against tizen-core 0.4.9, tizen-core-imf 0.2.32, tizen-core-wl 0.2.20 (branch `tizen`, 2026-12-15), cross-checked against dali-adaptor's `TIZEN_WAYLAND_BACKEND`/`USE_TCORE_BACKEND` build — provenance, not a version you must match. The pkg-config module names, includes, and link flags below did not change since the previous revision (0.4.2 / 0.2.16 / 0.1.37).

## pkg-config / include / link mapping

| EFL pkg-config | tcore pkg-config | include | link flag |
|---|---|---|---|
| `ecore` | `tizen-core` | `<tizen_core.h>` | `-ltizen-core` |
| `ecore-imf` | `tizen-core-imf` | `<tizen_core_imf.h>` | `-ltizen-core-imf` |
| `ecore-wl2` | `tizen-core-wl` | `<tizen_core_wl.h>` (+ `<tizen_core_wl_internal.h>`) | `-ltizen-core-wl` |
| `eina` | *(none)* | `<stdbool.h>`, GLib | `tizen-core.pc` `Requires:` only `capi-base-common`, and the tizen-core and tizen-core-imf headers do not include GLib. `<tizen_core_wl.h>` **does** (`#include <glib.h>`, `tizen_core_wl.h:56`) and `tizen-core-wl.pc` requires `glib-2.0`, so a module that uses tizen-core-wl gets GLib with it. A module that uses only tizen-core / tizen-core-imf and needs `GList`/GLib must add `pkgconfig(glib-2.0)` (CMake) / `dependency('glib-2.0')` (meson) itself. |

`tizen-core-imf` and `tizen-core-wl` both `Requires: tizen-core` in their `.pc`, so
adding the component pulls in the base automatically. `tizen-core-wl.pc` also
requires `glib-2.0` and the Wayland client libraries (so GLib arrives with it);
`tizen-core.pc` requires only `capi-base-common`. The devel package still installs
`<tizen_core_wl_internal.h>` next to the public headers. The component `.pc` files set
`Cflags` to the component include dir, so plain `#include <tizen_core_wl.h>` /
`#include <tizen_core_imf.h>` resolves (the headers are installed under
`<includedir>/tizen-core-wl/` and `<includedir>/tizen-core-imf/`).

Confirm on the target before editing build files:

```sh
pkg-config --exists tizen-core    && echo ok
pkg-config --exists tizen-core-imf && echo ok
pkg-config --exists tizen-core-wl  && echo ok
pkg-config --cflags --libs tizen-core-wl
```

## Recommended pattern: a backend flag for staged migration

Migrate one subsystem at a time and keep the ecore path building. Select the
backend at configure time with a cache variable that derives `USE_TCORE_BACKEND`.
This mirrors the approach used in the dali-adaptor reference work.

### CMake

```cmake
# Backend selection: ECORE (default) or TCORE
SET(TIZEN_WAYLAND_BACKEND "ECORE" CACHE STRING "Tizen Wayland backend: ECORE or TCORE")
SET_PROPERTY(CACHE TIZEN_WAYLAND_BACKEND PROPERTY STRINGS ECORE TCORE)
IF(TIZEN_WAYLAND_BACKEND STREQUAL "TCORE")
  SET(USE_TCORE_BACKEND ON)
ELSE()
  SET(USE_TCORE_BACKEND OFF)
ENDIF()

IF(USE_TCORE_BACKEND)
  PKG_CHECK_MODULES(TCORE    REQUIRED tizen-core)
  PKG_CHECK_MODULES(TCORE_WL REQUIRED tizen-core-wl)
  PKG_CHECK_MODULES(TCORE_IMF REQUIRED tizen-core-imf)
  ADD_DEFINITIONS(-DUSE_TCORE_BACKEND)
ELSE()
  PKG_CHECK_MODULES(ECORE_WL2 REQUIRED ecore-wl2)
  PKG_CHECK_MODULES(ECORE_IMF REQUIRED ecore-imf)
ENDIF()
```

Use separate source lists so each backend compiles only its files:

```cmake
IF(USE_TCORE_BACKEND)
  LIST(APPEND backend_srcs src/.../tcore_wl/window-base-tcore-wl.cpp ...)
ELSE()
  LIST(APPEND backend_srcs src/.../ecore_wl/window-base-ecore-wl.cpp ...)
ENDIF()
```

A single umbrella header keeps `#include`s in one place:

```c
// dali-tcore-wl.h
#ifdef USE_TCORE_BACKEND
#include <tizen_core_wl.h>
#include <tizen_core_wl_internal.h>   // native wl_surface / wl_display bridge
#else
#include <Ecore_Wl2.h>
#endif
```

### meson

```meson
backend = get_option('tizen_wayland_backend')   # combo: 'ecore' / 'tcore'
if backend == 'tcore'
  tcore_deps = [
    dependency('tizen-core'),
    dependency('tizen-core-wl'),
    dependency('tizen-core-imf'),
  ]
  add_project_arguments('-DUSE_TCORE_BACKEND', language: ['c', 'cpp'])
else
  ecore_deps = [dependency('ecore-wl2'), dependency('ecore-imf')]
endif
```

### RPM `.spec`

Drive the backend from a spec macro and swap BuildRequires. dali-adaptor, the reference
project, exposes a 0/1 switch and derives the backend name from it
(`packaging/dali-adaptor.spec:76-87`), then passes `-DTIZEN_WAYLAND_BACKEND=TCORE` to CMake
(`:381-382`):

```spec
# (abridged) BUILD_TCORE_ENABLE: 0 (default) = ECORE, 1 = TCORE.   gbs build ... --define "BUILD_TCORE_ENABLE 1"
%{!?BUILD_TCORE_ENABLE:%global BUILD_TCORE_ENABLE 0}
%global tizen_wayland_backend ECORE
%if "%{BUILD_TCORE_ENABLE}" == "1"
%global tizen_wayland_backend TCORE
%endif
```

Then swap the BuildRequires on `tizen_wayland_backend`:

```spec
%if "%{?tizen_wayland_backend}" == "TCORE"
BuildRequires:  pkgconfig(tizen-core)
BuildRequires:  pkgconfig(tizen-core-wl)
BuildRequires:  pkgconfig(tizen-core-imf)
%else
BuildRequires:  pkgconfig(ecore-wl2)
BuildRequires:  pkgconfig(ecore-imf)
%endif
```

Pass it through at build configure (e.g. `-DTIZEN_WAYLAND_BACKEND=%{?tizen_wayland_backend}`
for CMake).

### Still needed alongside tcore

Swapping `ecore-*` for `tizen-core*` does not remove every other dependency. In
dali-adaptor's TCORE build (`packaging/dali-adaptor.spec`, around `:96-194`) these stay or
change to a tcore variant — check your module for the same kind:

- raw Wayland / EGL: `wayland-client`, `wayland-egl`, `wayland-egl-tizen`, `egl`, `libtbm`,
  `input-method-client` — anything the module still does on raw Wayland (bound globals,
  `wl_egl_window`, text-input protocols) keeps its own pkg-config entry;
- app-framework variants: `app-core-tcore-cpp` instead of `app-core-ui-cpp`,
  `appcore-widget-base-tcore`, `component-based-core-base-tcore` (and
  `screen_connector_provider_tcore`) — if the module sits on an app framework, it needs the
  framework's tcore flavour, not just tizen-core.

**EGL.** `tizen_core_wl_egl_window_*` offers resize, window/buffer transform, sync fd and
front-buffer rendering only (no rotation-with-resize, capability or serial API). dali's tcore
backend therefore keeps a raw `wl_egl_window` on the window's `wl_surface` and uses
`wayland-egl-tizen` for rotation — see "EGL window" in [ecore-wl2.md](ecore-wl2.md).

## Coexistence notes

- The display cache shares the underlying core resources among **tcore-wl display
  handles** that connect to the same Wayland display, and it is **on by default
  (`true`)** — calling `set_use_cache(disp, true)` changes nothing. Prefer one display handle
  owned by one component ("Display ownership and teardown" in ecore-wl2.md). For a thread that needs an independent connection with its own event
  sources, call `tizen_core_wl_display_set_use_cache(disp, false)` before
  `tizen_core_wl_display_connect()`. The header makes **no** claim about sharing a
  socket with an EFL `ecore-wl2` connection — do not assume cross-framework socket
  sharing.
- `tizen_core_imf_context_set_client_window(ctx, void *window)` takes the native
  window as an opaque `void*`. In the tcore path pass a `tizen_core_wl_window_h`
  cast to `void*` (as the official sample and migration guide do). There is **no
  documented contract** for passing an `Ecore_Wl2_Window*`, so do not rely on it in
  a tcore-only build.
- The tcore event loop is a `tizen_core` task (see ecore-mainloop.md). If the app
  still runs an Ecore main loop, integrate carefully — do not run two blocking
  loops on the same thread; migrate the main loop last, or bridge via a tcore
  source on the ecore loop's fd during the transition. If an app framework runs the loop,
  you do not create one at all ("Who owns the loop" in ecore-mainloop.md).
- EFL itself contains an Ecore-on-tizen-core backend (`efl/src/lib/ecore/tizen-core/`, meson
  option `tizen-core`, built with `-Dtizen-core=false` in `packaging/efl.spec:1189`). It is a
  readable reference for how enterers, timers and fd handlers sit on tizen-core sources; its
  correctness was not reviewed for this skill.

## Once-over after switching the flag on

```sh
# nothing ecore should remain compiled into the tcore build:
grep -rn -e 'ecore_wl2_' -e 'Ecore_Wl2' -e 'ecore_imf_' -e 'Ecore_IMF' build_tcore/  # expect none in tcore srcs
# every tcore symbol used must exist in the headers:
for s in $(grep -rhoE 'tizen_core_(wl|imf)?_?[a-z_]+' src/ | sort -u); do
  grep -qrn "$s" "$(pkg-config --variable=includedir tizen-core)"/tizen-core* || echo "MISSING: $s"
done
```
