# 3. `-v`/`--verbose` uses stdlib `logging`, not the existing `print`/`quiet` pattern

Date: 2026-08-06

## Status

Accepted

## Context

Users occasionally get an empty `--folder` download named "Redirecting...".
The mechanism: `_parse_embedded_folder_view` fetches Drive's
`embeddedfolderview` endpoint and only checks `res.status_code != 200` before
trusting the response as real folder-view HTML. Drive sometimes returns an
interstitial page — HTTP 200, `<title>Redirecting...</title>`, no matching
`<a>` tags — typically from rate limiting or a permissions/stale-link issue.
Because it's a 200, nothing catches it as an error; the parser accepts the
title as the folder name and finds zero children, producing an empty folder
literally named "Redirecting...". There was no way to see what Drive
actually sent back to confirm this diagnosis or distinguish it from other
causes of an empty folder.

The codebase's existing verbosity control is `quiet: bool`, gating plain
`print(..., file=sys.stderr)` calls throughout `download.py` and
`download_folder.py`. Extending that pattern for debug-level output would
mean either threading a second `verbose: bool` parameter through every
function alongside `quiet` (doubling the parameter surface on every public
function down the call stack), or overloading `quiet` itself with more
states.

stdlib `logging` avoids both: modules get a logger via
`logging.getLogger(__name__)` with no parameter threading, and the CLI
configures verbosity once, globally, by setting the `gdown` logger's level
(child loggers `gdown.download` and `gdown.download_folder` propagate to it
by the standard logging hierarchy). This is a new pattern for the codebase —
everything else uses `print`+`quiet` — but debug instrumentation is a
different concern from the existing user-facing progress messages, and
`logging`'s level-gating is exactly suited to "off unless asked."

## Decision

- Each module gets `logger = logging.getLogger(__name__)`.
- The CLI's `-v`/`--verbose` flag sets the `gdown` logger to `DEBUG` via a
  `StreamHandler(sys.stderr)` attached in `main()`; without `-v` it's
  `WARNING`, or `ERROR` under `-q`/`--quiet`. `-v` always wins over `-q` for
  this logger specifically — asking for verbose debugging should show it
  even if `-q` is also set for the legacy progress prints.
- Debug log calls are instrumented at the points that matter for diagnosing
  a bad folder-view response: request URL, response status/final
  URL/redirect history/content-type, the parsed `<title>`, and — only when
  zero children were parsed — the first 2000 characters of the raw response
  body.
- A dedicated `logger.warning` fires whenever the parsed folder title is
  "Redirecting..." (or "Redirecting", case-insensitive), independent of
  `-v`, so the failure is visible even without turning on verbose mode —
  users hit this today without knowing `-v` exists.
- Any debug call whose arguments are non-trivial to construct (list
  comprehension over `res.history`, slicing `res.text`) is guarded with
  `if logger.isEnabledFor(logging.DEBUG):`. `%`-style lazy formatting in
  `logger.debug(fmt, *args)` only defers the string interpolation, not
  construction of `*args` themselves — unguarded, those expressions run on
  every call regardless of level. This also matters for tests: several
  existing tests mock `requests.Response` with a bare `unittest.mock.Mock()`
  that has no realistic `.history`/`.headers`, and unguarded eager evaluation
  broke them even though logging was never actually emitted.

## Consequences

- Two verbosity mechanisms now coexist: `quiet`/`print` for user-facing
  progress ("Retrieving folder contents", "Download completed") and
  `logging` for diagnostic detail. They are deliberately not unified in this
  change — migrating the existing `print` calls to `logging` is a larger,
  separate refactor with its own tradeoffs (e.g. library callers currently
  can't configure `print` output at all, whereas migrating would let them).
- `main()` mutates global logging state (adds a handler to the `gdown`
  logger, sets its level) as a side effect with no cleanup — acceptable for
  a CLI entry point that runs once per process, but Python callers of the
  library or tests calling `main()` directly must reset
  `logging.getLogger("gdown")` themselves if they call it more than once in
  one process (tests here do this in a `try`/`finally`).
- The "Redirecting..." warning is a heuristic on the page `<title>` text,
  not a structural signal from Drive. If Drive changes that title's wording,
  the warning silently stops firing; `-v`'s raw-body dump is the fallback
  that still works regardless of title wording.
