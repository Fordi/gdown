# 2. `-g/--glob` matches path segments; `*` never crosses `/`

Date: 2026-08-06

## Status

Accepted

## Context

`-g/--glob PATTERN` filters which files a `--folder` download actually
fetches, matching against each entry's path (the same relative path a
Listing entry reports, e.g. `sub/dir/file.txt`). It only applies to the
plain downloader — not `--json`, which already has an established
`jq`-based filtering idiom documented in the README.

The obvious implementation is `fnmatch.fnmatch(path, pattern)` directly, but
stdlib `fnmatch` treats `*` as matching absolutely anything, including `/`.
That makes a pattern like `*.txt` match both `notes.txt` at the folder root
and `album/readme.txt` three levels down — surprising for anyone used to
shell globbing, where a bare `*` stays within one path segment and reaching
into subdirectories needs an explicit `*/` per level (or `**` in shells that
support globstar, which "simple globbing" doesn't need to support here).

`pathlib.PurePath.match()` doesn't fix this either: by default it
right-anchors the pattern against trailing path components, so `*.txt` still
matches `album/readme.txt` (matching from the right, not matching the full
path). Python's `full_match()` (segment-bounded, whole-path) exists only from
3.13; this project supports 3.10+.

## Decision

Implement matching by hand: split both `path` and `pattern` on `/`, require
equal segment counts, and `fnmatch.fnmatch()` each segment pairwise
(`_path_matches_glob` in `download_folder.py`). This gives shell-familiar
semantics — `*` stays within a segment, `sub/*.txt` restricts to one
directory, `*.txt` matches only root-level files — without depending on
3.13's `full_match()`.

## Consequences

- No `**`/globstar support: matching a `.txt` file at any depth requires the
  caller to know how deep it is, or the CLI would need multiple `-g`
  invocations (not supported). Acceptable for "simple globbing"; not a
  general recursive-glob feature.
- Pattern segment count must equal path segment count exactly, so
  `-g '*.txt'` matches nothing inside subfolders, and `-g 'sub/*.txt'`
  matches nothing at the root or two levels deep. This is stricter than
  users may expect from `find -name`-style flat matching, but matches
  typical non-globstar shell glob behavior.
- Filtering happens after the full remote directory structure is already
  resolved (`_get_directory_structure`), so `-g` saves download bandwidth
  but not the initial folder-listing request.
