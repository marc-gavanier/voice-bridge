# ADR-057 — The bridge reloads its free settings on SIGHUP

**Date**: 2026-11-30
**Status**: accepted, extended by [ADR-059](ADR-059-a-reload-rebuilds-the-voice-the-music-and-the-files-between-turns.md): the settings to rebuild apply too, between turns, among them `cache_directory`, `[logging]` and the echo filter's adapter

## Context

Issue #88 asks for settings to change without restarting the bridge, since a restart also ends the Claude Code session it serves. Until now every value was fixed when `converse` started: the settings were loaded once, the frozen `Ears`, `UtteranceRules`, mix and routes were built from them, and the conversation copied its settle, hold music delay and wait for an unanswered assistant into its state.

An inventory of the 100 settings on 2026-11-30, recorded in #88, sorted them by what a change costs: 25 free, read at each use or held in an immutable value that can be swapped while the state around it is kept; 20 that need a value or an adapter rebuilt between turns, such as the voice, which voices every clip again; 14 a model reloaded; 15 a reconnection; 26 a restart, among them the language, which Claude Code receives once in the channel's instructions. The maintainer chose to start with the free settings.

No systemd unit runs the bridge: Claude Code starts it as the stdio MCP server `voice`, through `uv run`, so `systemctl reload` does not apply, and `pkill -HUP -f voice-bridge-channel` reaches both `uv` and the Python process under it. A SIGHUP ended the bridge, its default action.

## Decision

- **SIGHUP asks for a reload**, the Unix convention for a service and what `systemctl reload` sends. The file is never watched: an editor saves in steps, and a typo would apply in the middle of a conversation. The bridge opens anyio's `open_signal_receiver(signal.SIGHUP)` around the session and hands each hangup to `reload_on`, which runs in the task group of the session, beside the activity socket.
- **Read and validated whole, in a thread.** `read_settings` reads `config.toml` and validates it with pydantic in a worker thread; an unreadable or missing file, a file that is not TOML, or settings pydantic refuses come back as `Unreadable` with the reason, and the running settings stay. The reason built from a `ValidationError` leaves out the input values, so that a password typed in the wrong place never reaches the log.
- **Only the free settings apply.** `reloaded()` builds the settings that now run: the running ones with the free keys of the new file, named one by one in `tuned()`. They are the thresholds and durations of voice activity, Silero's voice probability, the end of turn's silence and settle and, with Smart Turn, its short pause, unfinished silence and turn threshold, the echo filter's window, fewest words and likeness, the six values of the tools' sound ducking, the hold music's delay, the wait for an unanswered assistant and the understanding's threshold: 24 keys. The log names what applied, and every other key that changed as needing a restart, comparing the running settings with the file's.
- **An adapter change is a restart.** A section whose `adapter` changed keeps its running values, but for the settle and the ducking, which every adapter of their section shares and no cross-check ties to the rest: mixing the new values of one adapter with the old adapter's could break a check that held in each file, such as Smart Turn's short pause staying below the silence.
- **The environment wins.** A key set by a `VOICE_BRIDGE_*` variable keeps the environment's value at every reload, as at start; when the file changes it, the log names the key and its variable, read case-insensitively and split on `__` as pydantic-settings does.
- **Each consumer gets the new values its own way.** Turn taking receives a `Reconfigured` event carrying the settle, the hold music delay and the unanswered wait, applied in `step` and written first as Gherkin scenarios: it commands nothing, a wait under way keeps its length, and the next wait takes the new value. Listening takes a `Tuning` on a memory stream of its own, one per consumer since anyio's streams give each item to a single receiver and have no broadcast, and applies the latest before each frame. The mix, the echo filter and the understanding are single objects already shared by several tasks on the one event loop, so they change in place: `Player.retune` through the domain's `retuned`, which keeps the level the tools' sound has reached; the echo filter's rules, kept by the same object that remembers what the bridge said; `Understanding.reroute`, which keeps the encoder and forgets the meaning it cached.
- **A PID file names the bridge.** The bridge writes its process id to `$XDG_RUNTIME_DIR/voice-bridge/bridge.pid` and holds an `flock` on it while it runs, as BSD's `pidfile(3)` does, so that a reader tells a running bridge from a file left by one that crashed without trusting an id the kernel may have reused. It removes the file at exit, and leaves alone a file another bridge holds. `voice-bridge-reload` sends the SIGHUP to the holder, and refuses with a message and a failing status when no bridge holds the file.
- **The rehearsal does not reload.** Started from a terminal, it keeps the default action of SIGHUP and ends when the terminal closes.

## Consequences

- Tuning voice detection, the end of turn, the echo filter or the ducking no longer costs a restart of the session: edit, run `voice-bridge-reload`, and the log says what applied.
- `cache_directory`, counted free by the inventory, needs a restart: it is read only when the clips are voiced, at start, so a new value would change nothing until then. ADR-059 applies it with the voice, whose clips it voices again.
- The `[logging]` section needs a restart in this step, so a reload never applies it and `dictConfig` cannot refuse it at reload; ADR-059 applies it, keeping the running logging when `dictConfig` refuses it.
- The traces' resource attributes, `silence` and `settle` among them, keep the values of the start until the telemetry is rebuilt, which ADR-059 does for files.
- A SIGHUP no longer ends the bridge. It still ends when Claude Code does: its stdin closes, the MCP server's loop returns, and the task group the reload runs in is cancelled. Checked on 2026-11-30 with a bridge whose stdin was a FIFO: three reloads, then the writer killed, and the bridge exited with status 0 two seconds later, its PID file removed.
- A SIGHUP that arrives before the receiver opens, while Python starts, still ends the bridge.
- A second bridge on the same machine finds the PID file taken and says so in its log; `voice-bridge-reload` reaches the first one.
- The 20 settings to rebuild between turns, the voice and the clips among them, come in a later step, ADR-059; the D-Bus interface of #124 may offer a `Reload` method doing what the signal does.

## Alternatives considered

- **Watching the file**, with inotify or a polling library: applies a half-written file or a typo mid-conversation, and makes every save a reload.
- **`pkill -HUP -f voice-bridge-channel`**: reaches both `uv`, which forwards the signal, and Python, so the bridge reloads twice, and it matches any other process with that name, such as the rehearsal's launcher.
- **A PID file without a lock**, checked with `kill(pid, 0)`: a file left by a crash names an id the kernel may have given to another process, which would then receive the SIGHUP.
- **One broadcast object for every consumer**, such as a shared "latest settings" cell: anyio has none, and reading a mutable cell from each task hides when a value changes; streams for the tasks that hold frozen values and in-place changes for the objects already shared keep each change at one point.
- **Rebuilding the conversation with the new settings**: loses the turn in progress, where a domain event keeps its state.
- **Applying every key of a section whose adapter changed**: mixes two adapters' values that no validation checked together.
