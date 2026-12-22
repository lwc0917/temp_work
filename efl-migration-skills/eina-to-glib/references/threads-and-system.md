# Eina locks, threads, files, modules, memory -> GLib / POSIX

> Verified against efl 1.25.1 (`src/lib/eina`, Tizen fork) and GLib 2.80.5 (Tizen build sysroot) — provenance, not a version you must match. GLib symbols newer than 2.58 carry a "since" note.

## Locks

GLib lock types need no allocation: a zero-filled static `GMutex`, `GRecMutex`,
`GRWLock` or `GCond` is valid without an init call. Call the `*_init` function for
ones embedded in heap structs and the `*_clear` function before freeing them.

| Eina | GLib / POSIX | Notes |
|---|---|---|
| `Eina_Lock` + `eina_lock_new(&m)` | `GMutex` + `g_mutex_init(&m)` | |
| `eina_lock_recursive_new(&m)` | `GRecMutex` + `g_rec_mutex_init(&m)` | a **different type**: every `take`/`release` on that lock becomes `g_rec_mutex_lock` / `g_rec_mutex_unlock` |
| `eina_lock_free(&m)` | `g_mutex_clear(&m)` | |
| `eina_lock_take(&m)` | `g_mutex_lock(&m)` | returns `void`; drop `== EINA_LOCK_SUCCEED` checks |
| `eina_lock_take_try(&m)` | `g_mutex_trylock(&m)` | `TRUE` when acquired, same truthiness as `EINA_LOCK_SUCCEED` |
| `eina_lock_release(&m)` | `g_mutex_unlock(&m)` | |
| `Eina_Spinlock` + `eina_spinlock_new/take/take_try/release/free` | `GMutex` (same calls as above) | GLib has no spinlock; `pthread_spinlock_t` if a spinlock is truly required |
| `Eina_RWLock` + `eina_rwlock_new(&l)` / `eina_rwlock_free(&l)` | `GRWLock` + `g_rw_lock_init(&l)` / `g_rw_lock_clear(&l)` | |
| `eina_rwlock_take_read(&l)` | `g_rw_lock_reader_lock(&l)` | |
| `eina_rwlock_take_write(&l)` | `g_rw_lock_writer_lock(&l)` | |
| `eina_rwlock_release(&l)` | `g_rw_lock_reader_unlock(&l)` **or** `g_rw_lock_writer_unlock(&l)` | Eina has one release call; GLib needs the one matching how the lock was taken |
| `Eina_Condition` + `eina_condition_new(&c, &m)` | `GCond` + `g_cond_init(&c)` | Eina binds the mutex at creation; GLib takes it at each wait |
| `eina_condition_wait(&c)` | `g_cond_wait(&c, &m)` | re-check the predicate in a loop (spurious wakeups, as before) |
| `eina_condition_timedwait(&c, seconds)` | `g_cond_wait_until(&c, &m, g_get_monotonic_time() + (gint64)(seconds * G_TIME_SPAN_SECOND))` | relative `double` seconds -> absolute monotonic microseconds; both return false on timeout |
| `eina_condition_signal(&c)` / `eina_condition_broadcast(&c)` | `g_cond_signal(&c)` / `g_cond_broadcast(&c)` | |
| `eina_condition_free(&c)` | `g_cond_clear(&c)` | |
| `Eina_Semaphore` + `eina_semaphore_new(&s, n)` / `eina_semaphore_lock(&s)` / `eina_semaphore_release(&s, 1)` / `eina_semaphore_free(&s)` | POSIX `sem_t` + `sem_init(&s, 0, n)` / `sem_wait(&s)` / `sem_post(&s)` / `sem_destroy(&s)` | GLib has no semaphore. Eina posts **once** regardless of the count argument. |
| `Eina_Barrier` + `eina_barrier_new/wait/free` | `pthread_barrier_t` + `pthread_barrier_init/wait/destroy` | GLib has no barrier |
| `Eina_TLS` + `eina_tls_new(&key)` / `eina_tls_cb_new(&key, cb)` | `static GPrivate key = G_PRIVATE_INIT(cb);` (`NULL` for no destructor) | static only; nothing to create |
| `eina_tls_get(key)` / `eina_tls_set(key, v)` | `g_private_get(&key)` / `g_private_set(&key, v)` | |
| `eina_tls_free(key)` | delete | a `GPrivate` is never freed |

`eina_lock_take` can report `EINA_LOCK_DEADLOCK` in debug builds; `g_mutex_lock`
has no such diagnostic. Locking a `GMutex` twice from one thread simply hangs.

## Threads

```c
// Eina
static void *_worker(void *data, Eina_Thread t) { ...; return result; }
Eina_Thread th;
eina_thread_create(&th, EINA_THREAD_NORMAL, -1, _worker, data);
void *ret = eina_thread_join(th);

// GLib
static gpointer _worker(gpointer data) { ...; return result; }
GThread *th = g_thread_new("worker", _worker, data);
gpointer ret = g_thread_join(th);        // also releases the GThread reference
```

| Eina | GLib | Notes |
|---|---|---|
| `Eina_Thread` (`uintptr_t`, a `pthread_t`) | `GThread *` (reference-counted object) | |
| `Eina_Thread_Cb` — `void *(*)(void *data, Eina_Thread t)` | `GThreadFunc` — `gpointer (*)(gpointer data)` | the thread-id parameter is gone; use `g_thread_self()` inside |
| `eina_thread_create(&t, prio, affinity, cb, data)` | `g_thread_new(name, cb, data)` | aborts on failure; `g_thread_try_new(name, cb, data, &error)` to handle it |
| `eina_thread_join(t)` | `g_thread_join(t)` | a thread that is never joined needs `g_thread_unref(t)` |
| `eina_thread_self()` | `g_thread_self()` | |
| `eina_thread_equal(a, b)` | `a == b` | |
| `eina_thread_name_set(t, name)` | the `name` argument of `g_thread_new` | |
| priority argument (`EINA_THREAD_BACKGROUND`, …) / `affinity` argument | `pthread_setschedparam` / `sched_setaffinity` called inside the thread | no GLib API |
| `eina_thread_cancel(t)`, `eina_thread_cancellable_set(...)`, `eina_thread_cancel_checkpoint()`, `eina_thread_cancellable_run(...)` | a cooperative stop flag (`g_atomic_int_set` / `g_atomic_int_get`) | GLib has no thread cancellation |
| `eina_cpu_count()` | `g_get_num_processors()` | |
| `eina_cpu_page_size()` | `sysconf(_SC_PAGESIZE)` | |

**Signal mask difference.** `eina_thread_create` blocks `SIGPIPE`, `SIGALRM`,
`SIGCHLD`, `SIGUSR1`, `SIGUSR2`, `SIGHUP`, `SIGQUIT`, `SIGINT`, `SIGTERM` and (where
defined, as on Linux) `SIGPWR` in the new thread. A `g_thread_new` thread inherits the creator's mask unchanged, so
process signals can now be delivered on the worker. If the process handles any of
those signals, block them around the creation:

```c
sigset_t set, old;
sigemptyset(&set);
sigaddset(&set, SIGTERM);   /* ... the signals the process handles ... */
pthread_sigmask(SIG_BLOCK, &set, &old);
GThread *th = g_thread_new("worker", _worker, data);
pthread_sigmask(SIG_SETMASK, &old, NULL);
```

### Main-thread check

```c
// Eina: the thread that first called eina_init()
if (eina_main_loop_is()) ...

// GLib: remember the thread yourself
static GThread *_main_thread;            /* set once at startup: _main_thread = g_thread_self(); */
if (g_thread_self() == _main_thread) ...
```

### Eina_Thread_Queue -> GAsyncQueue

The two are shaped differently. An Eina thread queue hands out **message memory
inside the queue** (`eina_thread_queue_send(q, size, &ref)` returns a block to
fill, then `eina_thread_queue_send_done(q, ref)`). `GAsyncQueue` transports
**pointers** you allocate.

| Eina | GAsyncQueue |
|---|---|
| `eina_thread_queue_new()` | `g_async_queue_new()` or `g_async_queue_new_full(item_free)` |
| `msg = eina_thread_queue_send(q, sizeof(Msg), &ref); ...fill...; eina_thread_queue_send_done(q, ref);` | `Msg *msg = g_new0(Msg, 1); ...fill...; g_async_queue_push(q, msg);` |
| `msg = eina_thread_queue_wait(q, &ref); ...use...; eina_thread_queue_wait_done(q, ref);` | `Msg *msg = g_async_queue_pop(q); ...use...; g_free(msg);` |
| `eina_thread_queue_poll(q, &ref)` | `g_async_queue_try_pop(q)` |
| `eina_thread_queue_pending_get(q)` | `g_async_queue_length(q)` |
| `eina_thread_queue_free(q)` | `g_async_queue_unref(q)` |
| `eina_thread_queue_fd_set(q, fd)` / `eina_thread_queue_parent_set(q, parent)` | none | no wake-fd or queue chaining; wake the receiving loop with your own `eventfd`, or with the main-loop facility the project already uses |

`g_async_queue_push` rejects `NULL` items.

## Files and directories

Include `<glib/gstdio.h>` for `g_unlink`, `g_stat`, `g_rename`.

| Eina | GLib | Notes |
|---|---|---|
| `eina_file_open(path, shared)` + `eina_file_map_all(f, rule)` | `GMappedFile *mf = g_mapped_file_new(path, FALSE, &error);` + `g_mapped_file_get_contents(mf)` | read-only mapping |
| `eina_file_size_get(f)` | `g_mapped_file_get_length(mf)` | |
| `eina_file_map_free(f, map)` + `eina_file_close(f)` | `g_mapped_file_unref(mf)` | |
| whole-file read where mapping is not required | `g_file_get_contents(path, &contents, &length, &error)` + `g_free(contents)` | |
| `eina_file_map_new` (partial map), `eina_file_map_populate`, `eina_file_map_faulted`, `eina_file_refresh`, `eina_file_virtualize` | none | use `mmap`/`madvise` directly; see the SIGBUS note below |
| `eina_file_ls(dir)` / `eina_file_direct_ls(dir)` / `eina_file_stat_ls(dir)` | `GDir *d = g_dir_open(dir, 0, &error);` + `g_dir_read_name(d)` + `g_dir_close(d)` | Eina yields **full paths** as stringshares you must delete; GLib yields **entry names** owned by the `GDir` — build the path with `g_build_filename(dir, name, NULL)` |
| `eina_file_dir_list(dir, recursive, cb, data)` | `GDir` loop (recurse yourself) | |
| `eina_file_mkstemp(tmpl, &path)` | `g_mkstemp(tmpl_buffer)` (edits a writable template in place) or `g_file_open_tmp(tmpl, &path, &error)` | |
| `eina_file_mkdtemp(tmpl, &path)` | `g_dir_make_tmp(tmpl, &error)` | returns the new path |
| `eina_file_unlink(path)` | `g_unlink(path) == 0` | |
| `eina_file_path_sanitize(path)` | `g_canonicalize_filename(path, NULL)` (since 2.58) | both make the path absolute and collapse `.`/`..`; neither resolves symlinks |
| `eina_file_path_join(buf, size, a, b)` | `g_build_filename(a, b, NULL)` | GLib returns a new string (free with `g_free`) |
| `eina_file_copy(src, dst, flags, cb, data)` | `g_file_get_contents` + `g_file_set_contents`, or a read/write loop | no progress callback or xattr copy in glib-2.0 |
| `eina_file_close_on_exec(fd, on)` | `fcntl(fd, F_SETFD, FD_CLOEXEC)` | |
| `eina_environment_home_get()` | `g_get_home_dir()` | |
| `eina_environment_tmp_get()` | `g_get_tmp_dir()` | |
| `eina_vpath_resolve("(:usr.run:)/...")` and other `(:...:)` tokens | `g_get_user_runtime_dir()`, `g_get_user_data_dir()`, `g_get_user_config_dir()`, `g_get_user_cache_dir()` + `g_build_filename` | no token expander in GLib; resolve each token explicitly |
| `eina_xattr_*` | `<sys/xattr.h>` (`getxattr`, `setxattr`, `listxattr`) | not in glib-2.0 |

`eina_mmap_safety_enabled_set(EINA_TRUE)` installs a `SIGBUS` handler that turns
I/O faults on mapped files into zero pages. `GMappedFile` has no such safety net —
a truncated or failing file under a mapping raises `SIGBUS`. If the code relied on
it, read the file with `g_file_get_contents` instead of mapping it.

## Modules (`Eina_Module`)

GLib's loader lives in a separate library (`gmodule-2.0`). For a Tizen-only build,
plain `dlopen` avoids the extra dependency.

| Eina | `gmodule-2.0` | POSIX |
|---|---|---|
| `eina_module_new(path)` + `eina_module_load(m)` | `g_module_open(path, G_MODULE_BIND_LAZY)` | `dlopen(path, RTLD_LAZY)` |
| `eina_module_symbol_get(m, "name")` | `g_module_symbol(m, "name", &sym)` | `dlsym(handle, "name")` |
| `eina_module_unload(m)` + `eina_module_free(m)` | `g_module_close(m)` | `dlclose(handle)` |
| `eina_module_list_get(arr, dir, recursive, cb, data)` | `GDir` loop + `g_module_open` | `opendir` loop + `dlopen` |
| `EINA_MODULE_INIT(fn)` / `EINA_MODULE_SHUTDOWN(fn)` | call an agreed symbol after opening / before closing | same |

`eina_module_load` runs the module's `EINA_MODULE_INIT` function and
`eina_module_unload` runs its `EINA_MODULE_SHUTDOWN` function. Neither `GModule`
nor `dlopen` looks for those symbols — the loader must call the entry points
explicitly, or the modules must switch to constructor/destructor attributes.

## Install-prefix lookup (`Eina_Prefix`)

`eina_prefix_new(...)` discovers the install prefix at run time (via `dladdr`,
environment variables and directory probing) and `eina_prefix_bin_get` /
`_lib_get` / `_data_get` / `_locale_get` return the derived directories. GLib has
nothing comparable. On Tizen the install paths are fixed at build time: pass them
as compile definitions from the build system (`-DPKG_DATA_DIR=\"...\"`) and delete
the prefix object.

## Memory pools and allocation

| Eina | Replacement | Notes |
|---|---|---|
| `eina_mempool_add("chained_mempool", ...)` / `eina_mempool_del(mp)` | delete | |
| `eina_mempool_malloc(mp, size)` | `g_malloc(size)` or `g_new(Type, 1)` | |
| `eina_mempool_calloc(mp, size)` | `g_malloc0(size)` or `g_new0(Type, 1)` | |
| `eina_mempool_free(mp, ptr)` | `g_free(ptr)` | |
| `Eina_Trash` / `eina_trash_push` / `eina_trash_pop` (free-object cache) | delete — allocate and free directly | |
| `eina_freeq_ptr_main_add(ptr, free_cb, size)` (deferred free) | call `free_cb(ptr)` directly | the object is now freed **immediately** — see [pitfalls.md](pitfalls.md#5-stale-list-nodes-are-freed-immediately-now) |

Do not substitute `g_slice_*` for mempools: it is a thin wrapper over the system
allocator in current GLib and adds nothing.

## Timing

| Eina | GLib | Notes |
|---|---|---|
| `eina_counter_new(name)` / `eina_counter_start(c)` / `eina_counter_stop(c, n)` / `eina_counter_dump(c)` | `GTimer *t = g_timer_new();` / `g_timer_start(t)` / `g_timer_stop(t)` / `g_timer_elapsed(t, NULL)` | or two `g_get_monotonic_time()` readings (microseconds) |
| `eina_counter_free(c)` | `g_timer_destroy(t)` | |
| `Eina_Benchmark` | none | move to the project's test/benchmark harness |
