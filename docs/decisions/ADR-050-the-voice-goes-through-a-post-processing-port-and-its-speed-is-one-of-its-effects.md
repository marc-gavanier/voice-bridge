# ADR-050 — The voice goes through a post-processing port, and its speed is one of its effects

**Date**: 2026-11-29
**Status**: accepted, amends [ADR-027](ADR-027-the-bridge-sets-the-pace-of-the-speech-with-ffmpegs-atempo.md) for where the speed is set and who applies `atempo`

## Context

[ADR-027](ADR-027-the-bridge-sets-the-pace-of-the-speech-with-ffmpegs-atempo.md) has the bridge stretch the voice with FFmpeg's `atempo`, at the speech server's rate, before resampling and gain. The speech adapter took a `Pacing` port and the speed, `speech_synthesis.speed`, and `atempo` lived in `libraries/audio/tempo.py`, so the tool sat in a library that any part could import, and the speed sat in the settings of the synthesis.

#89 decides that a part knows only what it needs, through a port: for the speed of the voice, the port is the post-processing stage of #121, speed being one effect among others; each implementation chooses its tool; the settings of a stage speak only of the need at its root, and an adapter keeps its own values in a sub-section named after it. #121 asks for a chain of effects chosen by the settings, and leaves open where it runs, before or after resampling, and whether the gain joins it.

## Decision

- **A post-processing port.** `speak/domain` has `PostProcessing`: given the rate of the audio, it gives an `Effect`, which takes PCM pushed in pieces and gives PCM, with `end` to flush what it holds back; and a `fingerprint` that names what it does. The synthesis adapter applies it to each sentence, streamed or whole.
- **FFmpeg as its first adapter.** `FfmpegEffects` in the speak ability's `implementation` builds the `atempo` graph through PyAV from the speed, and lets the audio through at the natural speed, as `tempo.py` did; it leaves `libraries`.
- **Settings by stage.** `[post_processing]` names its `adapter`, `ffmpeg` by default, and holds `speed`, the need, whatever the tool. The `ffmpeg` adapter has no value of its own, so no sub-section yet. `speech_synthesis.speed` is refused with a message that says where it went, as `clips` does for its removed keys.
- **Nothing changes in the sound.** The stage still runs inside the synthesis adapter, at the server's rate, before resampling and gain: moving it between synthesis and the mix, or the gain into it, would change the voice, and stays with #121.
- **The cache key follows the stage.** The synthesis fingerprint ends with the post-processing's, `atempo` and the speed, in place of the speed and the `atempo` the entry point added.

## Consequences

- Another effect, or another tool for the speed, is a new adapter of the port and its sub-section, without touching the synthesis adapter or the root of `[post_processing]`.
- A synthesis adapter added later receives the stage the same way, as long as it applies it.
- An older `config.toml` with `speech_synthesis.speed` stops the bridge at start until the key moves.
- The cache key changes once, so the acknowledgements and announcements are voiced again at the first start.

## Alternatives considered

- **Keeping the speed in `[speech_synthesis]`**: the synthesis would keep a setting it does not use, and a stage of its own would be configured from another one's section.
- **Running the stage after the synthesis adapter, at the transport's rate**: one place for every synthesis adapter, but `atempo` at 48 kHz and after the gain gives another sound; #121 decides it with a listening test.
- **A list of effects in the settings now**, as #121 proposes: with one effect only, its shape would be chosen without a second effect to try it on.
