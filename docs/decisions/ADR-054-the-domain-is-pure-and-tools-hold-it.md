# ADR-054 — The domain is pure, and tools hold it

**Date**: 2026-11-30
**Status**: accepted, amended by [ADR-056](ADR-056-hold-music-from-a-live-stream-or-a-subsonic-server-falls-silent-when-they-fail.md) for a hold music that cannot be read at start

## Context

[ADR-005](ADR-005-features-and-abilities-on-a-hexagonal-core.md) puts business decisions in domains, as pure functions on immutable values, and its allow lists check what a domain imports. Nothing checked what a domain's code does. Issue #128 found on `main` four exception classes declared in domains (`AudioRefusedError` and `UnreadableAudioError` in `speaking/domain/audio.py`, `SynthesisError` in the speak ability's ports, `MalformedSignatureError` in `describe_tools/domain/dbus_signature.py`), three `raise`, 122 default values of dataclass fields and 6 of parameters. Several defaults repeated the settings, such as `barge_in` in `UtteranceRules`, a second source that could drift from the first. The clock already entered the domains as data: `board.py` takes `at: datetime`, `utterance.py` takes `now: float`.

The principle is Gary Bernhardt's [functional core, imperative shell](https://www.destroyallsoftware.com/screencasts/catalog/functional-core-imperative-shell). [Architecture Patterns with Python](https://www.cosmicpython.com/book/chapter_01_domain_model.html) lets its domain raise business exceptions, such as `OutOfStock`; Scott Wlaschin draws the line elsewhere in [Against Railway-Oriented Programming](https://fsharpforfunandprofit.com/posts/against-railway-oriented-programming/): an outcome the domain expects is a value, and only what should never happen stays an exception.

## Decision

- **Outcomes are values.** A domain function that can refuse returns `T | Refusal`, the refusal a frozen dataclass naming the reason with the offending data, and its caller `match`es it; basedpyright in `all` mode reports a case left unhandled. A port does the same: `AudioSource.find` returns `Audio | AudioRefused`, `Synthesis.whole` returns `bytes | SynthesisFailed`, and the decoder ends its frames with `AudioUnreadable`. A shell or adapter turns a refusal into a log line, a message or an exception at the edge. Only a bug stays an exception, and in Python any computation can still raise one, an index or `json.loads`, which property tests and review catch.
- **No defaults in a domain.** The settings, read with pydantic-settings at the edge, are the single source of default values. An initial state is a named value or a function of the domain: `NOTHING_HEARD`, `EMPTY_BOARD`, `NOTHING_TRACED`, `NO_SOUND`, `NO_HINTS`, `empty_mix`, `unducked`, `new_conversation`. Every caller passes every argument.
- **The rules, scoped to `src/voice_bridge/features/**/domain/**`**, each checked by a tool:

  | Rule | Tool |
  |---|---|
  | No clock nor randomness (`time`, `datetime.now`, `today`, `utcnow`, `date.today`, `random`, `secrets`, `uuid1`, `uuid4`), nor `pathlib.Path` | Ruff [`banned-api`](https://docs.astral.sh/ruff/rules/banned-api/) (TID251), turned off outside domains |
  | Only reviewed modules of the standard library, `datetime` and `pathlib` kept for their types | `DOMAIN_STANDARD_LIBRARY` in `tests/architecture`, on grimp's graph; a listed module no domain imports fails |
  | No `raise`, no `try`, no exception class | ast-grep |
  | No default value, in parameters nor in dataclass fields, Enum members aside | ast-grep |
  | No `open`, `input` nor `print` | ast-grep |
  | Only frozen dataclasses, `Protocol` and `Enum` classes | ast-grep |
  | Refusals handled exhaustively | basedpyright, already on |

- **Domain tests** (`tests/**/domain/**`): no `for`, `while`, `if` nor `try` in a test function, and no mock (`unittest.mock`, `pytest_mock`, a `mocker` fixture), checked by ast-grep. Helpers may hold logic.
- **ast-grep** comes from PyPI as `ast-grep-cli` (MIT), a dev dependency as [ADR-008](ADR-008-dev-tools-from-uv-and-official-hooks-pinned-with-their-version.md) wants, run through `uv run` by a local prek hook and in the CI's `architecture` job. `sgconfig.yml` points to `.ast-grep/rules`, one file per rule, and `.ast-grep/tests` holds the valid and invalid cases of each, which `ast-grep test --skip-snapshot-tests` checks in its own hook and in CI.

## Consequences

- A domain that raises, catches, gives a default, reads the clock or the disk, or declares a mutable class fails the commit, with the reason in the rule's message.
- Values are longer to build: a test passes every field, or a helper of the test does. The tests use helpers such as `plain_words` and constants with the settings' values rather than repeat the same flags.
- Spelling out an initial value creates mutants a default hid, such as `False` turned into `None`; tests now pin each initial state, such as `new_conversation` and `unducked`. A property that found the conversation's flags by their `False` default now finds them by their `bool` type.
- Behaviour does not change: the refusals carry the messages the exceptions did, the shells log the same lines, and a hold music that cannot be read still stops the bridge at start, now through the entry point's `HoldMusicError`. The log of a failed synthesis now carries the error's class and message instead of its traceback.
- `dbus_commands` leaves out a command with a malformed signature, as it does one JSON cannot carry; dbus-fast refuses such signatures before the domain sees them, so no adapter reaches the case.

## Alternatives considered

- **[dry-python/returns](https://github.com/dry-python/returns)**, a `Result` library: its types rely on mypy plugins, and its maintainer [does not see pyright support as possible](https://github.com/dry-python/returns/issues/1513), while the project checks with basedpyright.
- **[rustedpy/result](https://github.com/rustedpy/result)**: archived, and its README says it is no longer maintained.
- **Semgrep**, which also matches rules on the syntax tree: another engine for what ast-grep's rules already express, and its rule tests need a layout of annotated source files where ast-grep keeps the cases next to each rule.
- **flake8 plugins**, such as a plugin banning `raise` or default arguments: Ruff replaced flake8 here and runs no plugins, so they would bring flake8 back for a few checks.
- **Ruff alone**: `banned-api` bans imports and names, but not a `raise`, a `try`, a default value or a class shape.
- **Exceptions declared in the domain but raised only by shells**: the ports would still document their outcomes by raising, which the type checker cannot follow.
