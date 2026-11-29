# ADR-044 — The bridge drops its own sentences heard back in the transcripts

**Date**: 2026-11-29
**Status**: proposed

## Context

#35 asks that speaking through the phone's speaker no longer loops. In the trial of 2026-11-29, the phone on its speaker at full volume, the bridge received its own sentences as the speaker's words, distorted or cut: « que l'essai est un sens le milieu. » for « Pour que l'essai ait un sens, le micro… », « J'ai reçu les mots de moi. », « Encore l'écho. Remettons... », and three sentences of a reply in one message. Each one cut the reply in progress, reached Claude and brought an answer, which came back in turn.

The standard answer is acoustic echo cancellation on the audio, with the signal played as its reference ([ADR-035](ADR-035-every-brick-of-the-voice-chain-is-swappable-behind-a-port.md)), which the player already hands to its `Reference` port ([ADR-038](ADR-038-the-transport-pulls-what-it-sends-from-one-player.md)). Over a mobile network the echo comes back after a round trip whose delay varies, and nothing yet measures whether WebRTC's audio processing module or speexdsp can follow it. Meanwhile, the bridge knows the text of every sentence it plays and when it begins to play.

## Decision

- **A first step filters the transcripts.** After speech recognition, the bridge compares each transcript with the sentences it began to play in the last `echo_filter.window` seconds, 20 by default, and reports a match as noise: turn taking resumes the reply it cut, as after a cough, and nothing reaches Claude. The log says `dropped '…', the bridge's own words heard back`.
- **Turn taking tells each sentence with the moment it begins to play**, a `Spoken` command issued with the first piece of its voice that plays, at the end of the voice before it; recordings are not told. The conversation's shell hands it to a `SaidAloud` port, and does the same for the acknowledgements, the announcements and the warning that the voice is lost, which it plays itself.
- **The rule is pure**, in the `transcribe` ability's domain: four words or more, `echo_filter.fewest_words`, are an echo when they are at least `echo_filter.likeness` alike, 0.75 by default, with a stretch of what was said, the sentences joined in the order they played, so that a cut echo or one spanning several sentences matches; fewer words are an echo only when they match one whole sentence, such as the acknowledgement « Continue. », so that a « oui » or an option repeated from a question passes. A transcript longer than all that was said is compared whole, so that a short acknowledgement inside a long sentence of the speaker's does not drop it.
- **The likeness is a port**, `Likeness`, with [RapidFuzz](https://github.com/rapidfuzz/RapidFuzz) as its adapter: `ratio` for a whole comparison and `partial_ratio` for the best stretch, a normalised Indel similarity, scaled to 0 to 1.
- **The audio step is another port, not this one.** Echo cancellation takes the microphone's frames and the reference frames, timed, before voice detection, and gives cleaned frames; this filter takes a transcript and the sentences said, after recognition, and gives a verdict. One port for both would have no input or output in common, so each step keeps its own: this one is `OwnWords`, in `transcribe/domain`; echo cancellation will be a port of the `listen` ability, fed by `Reference`. Both may run together, the filter catching what the cancellation lets through.
- **The settings follow the settings by port**: `[echo_filter]` names the adapter, `rapidfuzz` by default, or `none` to let every transcript through, and holds the three rules, which speak of the need, not of the tool.

## Consequences

- Speaking through the speaker no longer loops through Claude: the echo is neither forwarded nor acknowledged.
- The echo still cuts the reply. Voice detection hears it before it is transcribed, so the reply stops, then resumes its sentence from the start once the echo is dropped, and the resumed sentence may come back again: the speaker can hear the same start several times. Only a step before voice detection, echo cancellation on the audio, removes that.
- With headphones, nothing comes back, and the filter only costs a risk: words of the speaker's that repeat four words or more of a sentence said in the last 20 s at least 0.75 alike, such as reading a sentence back, are dropped. The log line tells it, and `none` turns the filter off.
- The window counts from the start of a sentence, so a sentence longer than about 15 s whose echo ends late may come back after the window and pass.
- Only one example of the trial has its sentence known; the others are matched against sentences rebuilt from them, so the threshold rests on few measures. The traces of a next trial without headphones calibrate it.
- RapidFuzz adds one compiled package, without dependencies.

## Alternatives considered

- **Echo cancellation on the audio first**, with WebRTC's audio processing module or speexdsp: the standard, and the only one that keeps the voice from cutting the reply, but its behaviour over a mobile round trip is unmeasured; it remains the next step of #35.
- **One port for both steps**: their inputs, outputs and places in the pipeline differ, so the port would have to accept either audio or text and answer either frames or a verdict.
- **`difflib` from the standard library**: no new dependency, but no best-stretch comparison, and its ratio is not an edit distance; matching a cut echo would mean writing the alignment by hand.
- **Exact comparison after normalisation**: none of the distorted echoes of the trial would match.
- **Ignoring any voice while the bridge speaks**: it would remove interruptions, which the speaker needs.
- **A window counted from the end of each sentence**: more exact, but the end is known only once its whole voice has arrived, while the echo of its start is already being transcribed.
