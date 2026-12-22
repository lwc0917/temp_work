# Eina strings -> GLib strings

> Verified against efl 1.25.1 (`src/lib/eina`, Tizen fork) and GLib 2.80.5 (Tizen build sysroot) — provenance, not a version you must match. GLib symbols newer than 2.58 carry a "since" note.

## Eina_Stringshare: choose a strategy first

A stringshare is a **deduplicated, reference-counted, immutable** string. Code
relies on three properties: `add`/`del` pairing, cheap `ref`, and — easy to miss —
**pointer equality** (`if (a == b)` instead of `strcmp`). GLib has three possible
targets; pick one per field or per module and apply it consistently.

| Strategy | Use when | Pointer equality kept? | Freed? |
|---|---|---|---|
| **A. Owned copy** — `g_strdup` / `g_free` | default; the string is just "a name this object owns" | **no** — every `==` between two such strings must become `g_strcmp0(a, b) == 0` | yes |
| **B. Interned `GRefString`** — `g_ref_string_new_intern` / `g_ref_string_acquire` / `g_ref_string_release` (since 2.58) | the code compares pointers, uses them as hash keys, or shares one string among many owners | yes | yes, at refcount 0 |
| **C. `g_intern_string`** | a small fixed vocabulary (signal names, part names, keys) | yes | **never** — unbounded input leaks |

| Eina | A. owned copy | B. interned GRefString | C. g_intern_string |
|---|---|---|---|
| `Eina_Stringshare *s` (field type) | `char *s` | `GRefString *s` (a `char` typedef, so `GRefString *` is usable as `const char *`) | `const char *s` |
| `eina_stringshare_add(str)` | `g_strdup(str)` | `str ? g_ref_string_new_intern(str) : NULL` | `g_intern_string(str)` |
| `eina_stringshare_add_length(str, n)` | `g_strndup(str, n)` | `if (str) { char *t = g_strndup(str, n); s = g_ref_string_new_intern(t); g_free(t); } else s = NULL;` | — |
| `eina_stringshare_printf(fmt, ...)` | `g_strdup_printf(fmt, ...)` | `char *t = g_strdup_printf(fmt, ...); s = g_ref_string_new_intern(t); g_free(t);` | — |
| `eina_stringshare_ref(s)` | `g_strdup(s)` (each owner gets its own copy) | `s ? g_ref_string_acquire(s) : NULL` | `s` |
| `eina_stringshare_del(s)` | `g_free(s)` | `if (s) g_ref_string_release(s)` | nothing |
| `eina_stringshare_replace(&p, str)` | `g_set_str(&p, str)` (since 2.76) | helper below | `p = g_intern_string(str)` |
| `eina_stringshare_strlen(s)` | `strlen(s)` | `g_ref_string_length(s)` | `strlen(s)` |
| `a == b` on two stringshares | `g_strcmp0(a, b) == 0` | `a == b` | `a == b` |

Facts that the table depends on:

- Only `g_ref_string_new_intern` interns: equal contents give the same pointer
  (a new reference to the existing string). `g_ref_string_new` and
  `g_ref_string_new_len` always allocate a **new, non-interned** string, so a
  strategy-B field must never be filled from them — its `==` comparisons would
  silently stop matching. For a length-limited or formatted source, make a
  NUL-terminated temporary, intern it, free the temporary (rows above).
  `g_ref_string_acquire` returns the same pointer, so it keeps identity.
- `eina_stringshare_add(NULL)` returns `NULL` and `eina_stringshare_del(NULL)` is a
  no-op. `g_strdup` / `g_free` / `g_intern_string` are NULL-safe too. The
  `g_ref_string_*` functions are **not** — keep the guards shown above.
- `eina_stringshare_replace` and `g_set_str` both return true only when the
  stored value actually changed, and both are safe when the new string is the
  current one.
- A `GRefString` must only ever be released with `g_ref_string_release`, and a
  `g_strdup` result only with `g_free`. Never mix strategies on one field.
- Before GLib 2.76, write strategy A's replace by hand:
  `if (g_strcmp0(p, str) != 0) { g_free(p); p = g_strdup(str); }`.

```c
// strategy B replacement for eina_stringshare_replace(&p, str)
static inline bool ref_string_replace(GRefString **p, const char *str)
{
    if (g_strcmp0(*p, str) == 0) return false;
    GRefString *next = str ? g_ref_string_new_intern(str) : NULL;
    if (*p) g_ref_string_release(*p);
    *p = next;
    return true;
}
```

`eina_ustringshare_*` (shared `Eina_Unicode` strings) and `eina_binshare_*` (shared
binary blobs) have no deduplicating GLib counterpart: use an owned UCS-4 buffer and
a `GBytes` (reference-counted, not deduplicated) respectively.

## Eina_Strbuf -> GString

`GString` exposes `str` and `len` as public fields. Its functions return the
`GString *` (never fail), so the `Eina_Bool` result checks disappear.

| Eina | GString | Notes |
|---|---|---|
| `eina_strbuf_new()` | `g_string_new(NULL)` | |
| `eina_strbuf_manage_new(str)` | `g_string_new_take(str)` (since 2.78) | takes ownership of a malloc'ed string; before 2.78: `g_string_new(str)` + `free(str)` |
| `eina_strbuf_free(buf)` | `g_string_free(buf, TRUE)` | Eina ignores `NULL`; GLib logs a critical — guard with `if (buf)` |
| `eina_strbuf_reset(buf)` / `eina_strbuf_string_free(buf)` | `g_string_truncate(buf, 0)` | |
| `eina_strbuf_append(buf, str)` | `g_string_append(buf, str)` | |
| `eina_strbuf_append_length(buf, str, len)` | `g_string_append_len(buf, str, len)` | |
| `eina_strbuf_append_n(buf, str, maxlen)` | `g_string_append_len(buf, str, strnlen(str, maxlen))` | `g_string_append_len` copies exactly `len` bytes |
| `eina_strbuf_append_char(buf, c)` | `g_string_append_c(buf, c)` | |
| `eina_strbuf_append_printf(buf, fmt, ...)` | `g_string_append_printf(buf, fmt, ...)` | |
| `eina_strbuf_append_vprintf(buf, fmt, args)` | `g_string_append_vprintf(buf, fmt, args)` | |
| `eina_strbuf_append_buffer(buf, other)` | `g_string_append_len(buf, other->str, other->len)` | |
| `eina_strbuf_prepend(buf, str)` / `eina_strbuf_prepend_char(buf, c)` / `eina_strbuf_prepend_length(buf, str, len)` | `g_string_prepend(buf, str)` / `g_string_prepend_c(buf, c)` / `g_string_prepend_len(buf, str, len)` | |
| `eina_strbuf_insert(buf, str, pos)` | `g_string_insert(buf, pos, str)` | **position moves to the 2nd argument** |
| `eina_strbuf_insert_length(buf, str, len, pos)` | `g_string_insert_len(buf, pos, str, len)` | |
| `eina_strbuf_insert_char(buf, c, pos)` | `g_string_insert_c(buf, pos, c)` | |
| `eina_strbuf_remove(buf, start, end)` | `g_string_erase(buf, start, end - start)` | Eina takes an **end offset** and clamps it; GLib takes a **length** and rejects out-of-range values — clamp `end` to `buf->len` first |
| `eina_strbuf_string_get(buf)` | `buf->str` | |
| `eina_strbuf_length_get(buf)` | `buf->len` | |
| `eina_strbuf_string_steal(buf)` | `g_string_free_and_steal(buf)` (since 2.76) or `g_string_free(buf, FALSE)` | Eina leaves an empty, reusable buffer; GLib **consumes the GString**. To keep reusing it: `char *s = g_strdup(buf->str); g_string_truncate(buf, 0);` |
| `eina_strbuf_release(buf)` | `g_string_free_and_steal(buf)` (since 2.76) or `g_string_free(buf, FALSE)` | same semantics: returns the string, frees the buffer |
| `eina_strbuf_replace_all(buf, str, with)` | `g_string_replace(buf, str, with, 0)` (since 2.68) | both return the number of replacements |
| `eina_strbuf_replace_first(buf, str, with)` | `g_string_replace(buf, str, with, 1)` (since 2.68) | |
| `eina_strbuf_replace(buf, str, with, n)` | hand-written: locate the n-th `strstr` hit, then `g_string_erase` + `g_string_insert` | Eina's `n` selects **which** occurrence; GLib's last argument is a **limit** |
| `eina_strbuf_tolower(buf)` | `g_string_ascii_down(buf)` | ASCII only; Eina used the C locale's `tolower` |
| `eina_strbuf_trim(buf)` / `eina_strbuf_ltrim(buf)` / `eina_strbuf_rtrim(buf)` | `g_strstrip(buf->str)` / `g_strchug(buf->str)` / `g_strchomp(buf->str)`, then `g_string_set_size(buf, strlen(buf->str))` | the GLib helpers edit the bytes in place; `set_size` re-syncs `len` |
| `eina_strbuf_substr_get(buf, pos, len)` | `pos + len <= buf->len ? g_string_new_len(buf->str + pos, len) : NULL` | Eina returns `NULL` when the range is outside the buffer; `g_string_new_len` does not check — keep the range test |
| `eina_strbuf_append_strftime(buf, fmt, tm)` | `strftime` into a local buffer, then `g_string_append` | |
| `eina_strbuf_append_escaped(buf, str)` | hand-written, or `g_strescape` + append | the escaped character sets differ; do not swap blindly if the output is parsed |

Memory returned by `g_string_free(buf, FALSE)` / `g_string_free_and_steal` comes
from `g_malloc`. Release it with `g_free` (see
[pitfalls.md](pitfalls.md#8-allocator-pairing-and-out-of-memory-behavior)).

## Eina_Binbuf -> GByteArray, Eina_UStrbuf

| Eina | GLib | Notes |
|---|---|---|
| `eina_binbuf_new()` | `g_byte_array_new()` | |
| `eina_binbuf_append_length(buf, data, len)` | `g_byte_array_append(buf, data, len)` | |
| `eina_binbuf_append_char(buf, c)` | `guint8 b = c; g_byte_array_append(buf, &b, 1);` | |
| `eina_binbuf_string_get(buf)` | `buf->data` | |
| `eina_binbuf_length_get(buf)` | `buf->len` | |
| `eina_binbuf_remove(buf, start, end)` | `g_byte_array_remove_range(buf, start, end - start)` | end offset vs length, as with strbuf |
| `eina_binbuf_reset(buf)` | `g_byte_array_set_size(buf, 0)` | |
| `eina_binbuf_string_steal(buf)` | `g_byte_array_steal(buf, &len)` (since 2.64) | the array stays usable and empty |
| `eina_binbuf_free(buf)` | `g_byte_array_free(buf, TRUE)` | |

`Eina_UStrbuf` (buffer of `Eina_Unicode`, `eina_ustrbuf_*`) has no direct type. Keep the text as
UTF-8 in a `GString` and append code points with `g_string_append_unichar`, or use
a `GArray` of `gunichar` if code-point indexing is required.

## eina_str_* and friends

| Eina | GLib / libc | Notes |
|---|---|---|
| `eina_str_has_prefix(s, prefix)` | `g_str_has_prefix(s, prefix)` | `NULL` `s`: Eina crashes (no check), GLib logs a critical and returns `FALSE` — a `NULL` here is a pre-existing bug |
| `eina_str_has_suffix(s, suffix)` | `s && suffix && g_str_has_suffix(s, suffix)` | Eina returns false for `NULL`; GLib logs a critical — keep the guard if `NULL` can occur |
| `eina_str_has_extension(s, ext)` | hand-written: compare the tail with `g_ascii_strcasecmp` | Eina's check is **case-insensitive**; `g_str_has_suffix` is not. Eina returns false for `NULL`. |
| `eina_str_split(s, delim, max)` | `g_strsplit(s, delim, max)` | free with `g_strfreev(arr)`; the Eina idiom `free(arr[0]); free(arr);` must be replaced. Empty `s`: Eina gives one empty token, GLib an empty vector (`arr[0] == NULL`) |
| `eina_str_split_full(s, delim, max, &count)` | `g_strsplit(...)` + `g_strv_length(arr)` | |
| `eina_strlcpy(dst, src, size)` | `g_strlcpy(dst, src, size)` | |
| `eina_strlcat(dst, src, size)` | `g_strlcat(dst, src, size)` | |
| `eina_str_join(dst, size, sep, a, b)` | `g_snprintf(dst, size, "%s%c%s", a, sep, b)` | or `g_strjoin`/`g_build_filename` when a new string is fine |
| `eina_strdup(s)` | `g_strdup(s)` | both NULL-safe |
| `eina_strndup(s, n)` | `g_strndup(s, n)` | |
| `eina_streq(a, b)` | `g_strcmp0(a, b) == 0` | both NULL-safe. `g_str_equal` is **not** NULL-safe. |
| `eina_str_tolower(&s)` / `eina_str_toupper(&s)` | `char *t = g_ascii_strdown(s, -1); g_free(s); s = t;` / `g_ascii_strup` | Eina edits in place; GLib returns a new string and is ASCII-only |
| `eina_str_escape(s)` | `g_strescape(s, NULL)` | escaped sets differ — check if the result is parsed elsewhere |
| `eina_str_convert(from, to, text)` | `g_convert(text, -1, to, from, NULL, NULL, NULL)` | **`to` comes before `from`** in GLib |
| `eina_strftime(fmt, tm)` | `strftime` into a buffer + `g_strdup` | |
| `eina_convert_itoa(n, buf)` / `eina_convert_xtoa(n, buf)` | `g_snprintf(buf, size, "%d", n)` / `"%x"` | |
| `eina_convert_strtod_c(s, &end)` | `g_ascii_strtod(s, &end)` | locale-independent in both |
| `eina_convert_dtoa(d, buf)` | `snprintf(buf, size, "%a", d)` | Eina writes a hexadecimal mantissa/exponent form; if the text is persisted or exchanged, verify the round trip before switching |
| `eina_convert_atod(src, len, &m, &e)` + the caller's `ldexp((double)m, e)` | `char *end; double d = strtod(src, &end);` (accepts the `%a` text; check `end` for failure) | Eina does **not** return a double: it returns `Eina_Bool` and writes a `long long` mantissa and a `long` exponent (`"0x1.8p+0"` -> `m = 24`, `e = -4`). `strtod` reads up to the NUL, not `len` bytes — `g_strndup(src, len)` first if `src` is not terminated there. |
| `eina_memdup(mem, size, terminate)` | `g_memdup2(mem, size)` (since 2.68) | add the terminator yourself if `terminate` was true |

## Unicode (`Eina_Unicode`)

`Eina_Unicode` is a 32-bit code point; the GLib type is `gunichar` (`guint32`).

| Eina | GLib | Notes |
|---|---|---|
| `Eina_Unicode` | `gunichar` | |
| `eina_unicode_utf8_next_get(buf, &index)` | `gunichar c = g_utf8_get_char(p); p = g_utf8_next_char(p);` | Eina walks by **byte index**, GLib by **pointer** |
| `eina_unicode_utf8_get_prev(buf, &index)` | `p = g_utf8_prev_char(p); c = g_utf8_get_char(p);` | |
| `eina_unicode_utf8_get_len(buf)` | `g_utf8_strlen(buf, -1)` | number of code points |
| `eina_unicode_utf8_to_unicode(utf8, &len)` | `g_utf8_to_ucs4_fast(utf8, -1, &len)` | `len` becomes `glong *`; result freed with `g_free` |
| `eina_unicode_unicode_to_utf8(ucs, &len)` | `g_ucs4_to_utf8(ucs, -1, NULL, &len, NULL)` | |
| `eina_unicode_strlen(ustr)` | loop to the 0 terminator | no UCS-4 `strlen` in GLib |

Invalid UTF-8 is the trap: Eina maps each bad byte to a private code point and
keeps going, so it never reads out of bounds. `g_utf8_get_char` and
`g_utf8_to_ucs4_fast` **assume valid input**. For text from outside the process
(IME, files, IPC) validate first with `g_utf8_validate`, or sanitize with
`g_utf8_make_valid`, or decode with `g_utf8_get_char_validated`.

## Eina_Tmpstr / Eina_Slstr

| Eina | GLib | Notes |
|---|---|---|
| `Eina_Tmpstr *` | `char *` | |
| `eina_tmpstr_add(str)` / `eina_tmpstr_add_length(str, n)` | `g_strdup(str)` / `g_strndup(str, n)` | |
| `eina_tmpstr_del(s)` | `g_free(s)` | |
| `eina_tmpstr_len(s)` | `strlen(s)` | |
| `Eina_Slstr *` from `eina_slstr_copy_new(str)` / `eina_slstr_printf(fmt, ...)` | `g_autofree char *s = g_strdup(str);` / `g_strdup_printf(fmt, ...)` | An slstr is freed automatically later by the EFL main loop. There is no such collector in GLib: the string now needs an explicit owner and an explicit free (or `g_autofree` scope). |
