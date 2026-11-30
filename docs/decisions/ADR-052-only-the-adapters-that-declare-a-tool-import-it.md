# ADR-052 — Only the adapters that declare a tool import it

**Date**: 2026-11-30
**Status**: accepted, partly supersedes [ADR-005](ADR-005-features-and-abilities-on-a-hexagonal-core.md) for its sixth rule on imports

## Context

[ADR-035](ADR-035-every-brick-of-the-voice-chain-is-swappable-behind-a-port.md) put every brick of the voice chain behind a port, and the drifts it corrected had passed every architecture check. The sixth rule of [ADR-005](ADR-005-features-and-abilities-on-a-hexagonal-core.md) let an ability's `implementation` import any of `voice_bridge.libraries` and any outside package, and nothing told a shell from an adapter: a shell could build a Whisper model, read a file with PyAV or retry with stamina, and pass. The layers contract kept `libraries` under the features without saying who uses them, and the routing model, a constant in the code, was out of reach of any import rule.

#89 states the rule: a part of the system knows only what it needs, through a port, never how it is done; implementations vary, and may do more than their caller knows, such as recording the audio; only the composition root knows the choices and assembles them. The ports of ADR-035 are now in place, so the rule can be checked on code that no longer moves.

Two tools could hold the allow lists. [Tach](https://github.com/tach-org/tach), checked on 2026-11-29 at 0.35.3, declares the dependencies of each module, but it ignores the standard library in its per-module rules, so it cannot forbid a shell disk and network access, and it does not fail on an exception that no longer applies to an outside package. Its maintenance, the reason first given against it, no longer holds: it moved to `tach-org` and released 0.35.3 on 2026-10-06.

## Decision

- **A shell and its adapters.** In an ability's `implementation`, the module named after the ability is its shell; every other module is an adapter. A feature's `implementation` holds adapters only.
- **A shell knows only its ports.** It imports its ability's and its feature's `domain`, the pure audio computations `voice_bridge.libraries.audio.pcm` and `wav`, anyio and the standard library; it neither imports an adapter nor reaches disk or network, and leaves retries to the adapters, which the port asks for them. A pytest allow list on grimp's graph checks it, next to those of the domains.
- **An outside engine is imported only by the adapters that declare it.** pymumble-rev and its Opus codec, faster-whisper, ONNX Runtime, the Hugging Face hub client, transformers, tokenizers, pooch, PyAV, the speech synthesis client and RapidFuzz each have an import-linter `protected` contract whose allowed importers are the adapters that use them. A new adapter of the same tool adds its line; the choice of a tool stays inside its adapter, and several adapters may declare the same package.
- **numpy and soxr** are imported only by `voice_bridge.libraries.audio` and by adapters, never by a domain or a shell.
- **A library of a tool is imported only by its adapter.** `voice_bridge.libraries.claude_code` is imported only by the Claude Code adapter `claude_tools`. The Mumble library #89 names has already become the transport's adapter, which the pymumble-rev contract covers.
- **Only entry points assemble adapters.** The `protected` contracts of ADR-005's seventh rule stay, and the shell's allow list forbids it its own adapters.
- **Direct imports only.** Every rule checks direct imports, so a shell may import `pcm` without importing numpy itself.
- **Model identifiers come from the settings.** A call that fetches a model, through the Hugging Face hub, pooch or faster-whisper, takes only values its caller passes in, and no string outside `configuration` holds a URL, a 40-character digest or a model file name; a pytest check reads the source for both. The adapter's values sit in its own sub-section, with their current defaults: Silero's URL and hash, Smart Turn's repository, file and revision, the encoder's repository, files and revision.
- **Exceptions are data, one line each, next to the rule they relax, and fail once unneeded.** An import exception is an `ignore_imports` line of its contract, which import-linter refuses when it matches no import; today the one exception is `voice-bridge-claude-settings`, which writes Claude Code's settings from its library. A test file with no source of its name is a line of `GAPS` in `tests/architecture/test_test_files.py`, which fails when the file has its source or no longer exists.
- **One test file per source file.** `tests/<path>/test_<name>.py`, with its `_properties` and `_scenarios` companions, exercises `src/voice_bridge/<path>/<name>.py`; the gaps are the tests of each language's pack, the French test of the echo filter and the test of the hooks.
- **alint at La Coop's precision.** Every rule of La Coop de la médiation numérique's `.alint.yml` that has a meaning in Python is transposed: the zones of the code, folders that hold only folders and an empty `__init__.py`, Python only in the code, snake_case names, tests that run and stay out of the code, scenarios beside a domain, stubs in `typings`, a shell's ports in `domain/ports.py`, no empty or blank file, at most 32 files per folder, no paths that differ by case alone. The categories of files by role, the Next.js routes, the UI folders, the jobs and the e2e tree have none.
- **Settings documentation from the schema.** Each setting carries its description in its `Field`; `settings_schema()` gives the JSON Schema pydantic produces, without titles and without a default path of the machine it runs on, and [json-schema-for-humans](https://github.com/coveooss/json-schema-for-humans) renders it to Markdown with `scripts/settings-doc.sh`. Following [ADR-006](ADR-006-generated-diagrams-never-committed.md), it is never committed: the Checks workflow builds it on every run and attaches it as the `settings` artifact, and a test requires every setting to be described.
- **Tach is not adopted**; the allow lists stay a pytest check on grimp next to import-linter.

## Consequences

- A shell that imports an engine, an adapter or a library other than `pcm` and `wav` fails, so an ability that needs a tool states it as a port first.
- An adapter of a tool the contracts already know adds its module to the tool's contract, a rule change visible in its commit and in the issue the Rule change workflow opens.
- A new outside package used only by an adapter needs no contract; one used by a shell fails the allow list until a port takes it.
- The README no longer holds the table of settings; the generated documentation does, from the descriptions next to each field.
- The alint rules all exist in alint 0.22.1; moving to 0.23.0 waits for the ten days of `exclude-newer`, from 2026-12-02.

## Alternatives considered

- **Tach**, declaring each module's dependencies: it cannot forbid the standard library's disk and network modules to a shell, nor fail on an outside package's exception no longer needed.
- **pytestarch**, architecture rules written as pytest assertions: another graph beside grimp's, which import-linter already builds.
- **One list of every exception in its own file**: it would sit away from the rules it relaxes, and import-linter would still need its own `ignore_imports`.
- **A forbidden contract per engine**, listing who may not import it: a new module would pass by default, where a `protected` contract refuses it.
- **Shells told apart by a list**: it would need updating for each ability, where the shell's name already says it.
- **Committing the generated settings documentation in the README**, as settings-doc does between markers: a build output in the repository, which ADR-006 refuses; and settings-doc documents environment variables rather than the TOML sections.
