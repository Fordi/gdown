# gdown

Command-line tool and Python library for downloading files and folders from Google Drive, where direct URL downloads are blocked by interstitial pages (virus-scan confirmation, quota limits).

## Language

**Drive filename**:
The true name Google Drive holds for a file, carrying its real extension. For a single file it is read from the `Content-Disposition` response header; for a folder it is read from the embedded folder-view HTML. Distinct from the URL basename, which for a Drive download URL is meaningless (e.g. `uc`, `open`).
_Avoid_: output name, basename

**Listing**:
The `--json` output: a JSON array of `{url, path}` entries describing what would be downloaded, emitted instead of downloading. A dry run that resolves names without fetching file bodies. Works for both a single file and a folder; takes no output destination (combining with `-O`/`--output`, including `-O -`, is a hard error).
_Avoid_: manifest, index, dump

**path** (in a Listing entry):
The location a file would be written to, relative to the download root. For a folder, includes the directory structure. For a single file, it is the bare Drive filename. Always a real Drive filename; never a URL-basename fallback.

**GoogleDriveFileToDownload**:
The probe result returned by both downloaders under `skip_download=True`: `(id, path, local_path)`. Reused for single files so the probe mode is type-distinct from the normal `str | BinaryIO` download return, making the mode self-announcing to Python callers and type-checkers.

**GoogleDriveFolderListing**:
The probe result returned by `download_folder(skip_download=True)`: `(name, files)`, where `name` is the folder's Drive filename and `files` is the list of `GoogleDriveFileToDownload` entries. `--json --parent` serializes it as `{"name", "files"}` instead of the bare `files` array. See [ADR 0002](docs/adr/0002-json-parent-wraps-folder-listing-with-name.md).

**`-g`/`--glob`**:
Filters which folder entries `--folder` actually downloads, matched against `path`. Segment-wise: `*` matches within one path segment and never crosses `/`, so a plain pattern needs the same number of segments as `path` (`*.txt` matches root-level files only; `sub/*.txt` matches one level down). A `**` segment matches zero or more whole path segments (`**/*.txt` matches at any depth). Folder-only; not available with `--json`, which has its own `jq`-based filtering idiom. See [ADR 0002](docs/adr/0002-glob-matches-path-segments-not-across-slash.md).

**`-v`/`--verbose`**:
Enables `DEBUG`-level logging on the `gdown` logger, emitted to stderr with a `LEVEL logger.name: message` prefix. Independent of `-q`/`--quiet` (which only gates the legacy `print`-based progress/status lines): `-v` always shows debug+ output regardless of `-q`; without `-v`, the `gdown` logger defaults to `WARNING` (or `ERROR` under `-q`). Debug log calls that construct expensive or fragile arguments (response bodies, redirect-history lists) are guarded with `logger.isEnabledFor(logging.DEBUG)` so they never evaluate — and never risk breaking on a loosely-mocked `requests.Response` in tests — unless verbose logging is actually on. See [ADR 0003](docs/adr/0003-verbose-uses-stdlib-logging-not-print.md).

## Example dialogue

> **Dev:** For a single-file `--json`, what's `path`?
> **Maintainer:** The Drive filename. Same guarantee as a folder entry: a real name with its real extension, never `uc`.
> **Dev:** And if there's no `Content-Disposition`, like a non-Drive URL?
> **Maintainer:** Then there's no Drive filename to report. We error out rather than emit a bad name. The Listing only ever contains real names.
