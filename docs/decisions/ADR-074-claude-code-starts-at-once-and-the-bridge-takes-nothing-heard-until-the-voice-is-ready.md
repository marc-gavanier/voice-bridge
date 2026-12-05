# ADR-074 — Claude Code starts at once and the bridge takes nothing heard until the voice is ready

**Date**: 2026-12-02
**Status**: proposed, supersedes the launcher's wait of [ADR-042](ADR-042-the-launcher-waits-for-the-voice-before-starting-the-bridge.md) and keeps its unit readiness, its warning and the check of the `reply` tool; amends [ADR-011](ADR-011-a-goodbye-ends-claude-code-with-sigterm.md): the SIGTERM of a goodbye reaches the launcher, which passes it on to Claude Code

## Context

[ADR-042](ADR-042-the-launcher-waits-for-the-voice-before-starting-the-bridge.md) made `scripts/claude-voice.sh` wait for Voxtral, about two minutes, before starting Claude Code. Claude Code's development channel confirmation, which the user validates with Enter, came only after that wait, so the user had to stay at the computer to start a voice session (#246). The speaker on the phone heard nothing meanwhile: the bridge was not on Mumble yet, and the greeting and the warning are voiced by Voxtral (#119). And once a session ended, nothing stopped Voxtral, since the launcher had replaced itself with `claude`: on 2026-12-01 its unit still held 12.6 GB of the GPU's 16 GB six hours after the last session (#248).

The bridge already joins Mumble before the voice is ready; only its greeting waited for Voxtral's health, while hearing, transcription and forwarding started at once.

## Decision

Marc decided on 2026-12-02 to start in parallel and to stop Voxtral with the session.

- **The launcher starts Claude Code at once.** When Voxtral's health does not answer, `claude-voice.sh` runs `voxtral.sh start --no-block`, which queues the unit without waiting, and starts Claude Code. The unit keeps the readiness of ADR-042: it is active only once `/health` answers.
- **The bridge takes nothing heard until the voice is ready.** Turn taking holds whether the voice is ready, a rule written first as Gherkin scenarios. A conversation started before the voice drops each utterance, logged as `dropped while the voice is not ready`: nothing is forwarded to the assistant, no direct order of [ADR-066](ADR-066-the-bridge-runs-an-order-that-names-a-tool-from-its-accepted-sheet-recognised-with-hassil.md) is run, the speaker's voice cuts nothing, and no phrased acknowledgement is asked for. The `reply` tool keeps its health check.
- **The bridge says that the voice is starting.** When its first health check fails, the bridge plays the language pack's `voice_starting`, « Lancement du synthétiseur vocal en cours. » in French, then the startup music. The notice is one of the announcements: it is voiced once the voice is ready and kept in their cache under the voice's fingerprint, so a later start reads it from the disk before Voxtral answers. A first start, or the first start after a change of voice, has none: it logs so, and only the music plays.
- **A startup music of its own.** `hold_music.startup_source` takes the same sources as the hold music and plays through the same player, on the music layer, with the hold music's volume and fades, so it goes down under every voice as [ADR-065](ADR-065-every-sound-below-the-voice-goes-down-by-its-priority-in-the-mix-and-pauses-at-nothing.md) says. It is empty by default: no sound ships with the bridge. The hold music waits for the voice.
- **Once ready, the bridge says so in the voice.** The startup music fades, the bridge says `voice_ready`, « Prêt à démarrer. », then greets as before, and takes what it hears from then on. A voice ready at the first check says nothing of its readiness.
- **The session ends with Voxtral.** The launcher runs Claude Code as a child and calls `voxtral.sh stop` when it exits, on EXIT, INT and TERM, whoever started the unit: one session runs at a time. A Voxtral at the address of another machine is neither started nor stopped. Claude Code keeps the terminal: the launcher hands it its standard input, restores the SIGINT and SIGQUIT a script's background command ignores, passes TERM, INT and HUP on to it, and exits with its status. The bridge still sends a goodbye's SIGTERM to the launcher's process ID, which reaches Claude Code that way.
- **Words heard during the load are dropped.** #119 left open whether to keep them for Claude; they are dropped by default, since Claude answering a stale « tu m'entends ? » once the voice is back would be worse than asking again. This point is to be confirmed by Marc after the first sessions.

## Consequences

- Claude Code's confirmation comes within seconds, and the speaker hears a notice, then music, instead of silence.
- A request said during the load is lost and must be repeated; `Prêt à démarrer.` invites it.
- Every session starts Voxtral cold, about 1.5 minutes: the cost Marc accepted for a free GPU between sessions. A second session, or a rehearsal, loses its voice when the first one ends.
- A Voxtral that never becomes ready fails its unit after ten minutes; the bridge then keeps waiting with its music, and only the log and `voxtral.sh logs` say why.
- Two more sentences in each of the nine languages; the translations other than French and English wait for a review by a speaker of each language.
- The launcher's handling of the terminal and of the signals is tried with fakes of `claude` in a pseudo-terminal, not on a real session.

## Alternatives considered

- **Keeping the launcher's wait.** It is ADR-042, and the confirmation that waits for it.
- **A sound generated in code for the startup**, proposed on #119: no file to choose, but a tone is less clear than a sentence, and the hold music's mechanism already plays any sound Marc picks.
- **A notice shipped with the language packs.** It would be synthesized audio committed to the repository, the product of a tool, which [ADR-006](ADR-006-generated-diagrams-never-committed.md) refuses; and it would not be in the session's voice.
- **Keeping the words heard during the load for Claude.** Set aside for now, as above.
- **Stopping only a Voxtral the launcher started.** It would leave the GPU taken after a session whose Voxtral was already running, which is the case of #248.
