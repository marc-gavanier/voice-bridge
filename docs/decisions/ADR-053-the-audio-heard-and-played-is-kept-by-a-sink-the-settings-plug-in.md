# ADR-053 — The audio heard and played is kept by a sink the settings plug in

**Date**: 2026-11-30
**Status**: accepted, amends [ADR-038](ADR-038-the-transport-pulls-what-it-sends-from-one-player.md): the reference of what is sent now has a listener when the recording is on

## Context

The bridge kept no audio of what it heard from the speaker (#127). The only recording was `voice-bridge-recorder`, a program of its own that joined Mumble as the user `recorder`, listened to the bridge's user by name, and wrote each answer of the bridge as a WAV file next to the log, with the packets it lost on the way. Nothing in the settings turned it on or off, nor chose where it wrote, and it never heard the speaker.

#35, the cancellation of the echo, needs what the bridge plays and what it hears back on one clock, to measure the delay between them. Diagnosing a misheard or a slow turn needs what the bridge actually heard, before voice detection set any of it aside.

Three forces shape where the recording goes. [ADR-005](ADR-005-features-and-abilities-on-a-hexagonal-core.md) and [ADR-052](ADR-052-only-the-adapters-that-declare-a-tool-import-it.md) keep each part to what it needs, and #89 names recording as the example of an implementation doing more than its caller knows: the listening ability processes the voice and nothing else. [ADR-035](ADR-035-every-brick-of-the-voice-chain-is-swappable-behind-a-port.md) puts each step behind a port whose adapter the settings choose. And the audio of the voice is sensitive and heavy: [ADR-013](ADR-013-telemetry-behind-a-port-and-the-otel-extra.md) and [ADR-020](ADR-020-traces-and-metrics-kept-in-local-files-by-default.md) send the telemetry to files or a collector, and Sentry may receive errors, none of which should carry a voice.

The maintainer decided on 2026-11-30, in the comments of #127.

## Decision

- **Recording is log collection, not a step of the voice chain.** The audio heard and played flows where the application needs it; a sink, chosen by the settings at the entry point, may keep a copy, as a logging handler keeps log records. Neither hearing nor speaking knows it happens, nor carries any of its code: the listening ability does not import, call nor know the recording, and only `entrypoints/recording.py` imports the recording feature, which a test of `tests/architecture` holds beside import-linter's independence of the features.
- **Two taps, wired in `entrypoints/`.** What the bridge hears is tapped where the transport hands its frames to the conversation, before listening sees them, so it holds every sound of the speaker, those voice detection dismisses included. What the bridge plays is tapped on the player's reference of ADR-038: each frame sent, mixed, with the moment the transport took it. Both are timed on the bridge's clock, anyio's, so a take played and its echo heard can be set side by side.
- **A tap never waits.** It sends each sound on an unbounded memory stream without waiting, so the transport's receiving loop and the player's pull never wait on a disk; one task of the recording feature reads the stream and writes.
- **Takes split at silences.** The sounds of each stream are grouped into takes, as the recorder's were, closed after 1.5 s without a sound, or once a take lasts five minutes, so that a phone transmitting without pause does not make one take of a session held in memory. Each sound is laid at its moment from the start of its take, the silence before it filled with zeros, unless it is late by no more than 60 ms of jitter, so a pause keeps its length in the file and the packets' wandering adds no clicks. The silence, the longest take, how often the end of a take is checked, `patience`, and the jitter are settings of `[recording]`, 1.5 s, 300 s, 0.5 s and 60 ms by default; their defaults live in the settings, not in the domain, as #128 rules.
- **One section by port.** `[recording]` names the adapter, the `retention` and how takes are cut and laid; `[recording.files]` holds the files adapter's `directory`, `~/.local/state/voice-bridge/recordings` by default, and `heard` and `played`, both on, which choose the streams kept. `none`, the default, plugs nothing in and writes nothing, as a logger turned off. Turning the recording on or off by voice is a tool call, as those of #125 and #129, and out of scope here.
- **Files named after their start.** Each take is one WAV file, 16-bit mono at the transport's rate, `YYYY-MM-DD/HHMMSS.mmm-heard.wav` or `-played.wav`, the moment converted from the bridge's clock to the time of day. A link to the trace of each turn comes later.
- **Kept for a number of days, as the logs.** After each take kept, the folders of the oldest days beyond `retention`, 7 by default, are deleted; as [ADR-024](ADR-024-files-rotated-daily-and-kept-for-a-bounded-number-of-days.md) counts the days the bridge wrote, only folders named after a day count, and `"forever"` deletes none. The folders are made readable by their owner only.
- **Audio never goes to the telemetry nor to Sentry.** The recording has its own port and adapter, not the telemetry's; Sentry is already set up without local variables, so no frame reaches an error report.
- **`voice-bridge-recorder` is removed**, with the transport's role and the listening by name that only it used. The `recording` feature is kept and adapted: `domain/take.py` groups the sounds, lays them on the clock, names the files and chooses the expired days, without default values, exceptions nor clock reads, as #128 rules; the `record` ability's shell reads the stream and keeps the takes through the `Takes` port, and `WavFiles` is its adapter.

## Consequences

- With the recording on, an hour of conversation takes about 350 MB for each stream kept, before any silence between takes; seven days bound the disk taken to what a week of use writes.
- The last takes are kept when the bridge stops: the shell keeps the takes still open when its stream ends or it is cancelled, shielded from the cancellation.
- A take heard and the take played it answers are named to the millisecond on one clock, which #35 needs to read the delay of the echo; a sound's moment is when the transport received it or took it to send, not when it was voiced, so the delay read includes the transport's own buffering.
- What the server relays to the phone is no longer recorded: a loss between the server and the phone, which the recorder told from a loss in the bridge, is read from Mumble's statistics or the server's logs.
- The rehearsal, which shares the conversation, records the same way.
- The recordings hold the speaker's voice and what the bridge repeats of the machine; they stay in the XDG state directory, which backups usually leave out, as the event files of ADR-024 do.

## Alternatives considered

- **A Mumble participant that records**, the former `voice-bridge-recorder`: it hears what the server relays, but needs a second connection and a user of its own on the server, records nothing of the speaker unless it listens to them too, and times what it hears on another clock than the bridge's, which defeats #35.
- **Recording inside the listening pipeline**, `listen` publishing what it hears to a subscriber: the listening ability would carry a concern that is not its own, which #127 refuses, and it would see only what reaches it, not what the bridge plays.
- **The telemetry as the carrier**, the audio as events or attributes of the traces: OTLP and Sentry may leave the machine, and the voice is too sensitive and too heavy for them; a sink of its own keeps the audio local and the telemetry light.
- **One file per session, or per stream, appended to**: a crash leaves a WAV whose header is wrong, and a whole day in one file cannot be cut by retention; takes are whole files, named after their moment.
- **Rotating with `TimedRotatingFileHandler`**, as the logs: it rotates one file it writes, not a folder of files written each once; the same rule, days kept by count, is applied to the folders instead.
