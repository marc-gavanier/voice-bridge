# AGENTS.md

voice-bridge lets a person talk to a Claude Code session over Mumble. The [README](README.md) explains what it does, how to configure and run it, and how the code is laid out; the [ADRs](docs/decisions) explain why. This file only lists what you need to change the code without breaking its rules.

## Setup

- `uv sync`, then `uv run prek install` to install the hooks for commit, commit message and push.
- uv brings Python 3.14. The tests also need the system `libopus0` and `dbus-daemon`, and the commit hook calls a system `gitleaks`. A system `shellcheck` is recommended (`sudo apt install shellcheck` on Debian and Ubuntu): without it, only CI checks the workflows' `run:` blocks.
- Every tool comes from the dev dependencies and runs through `uv run`, except actionlint, whose author publishes no Python package: prek builds it from its official hook, with a Go toolchain it downloads on first use ([ADR-008](docs/decisions/ADR-008-dev-tools-from-uv-and-official-hooks-pinned-with-their-version.md)).
- uv refuses package versions younger than ten days (`exclude-newer` in `pyproject.toml`), and Renovate waits as long. Do not lift the delay without a reason given in the commit, as was done for pytest-bdd.
- `pymumble-rev` is pinned to an exact version on purpose ([ADR-001](docs/decisions/ADR-001-pymumble-rev-as-the-mumble-client.md)).
- The CUDA libraries are in the `cuda` extra, which `uv sync` leaves out. Anything that runs Whisper on the GPU goes through `scripts/with-cuda.sh`, which adds the extra ([ADR-004](docs/decisions/ADR-004-cuda-libraries-from-pip.md), [ADR-039](docs/decisions/ADR-039-published-on-pypi-by-trusted-publishing-with-cuda-as-an-extra.md)). The tests do not need it.

## Checks

Every commit runs the fast checks, everything below but pytest and uv audit, and its message is checked. Every push runs them again with the whole test suite and uv audit ([ADR-017](docs/decisions/ADR-017-the-test-suite-runs-on-push-not-on-commit.md)). The CI runs them all on every pull request and on `main`.

`uv run prek run --all-files` runs only the commit checks, without the tests. Run everything before proposing a change:

```bash
uv run prek run --all-files --hook-stage pre-push
```

The Ruff, final newline and trailing whitespace hooks fix what they can, so these commands may change files in the working tree: review the diff before committing.

What each gate holds:

- **Ruff** with every rule selected except docstrings, copyright and `COM812`; relative imports are banned. In a domain, its `banned-api` also refuses the clock (`time`, `datetime.now`, `today`, `utcnow`, `date.today`), randomness (`random`, `secrets`, `uuid1`, `uuid4`) and `pathlib.Path`, which reaches the disk where `PurePath` does not. Fix the code rather than adding `noqa`: the source has none.
- **basedpyright** in `all` mode over `src` and `tests`. Stubs for untyped packages live in `typings/`. The source has no `type: ignore`.
- **import-linter** and **tests/architecture** check the seven import rules of [ADR-005](docs/decisions/ADR-005-features-and-abilities-on-a-hexagonal-core.md). The contracts in `pyproject.toml`: features never import each other, abilities never import each other, a feature's `domain` and `implementation` never import an ability, only entry points import an ability's `implementation`, and a feature's `implementation` is imported only by entry points and its abilities' implementations; libraries stay below features and configuration. The pytest allow lists, on grimp's graph: a feature's `domain` imports only the reviewed modules of the standard library in `DOMAIN_STANDARD_LIBRARY`, each pure or kept for its types, and `LANGUAGE_EXTENSIONS`, empty, both extended only by a reviewed change, and a listed module no domain imports fails; an ability's `domain` adds its feature's `domain`; an ability's `implementation` adds its own ability, its feature, `voice_bridge.libraries` and outside packages. Two features cooperate only through the wiring in `entrypoints/`.
- **import-linter** and **tests/architecture** also check the rules of [ADR-052](docs/decisions/ADR-052-only-the-adapters-that-declare-a-tool-import-it.md), on direct imports only. The shell of an ability is the module of its `implementation` named after it, every other module an adapter. Each outside engine (pymumble-rev, faster-whisper, ONNX Runtime, the Hugging Face hub, transformers, tokenizers, pooch, PyAV, httpx, RapidFuzz) has a `protected` contract listing the adapters that import it: a new adapter of the same tool adds its line there. numpy and soxr are imported only by `libraries/audio` and adapters, the Claude Code library only by its adapter. A shell imports only its domains, `libraries/audio/pcm` and `wav`, anyio and the standard library. A model's identifiers come from the settings, never from a constant. Each test file `test_<name>.py`, with its `_properties` and `_scenarios` companions, matches a `<name>.py` in the mirrored source folder. An exception is one line next to its rule, an `ignore_imports` of its contract or a `GAPS` line of `tests/architecture/test_test_files.py`, and fails once no longer needed.
- **alint** allows only the folders of the architecture: `features/<feature>/{domain,implementation}`, `features/<feature>/abilities/<ability>/{domain,implementation}`, `libraries/<library>`, `configuration`, `entrypoints`. Tests mirror these folders, plus `tests/architecture` and `tests/fixtures`. A new folder elsewhere fails. A new file or folder at the root fails until `.github/repository-files.json` classifies it, under `rules` if it holds a rule, else under `others`. It also holds the rules transposed from La Coop's: snake_case names, folders that hold only folders and an empty `__init__.py`, Python only in the code, tests named `test_*.py` or `conftest.py`, scenarios beside a domain's tests with their `test_<name>_scenarios.py`, stubs in `typings`, a shell's ports in `domain/ports.py`, no empty or blank file but `__init__.py`, at most 32 files per folder.
- **ast-grep** keeps the domains pure with the rules of `.ast-grep/rules`, read through `sgconfig.yml`. In `src/voice_bridge/features/**/domain/**`: no `raise`, no `try`, no exception class, no default value in a parameter or a field (Enum members aside), no `open`, `input` or `print`, and only frozen dataclasses, `Protocol` and `Enum` classes. In `tests/**/domain/**`: no `for`, `while`, `if` or `try` in a test function, which helpers may hold, and no mock. Each rule has its valid and invalid cases in `.ast-grep/tests`, run by `ast-grep test`.
- **pytest** with warnings as errors and **100 % branch coverage**. Only the entry points and the Mumble adapter's `mumble_connection.py` are omitted, because they only wire tested parts; do not add to that list to make a change pass.
- **pytest-timeout** fails any test that runs longer than 60 seconds, so a deadlock fails instead of hanging; the slowest test takes about one second. Each CI job also has a `timeout-minutes`.
- **deptry** checks that declared and imported dependencies match.
- **pre-commit-hooks** check every text file: no merge conflict markers, no file over 500 KB, one final newline, no trailing whitespace, and TOML and YAML that parse. `.editorconfig` sets the same rules, and the indentation, for editors.
- **validate-pyproject** checks `pyproject.toml` against PEP 621 and the schemas of the tools it knows (Ruff, uv, among others); the sections of the other tools stay unchecked.
- **actionlint** checks the syntax and expressions of the workflows, and their `run:` blocks with ShellCheck; the commit hook finds it only on the `PATH`, so it skips that part silently without the recommended system `shellcheck`; **zizmor** checks their security (template injection, dangerous triggers, persisted credentials, unpinned actions), offline in the hook and online in CI, where the job's read-only token also lets it check for impostor commits and known vulnerable actions.
- **typos** checks the spelling of the code and the English text. The repository is written in English; a file wholly in another language carries the language code in its name (`fr.toml`, `de.md`, `*_es.py`…) and typos checks its name but not its content, through the `localized` file type in `[tool.typos.type.localized]` of `pyproject.toml`, which lists the globs of every language, as typos recommends for localized content. Tests of logic that does not depend on the language are written in English. Fix a flagged word rather than allowing it, unless it is a real word typos does not know.
- **commitizen** checks each commit message, and **uv audit** checks the dependencies before each push.

## Writing code

- Domains are pure functions on immutable values: a decision returns new state and commands, and the shell in the ability's `implementation` carries them out. Turn taking is `step(state, event) -> (state, commands)`.
- A domain raises nothing and gives no default ([ADR-054](docs/decisions/ADR-054-the-domain-is-pure-and-tools-hold-it.md)). A function that can refuse returns `T | Refusal`, the refusal a frozen dataclass naming the reason with the offending data, and its caller `match`es it; a shell turns it into a log line, a message or an exception at the edge. Default values live in the settings only; an initial state is a named value or a function of the domain, such as `NOTHING_HEARD` or `new_conversation`.
- An ability states what it needs as a `typing.Protocol` in its `domain`; entry points build the implementations and pass them in, with no container. Keep every `__init__.py` empty.
- Concurrency is anyio task groups and memory streams, never threads.
- No comments or docstrings in the code or the configuration. The reasoning goes in the commit message or an ADR. The one exception is a version annotation that a tool reads next to a pinned digest: `# frozen: vX.Y.Z` after a prek `rev`, and `# vX.Y.Z` after the SHA of a `uses:` in the workflows ([ADR-008](docs/decisions/ADR-008-dev-tools-from-uv-and-official-hooks-pinned-with-their-version.md)).

## Writing tests

- Work test first, running only the tests concerned between commits, such as `uv run pytest tests/features/conversation --no-cov`; the push runs the whole suite. Commit each behaviour on its own, test and code together, so that history reads well: it stays linear and commits are never squashed.
- Tests pass fakes written as small classes or functions, never mocks. `monkeypatch` is only used to set environment variables.
- Keep logic out of test bodies: no loop, branch or counting in a test. Build inputs in named helpers.
- Test names are sentences that state the behaviour, such as `test_an_asked_sentence_is_played`.
- The rules of turn taking are Gherkin scenarios in `tests/features/conversation/domain/turn_taking.feature`, run with pytest-bdd, one `Then` each. Change a rule there first.
- Domains also have Hypothesis property tests (`test_*_properties.py`) and are mutation-tested with `uv run mutmut run`, weekly in CI. No mutant survives: a survivor means a missing test, or code to simplify. Only a mutant that changes no behaviour and that no simpler code removes gets `# pragma: no mutate`, on a line of its own so that it hides nothing else.

## Trying a change for real

- `scripts/with-cuda.sh uv run voice-bridge-rehearsal` repeats everything said on the server, through hearing, transcription, synthesis and interruptions, without a Claude Code session.
- `[recording]` with `adapter = "files"` keeps what the bridge hears and what it sends as WAV takes on one clock, under `~/.local/state/voice-bridge/recordings/`, to hear a turn again or measure its echo ([ADR-053](docs/decisions/ADR-053-the-audio-heard-and-played-is-kept-by-a-sink-the-settings-plug-in.md)).
- The bridge logs to `~/.local/state/voice-bridge/log/voice-bridge.log`: what was heard, forwarded and spoken. The README's [Diagnose](README.md#diagnose) section maps symptoms to log lines.
- Without an OTLP endpoint, the traces and metrics of each turn, and an event for each utterance forwarded and each acknowledgement played, are written as OTLP JSON Lines to `~/.local/state/voice-bridge/telemetry/`, rotated daily ([ADR-020](docs/decisions/ADR-020-traces-and-metrics-kept-in-local-files-by-default.md), [ADR-024](docs/decisions/ADR-024-files-rotated-daily-and-kept-for-a-bounded-number-of-days.md)); the README's [Read the traces and metrics](README.md#read-the-traces-and-metrics) section gives the median of each step. The bridge only emits events: anything built from them, such as a corpus of what was said, belongs to a tool outside it.

## Commits and pull requests

- [Conventional Commits](https://www.conventionalcommits.org): `feat`, `fix`, `refactor`, `test`, `docs`, `build`. The subject is a lower-case sentence saying what the change does, without a final period; the body says why.
- A change to a rule or a setting of the repository is justified in its commit message: once it reaches `main`, CI opens a `rule change` issue for the push that brings it, one per pull request, as the [contributing guide](CONTRIBUTING.md#rule-changes) says.
- One change per pull request, on a branch named after its type, such as `fix/log-dismissed-sounds`.
- `main` requires signed commits, a linear history and both CI jobs, `checks` and `secrets`, green. Pull requests are merged by fast-forward from a local clone, not with GitHub's button; the README's [Merging](README.md#merging) section gives the commands. Never push to `main` or force-push without being asked.
- Asking to merge a green pull request is that request: the maintainer has authorized the [Merging](README.md#merging) procedure for it, so follow it without asking again which merge method to use. Rebase with signatures, force-push only the pull request's branch with `--force-with-lease`, wait for both checks to pass, then fast-forward with `git push origin <branch>:main`. Never force-push `main`.

## Decisions and documentation

- Record a decision in `docs/decisions/ADR-NNN-title-in-words.md` when it picks a library, a protocol, a security rule or a project rule, or sets aside a plausible alternative. Follow the existing ADRs: Date, Status, then Context, Decision, Consequences, Alternatives considered. When a decision replaces an earlier one, update the earlier one's status.
- The Mermaid diagrams in the README are written by hand ([ADR-007](docs/decisions/ADR-007-hand-written-mermaid-for-the-system.md)): a change to a protocol, a process or turn taking updates them in the same pull request.
- The dependency diagram is generated with `uv run pydeps src/voice_bridge` and never committed ([ADR-006](docs/decisions/ADR-006-generated-diagrams-never-committed.md)). Nothing that a build produces is committed.
- Keep the README in step with what the code does: commands, diagnostics. A setting is documented by the `description` of its `Field`, which a test requires; `scripts/settings-doc.sh` generates the documentation from the schema, never committed.
