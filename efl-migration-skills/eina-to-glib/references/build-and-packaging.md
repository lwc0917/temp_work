# Build & packaging: eina -> glib-2.0

> Verified against efl 1.25.1 packaging (`eina.pc`, `libeina.so`) and GLib 2.80.5 `.pc` files in a Tizen build sysroot — provenance, not a version you must match.

## pkg-config / include / link mapping

| Eina | Replacement | include | link |
|---|---|---|---|
| `eina` (`libeina.so`) | `glib-2.0` | `<glib.h>` (+ `<glib/gstdio.h>` for `g_unlink`/`g_stat`) | `-lglib-2.0` |
| module loading (`eina_module_*`) | `gmodule-2.0`, or `dl` for plain `dlopen` | `<gmodule.h>` / `<dlfcn.h>` | `-lgmodule-2.0` / `-ldl` |
| logging (`eina_log_*`) | `dlog` | `<dlog.h>` | `-ldlog` |
| threads, semaphores, barriers | `pthread` (libc) | `<pthread.h>`, `<semaphore.h>` | `-pthread` |

Only add what the code uses. `gobject-2.0` and `gio-2.0` are **not** needed for
anything in this skill's tables — do not add them.

`<Eina.h>` pulls in every Eina header and, through them, `<stdio.h>`,
`<stdlib.h>`, `<string.h>`, `<unistd.h>`, `<math.h>`, `<sys/types.h>`,
`<sys/stat.h>`, `<pthread.h>` and `<errno.h>`. After removing it, files that
relied on those transitive includes need them spelled out. `<glib.h>` brings
`<stdlib.h>`, `<string.h>`, `<limits.h>`, `<errno.h>` and `<time.h>`, but **not**
`<stdio.h>`, `<unistd.h>`, `<math.h>` or `<stdbool.h>` — expect "implicit
declaration" errors for `printf`, `close`, `fabs` and "unknown type name `bool`"
until those includes are added.

## Decide first: can `libeina` actually leave the binary?

`libeina.so` is a dependency of **every** EFL library. If the target still links
`ecore`, `ecore-wl2`, `evas`, `elementary`, `eldbus`, … then `libeina` is loaded
regardless, and the Eina types at those API boundaries (`Eina_List *` results,
`Eina_Bool` callbacks) must stay. The same is true for a plug-in module whose
host application links EFL (e.g. an Enlightenment module: its spec may list only
`pkgconfig(enlightenment)`). Check the host first: one that has itself moved off
EFL (no EFL module in its `.pc` requirements, no EFL header in its public
headers) does not keep `libeina` loaded. Converting the internal code is then a **partial
migration**: it removes Eina from the module's own code but not from the
process.

Check what else in the target needs EFL before starting:

```sh
grep -rhoE 'pkgconfig\((eina|ecore[a-z0-9-]*|evas|elementary|eldbus|edje|eet|eo|efl[a-z0-9-]*|enlightenment)\)' packaging/*.spec | sort | uniq -c
grep -rhoE '#include *<(Eina|Ecore[A-Za-z0-9_]*|Evas|Elementary|Eldbus|Edje|Eet|Eo|Efl[A-Za-z0-9_]*)\.h>' src/ | sort | uniq -c
```

- Only `eina` is left (or the other EFL modules are being removed in the same
  change, e.g. with the `ecore-to-tcore` skill): proceed with a full migration.
- Other EFL modules or an EFL-based host stay:
  - interactive: stop and tell the user what the conversion would and would not
    achieve (`libeina` stays loaded) before changing code;
  - the request already asks for a partial result, or the run is non-interactive
    and nobody can answer: do not stall. Convert everything that is not at an EFL
    boundary, leave the boundary types as they are, and put "libeina remains
    because …" (the modules or host that keep it) at the top of the final report.

## Staged migration behind the existing backend flag

If the project already selects an EFL-free backend with a build flag (for example
`USE_TCORE_BACKEND` from the `ecore-to-tcore` skill), put the Eina removal under
**that same flag**. Do not add a second switch.

Two workable shapes:

1. **Separate source files per backend** (preferred when the project already
   splits files): the tcore-side files use GLib only; the ecore-side files keep
   Eina untouched.
2. **A thin compatibility header** for code shared by both backends, limited to
   scalar types and attribute macros:

```c
// compat-types.h — shared code includes this instead of <Eina.h>
#ifdef USE_TCORE_BACKEND
#  include <stdbool.h>
#  include <glib.h>
#else
#  include <Eina.h>
#endif
```

Do **not** hide containers behind macros that expand to either `Eina_List` or
`GList` calls. The two differ in complexity, key ownership and replace semantics
(see [pitfalls.md](pitfalls.md)); a macro layer makes both backends subtly wrong.
Shared code that needs a container should use the GLib one in both builds — GLib
is available either way. (GLib-only helper macros that the project already ships
are a different thing and are fine — see
[containers.md](containers.md#project-provided-glib-helper-macros).)

### CMake

```cmake
IF(USE_TCORE_BACKEND)
  PKG_CHECK_MODULES(GLIB REQUIRED glib-2.0)
  PKG_CHECK_MODULES(DLOG REQUIRED dlog)
ELSE()
  PKG_CHECK_MODULES(EINA REQUIRED eina)
ENDIF()
```

### meson

```meson
if get_option('tcore_backend')
  deps += [dependency('glib-2.0'), dependency('dlog')]
else
  deps += dependency('eina')
endif
```

### RPM `.spec`

```spec
%if "%{?tcore_backend}" == "1"
BuildRequires:  pkgconfig(glib-2.0)
BuildRequires:  pkgconfig(dlog)
%else
BuildRequires:  pkgconfig(eina)
%endif
```

An unconditional migration is the same without the `ELSE`/`%else` branch: delete
the `eina` lines, add `glib-2.0`.

## The package's own `.pc` file and public headers

If the library being migrated installs headers that mention Eina types, its
consumers are affected:

| Situation | Action |
|---|---|
| Public header uses `Eina_Bool` | switch to `bool` (`<stdbool.h>`): same size, no ABI change. Do **not** use `gboolean`. A field or parameter that carries flag bits or counts becomes `unsigned char` instead ([types-and-macros.md](types-and-macros.md#booleans)). |
| Public header returns/takes `Eina_List *`, `Eina_Hash *`, `Eina_Stringshare *`, `Eina_Rectangle *` | API and ABI break. Changing the type needs the consumers migrated together and a soname/version decision — raise it with the user before editing. |
| `.pc` has `Requires: eina` | replace with `glib-2.0` only if a public header now includes `<glib.h>`; otherwise move GLib to `Requires.private` |
| Public header includes `<Eina.h>` only for `EAPI` / attribute macros | define the project's own export macro and drop the include |

## Verify the dependency is really gone

Compile-clean is not proof. Check the built artifacts. This is the one recipe;
SKILL.md Step 9 uses the same commands.

```sh
# 1. no Eina/EFL library in the dynamic section
readelf -d path/to/libfoo.so | grep NEEDED | grep -Ei 'eina|ecore|evas|efl|eo\.so|elementary|eldbus'

# 2. no unresolved Eina symbol
nm -D --undefined-only path/to/libfoo.so | grep -E ' (eina_|_eina_|EINA_)'

# 3. no Eina identifier left in the sources that are compiled for this backend
grep -rnwE 'Eina_[A-Za-z0-9_]+|EINA_[A-Z0-9_]+|eina_[a-z0-9_]+' src/

# 4. the package no longer requires it
rpm -qp --requires path/to/foo-*.rpm | grep -Ei 'eina|efl|ecore'
```

- **Full migration (EFL-free target):** all four print nothing. If the first
  command still shows `libeina.so`, something linked in still uses it — find it
  with the second command before assuming a stale build.
- **Partial migration:** commands 1, 2 and 4 may still show EFL; command 3 must
  show only the boundary sites (EFL/host API calls and the `Eina_*` values they
  take or return) that the final report lists. Any other hit is unfinished work.

Two gaps the commands above do not cover:

- A converted file that is not in the build is never compiled, so a wrong name in
  it is never reported. Confirm every edited `.c` file is built (`make -n`,
  `compile_commands.json`, or the `*_SOURCES` / `sources` lists).
- Grep the edited files for the names in
  [pitfalls.md §16](pitfalls.md#16-symbols-that-do-not-exist).

## Run-time effects of dropping `eina_init()`

Removing the last `eina_init()` call also removes what it did at startup: seeding
`rand()`, a `dladdr()` call and a scan of the Eina mempool module directories, one
pipe (two file descriptors), and creation of `~/.run` when `XDG_RUNTIME_DIR` is
unset. None of this needs a replacement. One side effect can matter: code that
called `rand()` without its own `srand()` was being seeded by `eina_init()` — add
an explicit seed, or use `g_random_int()`.
