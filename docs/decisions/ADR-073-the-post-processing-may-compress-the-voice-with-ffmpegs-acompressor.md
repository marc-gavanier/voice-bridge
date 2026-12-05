# ADR-073 — The post-processing may compress the voice, with FFmpeg's acompressor

**Date**: 2026-12-02
**Status**: proposed, extends [ADR-050](ADR-050-the-voice-goes-through-a-post-processing-port-and-its-speed-is-one-of-its-effects.md) with a second effect

## Context

The speech server's voice keeps the dynamics of each sentence: a soft word or the soft end of a sentence is lost under the hold music, the sound of a tool or the noise around a person who listens on the move. A dynamic range compressor is the standard tool to narrow the gap between the loud and the soft parts of speech. [ADR-050](ADR-050-the-voice-goes-through-a-post-processing-port-and-its-speed-is-one-of-its-effects.md) made the post-processing a port with FFmpeg as its adapter, `atempo` its only effect, and left a list of effects in the settings until a second effect could try its shape.

## Decision

- **FFmpeg's `acompressor`, right after `atempo`, in the same graph.** `FfmpegEffects` takes an optional compression and adds the filter, then an `aformat` back to 16-bit samples, since `acompressor` works in doubles. The voice is compressed at the server's rate, before resampling and gain, as [ADR-050](ADR-050-the-voice-goes-through-a-post-processing-port-and-its-speed-is-one-of-its-effects.md) keeps the stage.
- **Settings in `[post_processing.compressor]`, as a need of the stage.** `enabled`, off by default, then `threshold` in dBFS, `ratio`, `attack` and `release` in milliseconds and `makeup` in dB. Threshold and makeup are said in dB, the unit of every compressor, and handed to FFmpeg as the linear amplitudes it takes; the bounds are FFmpeg's own, rounded inside them: -60 to 0 dB, 1 to 20, 0.01 to 2000 ms, 0.01 to 9000 ms, 0 to 36 dB. The starting values are common ones for speech: -20 dB, 3:1, 10 ms, 150 ms, 4 dB.
- **The cache follows the compressor.** When enabled, the post-processing's fingerprint adds `acompressor` and its five values, so a change voices the acknowledgements and announcements again, at a reload too. Disabled, the graph and the fingerprint are those of the pace alone: the voice and the cache stay as they were.

## Consequences

- Nothing changes until the compressor is enabled; enabling it voices every cached clip again once.
- The stage now has two effects in a fixed order. A third effect, or a need to reorder them, is the time to decide on a list of effects in the settings.
- The values are a starting point, to be set by ear: a test on a synthetic signal only shows that a loud and a soft passage 20 dB apart come out 10 dB apart.

## Alternatives considered

- **FFmpeg's `dynaudnorm` or `speechnorm`**: they even out the level over seconds rather than within a word, with settings further from those of a compressor that a person knows; `acompressor` is the textbook tool and leaves room for a normaliser later.
- **`loudnorm`**: it targets an integrated loudness over the whole programme and needs two passes for its precise mode, which a voice streamed sentence by sentence does not allow.
- **Threshold and makeup as FFmpeg's linear values**: exact to the tool, but no one sets a compressor in amplitudes, and the settings would speak the adapter's language rather than the need's.
- **A list of effects in the settings now**: two effects with a fixed order do not yet need one, as [ADR-050](ADR-050-the-voice-goes-through-a-post-processing-port-and-its-speed-is-one-of-its-effects.md) expected.
