# ADR-071 — The bridge follows the delay of the echo, with GCC-PHAT from pyroomacoustics

**Date**: 2026-11-30
**Status**: proposed, amends [ADR-064](ADR-064-the-sound-heard-goes-through-an-input-processing-stage-and-cancelling-the-echo-is-its-first-adapter.md): `reference_delay` and `stream_delay` become the delay the following starts from

## Context

[ADR-064](ADR-064-the-sound-heard-goes-through-an-input-processing-stage-and-cancelling-the-echo-is-its-first-adapter.md) hands WebRTC's echo canceller the reference `reference_delay` late and tells it `stream_delay`, 680 ms together, measured once. The sessions of 2026-11-30 on a loudspeaker showed the delay of the echo moving between 550 and 1250 ms: it changes when the phone starts playing again after a silence, and it drifts while a take lasts, by some 250 ms in five minutes at 20:25, because the phone's clock and the bridge's do not run at the same rate and the sounds heard are laid one after the other on the bridge's clock. WebRTC kept up while the delay stayed within about 220 ms of the one it was told and lost the echo beyond. From 20:25:47 to 20:30:30, the echo, then 1.2 to 1.4 s late, was taken for the speaker's voice: each cut reply resumed its sentence, whose echo cut it again, about fifteen times.

WebRTC estimates the delay itself, but only within a window of about half a second after the one it is told, and LiveKit's SDK exposes no setting for it. Estimating the delay between two signals is the classic time delay estimation problem, whose reference method is the generalised cross-correlation with the phase transform, GCC-PHAT (Knapp and Carter, 1976): it whitens both spectra so that the peak stays sharp in a reverberant room. pyroomacoustics, maintained by EPFL's LCAV and published with wheels for Python 3.14, provides it as `pyroomacoustics.sync.correlate(x1, x2, phat=True)`.

## Decision

- **The delay of the echo is estimated, every quarter of a second.** `PyroomacousticsDelay` in the listening ability's `implementation` resamples to 8 kHz the last second heard, before any processing, and what was played over it and the two seconds before, then correlates them with `sync.correlate(..., phat=True)`; the lag of the peak is the delay, the height of the peak its strength. It gives nothing when either is silent.
- **The domain decides whether to follow.** `domain/echo_delay.py` trusts an estimate whose strength reaches `strength`, 0.15, and which lies inside the range searched rather than on its edge; the delay followed moves once two trusted estimates in a row agree within `agreement`, 50 ms, and differ from it by more. The rules are written first as Gherkin scenarios, and Hypothesis checks that the delay followed is always where it started or a trusted estimate.
- **The reference takes what the stage does not.** The reference is handed `reference_delay(echo, lead)` late, the delay followed less the share left to the stage, LiveKit's `stream_delay`, never below zero. The following starts from `reference_delay` and `stream_delay` added, as before.
- **What it needs is kept by the timeline.** The timeline of [ADR-064](ADR-064-the-sound-heard-goes-through-an-input-processing-stage-and-cancelling-the-echo-is-its-first-adapter.md) keeps, besides what was played, what was heard, both for `window` and `longest`, 3 s; `recent` gives the two windows the estimator reads. Without following, it keeps what it kept before.
- **Off the event loop.** Each estimate costs 6 ms at the median, 8 ms at the 99th percentile and 24 ms at most on the development machine, 2 % of one core at four a second: it runs in a worker thread through `anyio.to_thread.run_sync`, as Whisper does; the windows are taken on the event loop, so the thread reads only its own copies. A frame heard still costs 0.25 ms on the loop.
- **Settings.** `[input_processing.follow]` holds `adapter`, `pyroomacoustics` by default or `none` to keep the delay fixed, `every`, `window`, `longest`, `strength` and `agreement`. All but `adapter` apply at a reload, which keeps the delay followed; `adapter` needs a restart.
- **An extra and a contract.** pyroomacoustics joins the `livekit` extra, since it serves only the echo canceller, and the development dependencies; a `protected` contract lets only its adapter import it, as [ADR-052](ADR-052-only-the-adapters-that-declare-a-tool-import-it.md) asks. Without it, the bridge logs a warning and keeps the delay fixed.

## Consequences

Replayed offline through the stage, the adapter and Silero, on the takes of 2026-11-30, with the defaults:

| Takes | Delay | Echo lowered | Voice detected in the echo | Echo utterances | Interruptions | Voice in the first 3 s of a reprise |
|---|---|---|---|---|---|---|
| 20:25–20:31, the loop | fixed | 1.8 dB | 24.0 s | 19 | 19 | 9.6 s |
| 20:25–20:31, the loop | followed | 10.1 dB | 14.3 s | 6 | 19 | 0.4 s |
| 17:11–17:16 | fixed | 12.3 dB | 1.3 s | 1 | 0 | 0.2 s |
| 17:11–17:16 | followed | 13.9 dB | 1.4 s | 0 | 0 | 0.2 s |
| 20:17–20:27 | fixed | 8.3 dB | 38.5 s | 17 | 29 | 6.3 s |
| 20:17–20:27 | followed | 10.1 dB | 37.8 s | 13 | 30 | 6.4 s |

- In the loop, the echo no longer reaches voice detection: from 20:25:47 to 20:30:30, the utterances voice detection would have handed Whisper fall from 17, nearly all the echo of the repeated sentence, to 3, of which Whisper, run offline on them, heard two as the speaker's own words and one as a single word of 0.7 s; the voice detected in the first three seconds of a reprise, before the canceller converges, falls from 9.6 to 0.4 s. The interruptions counted come at the start of the replay, before two estimates agree, and where the speaker spoke over the bridge, with the delay fixed or followed alike.
- From 20:17 to 20:27, the delay followed was right, within the 220 ms WebRTC absorbs, as the fixed one mostly was; the echo that still gets through there is not a matter of delay, and the echo filter on the words is still needed.
- The speaker's voice keeps its level: 0.26 to 0.46 dB lost, as with the delay fixed; every utterance said away from the echo is still detected, and the voice said over the echo at 13:35:01 is detected as long, 2.68 s of 3.2 s, as without processing.
- Until two estimates agree, at the start of a session or when the delay jumps, the reference stays where it was: half a second to a second of echo may get through, as before.
- A spurious estimate could move the reference where there is no echo; with headphones, where nothing comes back, that costs nothing, and the next echo moves it back. Two estimates in a row must agree, from a strength of 0.15, which the replays kept clear of the spurious peaks seen at 0.1.
- The `livekit` extra grows by pyroomacoustics and SciPy, about 40 MB; pyroomacoustics also declares Cython as a dependency of its install.

## Alternatives considered

- **The delay fixed and set again by hand**, as ADR-064 left it: the delay changes within a session, with each reprise and with the drift of the clocks.
- **A cross-correlation written in numpy**: GCC-PHAT is a few lines, but a maintained library holds the reference implementation.
- **The silence sent between sentences**, so that the phone keeps its playback buffer and the delay no longer changes with each reprise: it touches every listener of the transport, keeps the bridge shown as speaking in Mumble, and leaves the drift of the clocks, which the following absorbs anyway.
- **A larger WebRTC window**: LiveKit's SDK exposes none of AEC3's settings.
- **Following each estimate at once**: a single estimate can be wrong, and moving the reference by a few milliseconds every quarter of a second makes the canceller start learning again for nothing.
