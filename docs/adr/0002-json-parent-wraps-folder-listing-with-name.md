# 2. `--json --parent` wraps the folder Listing with its name

Date: 2026-08-06

## Status

Accepted

## Context

`--json --folder` prints a bare JSON array of `{url, path}` entries. Some
callers want the folder's own Drive filename alongside the entries, e.g. to
name a local directory before writing the files into it, without a second
request.

`--parent` adds that: `{"name": <folder name>, "files": [{url, path}, ...]}`
instead of the bare array. It requires both `--json` and `--folder` — a single
file has no parent folder to name, so combining `--parent` with anything else
is a hard `argparse` error, matching the existing `--json`/`-O` conflict style.

Getting `name` to the CLI required a library-level decision.
`download_folder(skip_download=True)` returns `list[GoogleDriveFileToDownload]`;
the folder's resolved name is computed internally but was never returned.
Two options:

- Have the CLI re-derive the name itself via a second, separate call into
  folder-parsing internals.
- Widen the library return: a new `GoogleDriveFolderListing(name, files)`
  namedtuple, returned instead of a bare list when `skip_download=True`.

Re-deriving the name separately means resolving the folder twice (once for
the name, once for the listing) or reaching into private helpers from the
CLI, duplicating logic `download_folder` already has. Reusing the
`GoogleDriveFileToDownload`-as-probe-result precedent from
[ADR 0001](0001-single-file-json-returns-file-object.md), a dedicated
namedtuple keeps the folder-name resolution inside `download_folder` and
gives Python callers of `skip_download=True` the same name the CLI uses,
for free.

## Decision

`download_folder(skip_download=True)` now returns `GoogleDriveFolderListing`,
a `(name, files)` namedtuple, instead of a bare `list[GoogleDriveFileToDownload]`.
`skip_download=False` is unchanged (`list[str]`). The CLI builds `--parent`'s
`{"name", "files"}` object directly from this.

## Consequences

- Breaking change for any Python caller relying on
  `download_folder(skip_download=True)` returning a plain list — it must now
  access `.files`. `--json`/`skip_download` is documented beta, and
  `GoogleDriveFolderListing` is iterable-by-attribute the same shape as before
  (`.files` holds the old list), so the migration is a one-attribute lookup.
- `download_folder`'s return type is `list[str] | GoogleDriveFolderListing`,
  a flag-dependent union not expressed via `@overload`, consistent with
  `download()`'s existing `str | BinaryIO | GoogleDriveFileToDownload`.
- `--parent` without `--json --folder` is a hard error rather than silently
  ignored, so scripts get immediate feedback instead of a differently-shaped
  bare array they didn't ask for.
