# Build & packaging: eldbus -> gio-2.0

> Verified against the `eldbus.pc` / `libeldbus.so` of efl 1.25.1 and the `gio-2.0.pc` / `gio-unix-2.0.pc` / `libgio-2.0.so` of GLib 2.80.5 in a Tizen build sysroot — provenance, not a version you must match.

## pkg-config / include / link mapping

| Eldbus | GDBus | include | link |
|---|---|---|---|
| `eldbus` (`libeldbus.so`) | `gio-2.0` | `<gio/gio.h>` | `-lgio-2.0 -lgobject-2.0 -lglib-2.0` |
| passing file descriptors (`h`) | `gio-unix-2.0` in addition | `<gio/gunixfdlist.h>` | same libraries, extra include path |

Logging is not part of this migration: keep whatever the file already logs with.

`gio-2.0.pc` requires `glib-2.0` and `gobject-2.0`, so one module brings all three.

What each library drags in at run time:

| Library | Depends on |
|---|---|
| `libeldbus.so` | `libeina`, `libeo`, `libefl`, `libecore`, **`libdbus-1`** |
| `libgio-2.0.so` | `libglib-2.0`, `libgobject-2.0`, `libgmodule-2.0`, `libz`, `libmount` — **no `libdbus-1`** |

So dropping Eldbus removes the D-Bus code's need for four EFL libraries and
libdbus. Whether they actually leave the binary depends on the rest of the code
(see "Verify" below).

## Build files

### CMake

```cmake
# before
PKG_CHECK_MODULES(ELDBUS REQUIRED eldbus)

# after
PKG_CHECK_MODULES(GIO REQUIRED gio-2.0)
# only if file descriptors are passed over D-Bus:
PKG_CHECK_MODULES(GIO_UNIX REQUIRED gio-unix-2.0)
```

Replace the `ELDBUS_*` variables (`_CFLAGS`, `_INCLUDE_DIRS`, `_LDFLAGS`,
`_LIBRARIES`) wherever they are used with the `GIO_*` ones. Change nothing else in
the build file: do not reorder link lines, move flags between variables, or
"clean up" neighbouring dependencies.

### meson

```meson
# before
deps += dependency('eldbus')
# after
deps += dependency('gio-2.0')
```

### autotools

```m4
dnl before
PKG_CHECK_MODULES(DEPS, [eldbus dlog])
dnl after: replace the module inside the existing list
PKG_CHECK_MODULES(DEPS, [gio-2.0 dlog])
```

The `*_CFLAGS` / `*_LIBS` variable names stay the same, so `Makefile.am` needs no
change.

### Eldbus that came in transitively

If `eldbus` is not listed anywhere (it arrived through another module's `.pc`,
e.g. `pkgconfig(enlightenment)`), there is nothing to remove. Add `gio-2.0` to the
build file's module list **and** `BuildRequires: pkgconfig(gio-2.0)` to the
`.spec` — the second is easy to forget.

### RPM `.spec`

```spec
# before
BuildRequires:  pkgconfig(eldbus)
# after
BuildRequires:  pkgconfig(gio-2.0)
```

Add `pkgconfig(gio-2.0)` even if the package happened to build without it before:
a package can pick GIO up transitively today and break when that other dependency
changes.

### Staged migration

If the project keeps an EFL build and an EFL-free build side by side, put the
Eldbus/GDBus choice under the **existing** backend flag (for example
`USE_TCORE_BACKEND` from the `ecore-to-tcore` skill) and keep the two
implementations in **separate source files** selected by the build, not in
`#ifdef` blocks inside one file. Eldbus and GDBus differ in callback signatures,
value model and lifetime; interleaving them in one function is unreadable and
error-prone. A feature being available must not silently change with the D-Bus
backend — if a build option used to depend on "eldbus found", make it depend on
"gio found" **and** check the platforms where that newly turns the feature on.

## Includes

`<Eldbus.h>` pulls in `<Eina.h>`, `<Eo.h>` and `<Efl.h>`. After replacing it with
`<gio/gio.h>`:

- If the file still uses Eina types for non-D-Bus reasons, it now needs its own
  `#include <Eina.h>` (and the build needs `eina` listed explicitly — it used to
  arrive through `eldbus.pc`'s `Requires`). That is a build fix, not a reason to
  convert those types.
- `<gio/gio.h>` includes `<glib.h>` and `<glib-object.h>`.

## Tizen: "deprecated" warnings on every `g_dbus_*` call

Tizen's GLib headers append `TIZEN_PUBLIC_DEPRECATED_API` to the GDBus
declarations. The macro expands to a `deprecated` attribute **only when the build
defines `TIZEN_DEPRECATION`**; otherwise it expands to nothing. It marks GDBus as
not part of the public application API — it is **not** an upstream GLib
deprecation and the functions are fully supported for platform code.

If the package defines `-DTIZEN_DEPRECATION` (many platform CMake files do, often
together with `-DDEPRECATION_WARNING`) you will get
`warning: 'g_dbus_connection_call' is deprecated` for every call, which becomes a
build failure under `-Werror`. This is a packaging decision, not a code problem.
Do not try to fix it by switching API. Report it and let the user choose between
the usual remedies (not defining `TIZEN_DEPRECATION` for this target, or
`-Wno-deprecated-declarations` for the affected sources).

## Verify

After a successful build, check the artifacts rather than trusting the compile:

```sh
# Eldbus is gone from the dynamic section
readelf -d path/to/binary-or-lib | grep NEEDED | grep -Ei 'eldbus'

# no Eldbus symbol is still referenced
nm -D --undefined-only path/to/binary-or-lib | grep -E ' eldbus_'

# no Eldbus identifier left in the sources built for this configuration
grep -rnwE 'eldbus_[a-z0-9_]+|Eldbus_[A-Za-z0-9_]+|ELDBUS_[A-Z0-9_]+' src/

# the package no longer requires it
rpm -qp --requires path/to/package.rpm | grep -i eldbus
```

All four should print nothing. `libeina` / `libecore` / `libdbus-1` may legitimately
remain if other code in the target still uses them — list what remains and why
instead of chasing it inside this migration.

When a project builds more than one binary from the same sources (for example a
normal and a reduced-feature variant), run the checks on **each** of them.

## Run-time check

GDBus needs the same environment Eldbus did: `DBUS_SESSION_BUS_ADDRESS` for the
session bus, and the bus policy / security configuration for the names and
interfaces involved is unchanged because the wire protocol is the same. On the
target, `gdbus` and `dbus-send` can still be used to poke the service, and
`dbus-monitor` shows identical traffic before and after — comparing the two
captures is a good regression test for a service migration.
