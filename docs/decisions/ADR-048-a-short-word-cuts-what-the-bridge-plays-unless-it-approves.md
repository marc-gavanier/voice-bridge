# ADR-048 — A short word cuts what the bridge plays unless it approves, and the hold music yields to the speaker and to the tools

**Date**: 2026-11-29
**Status**: proposed, amends [ADR-046](ADR-046-the-sound-of-the-users-tools-comes-back-through-an-output-the-bridge-creates-and-goes-down-under-every-voice.md) for the hold music over the tools' sound; amended by [ADR-065](ADR-065-every-sound-below-the-voice-goes-down-by-its-priority-in-the-mix-and-pauses-at-nothing.md): the hold music goes down in the mix under the tools' sound, the voices and the clips, rather than being stopped

## Context

#138 counts, on 2026-11-29 between 16:10 and 17:58, 99 of 444 pieces of speech overlapping a sound of the bridge by more than 0.15 s: 85 the hold music, 11 a reply, 2 an acknowledgement, 1 an announcement. Three defects of turn taking explain them:

- A first piece shorter than `voice_activity.barge_in`, 0.5 s of voice, is transcribed while the bridge plays; `_interrupt` then began with `if state.hearing: return`, so no later voice cut anything until the words were forwarded.
- A voice that cut a reply left a wait for the hold music scheduled, and that wait started the music without looking at the speaker, nor at the music already playing: about 14 s of music over six pieces of speech, and the music started twice in a row.
- Acknowledgements, announcements and the warning that the voice is lost were played by the conversation's shell without turn taking knowing it: the voice never cut them, and the reply's planned end, which times the echo filter of [ADR-044](ADR-044-the-bridge-drops-its-own-sentences-heard-back-in-the-transcripts.md) and the hold music, left them out.

The maintainer decided, to be reassessed with use on 2026-11-30: while the bridge talks or plays, a short word of approval, such as « oui », « hm » or « d'accord », does not cut; any other short word cuts; a long sentence always cuts; the hold music does not play while the sound of a tool ([ADR-046](ADR-046-the-sound-of-the-users-tools-comes-back-through-an-output-the-bridge-creates-and-goes-down-under-every-voice.md)) plays, and fades when a tool starts to sound.

## Decision

- **A long sentence cuts at voice detection, a short word at its transcription.** A short word never reaches `barge_in`, so its words are known only once Whisper has transcribed them. `Transcribed` now carries its moment, whether it stops and whether it approves. A word that does not approve cuts a reply the speaker has heard, as a voice detected would, drops the rest of it and marks the words as an interruption; it stops the hold music too. The stop route keeps its rule: it cuts even a reply not heard yet.
- **The words of approval are a list per language**, `approvals` in each language's TOML file. A transcript approves when, normalised as for the hallucinations, it is made only of entries of the list, such as « Oui, oui. » or « Hm, d'accord. ». The domain only receives the verdict; the entry point computes it, outside the router, so that no threshold of the router decides whether the voice is cut. A test checks that no entry of any language is taken by the stop route.
- **A voice detected after a first short word cuts again**, but only what still sounds: a reply that arrived since the cut, still waiting for the speaker, is not cut by the speaker going on.
- **The wait for the hold music is dropped by every voice that cuts**, and the music refuses to start while it already plays, while the speaker's words are heard, transcribed or waiting, and for `TOOLS_QUIET_AFTER`, one second, after the tools last sounded; in the last two cases the wait starts again, so the music still comes once all is quiet.
- **The tools' sound is told to turn taking.** The relay of ADR-046 tells each sound it relays, at most every 0.25 s, as `ToolsSounded`; turn taking stops the hold music when a tool sounds over it, and waits again from then.
- **The clips the shell plays are told back.** After it plays an acknowledgement, an announcement or the warning, the shell steps turn taking at once with `Interjected`, the clip's length and moment, before any other event. The next sentence is timed after it, and a wait for the hold music starts again from its end.
- **Only words cut a clip, never the voice alone.** Without headphones a clip comes back to the microphone and is detected as voice before it is transcribed; cut then, it would cut itself, and nothing could resume it as a reply is resumed. Its words, once transcribed, are the bridge's own, which ADR-044 drops as noise, so words that cut a clip are the speaker's. Cutting a clip does not mark the speaker's words as an interruption, since Claude's reply was not cut.

## Consequences

- A short word other than approval cuts later than a voice: about 0.7 s after it ends in the measures of #44 of 2026-11-29, 0.48 s of end of turn and 0.21 s of transcription in median, against 0.5 s of voice for a long sentence; up to `end_of_turn.smart_turn.unfinished_silence`, 2 s, later when Smart Turn judges the word unfinished, as « ou alors… » or « attends… » may be, and `end_of_turn.silence` with the silence adapter.
- A word of approval transcribed wrong, such as « oui » heard as « non », cuts the voice; a word of approval held long enough to reach `barge_in` cuts it too, since voice detection knows no words.
- A word of approval still reaches Claude as words, as before, and the next sentence of the reply waits for its settle: the reply pauses between two sentences instead of being cut. Whether such words should reach Claude at all was not decided; they still do.
- An acknowledgement lasts about a second, so it is mostly over before the words that would cut it are transcribed: in practice the speaker's voice still plays over most acknowledgements. Only echo cancellation on the audio (#35) would let the voice alone cut them safely.
- Every `HoldLasted` carries its moment, and the hold music may come back up to `hold_music.delay` after a sound of the speaker's that was neither words nor a cut.
- The two intervals, 0.25 s between the tools' tellings and 1 s of quiet, are constants, not settings: they only need the second to exceed the first.
- The hold music no longer plays over the tools' sound, as ADR-046 left it.

## Alternatives considered

- **Cutting on every short word, approval included**: the speaker could no longer say « hm » while listening; set aside by the maintainer.
- **Never cutting on a short word, as before but for the stop**: the defect of #138, words such as « non » or « attends » playing on under the voice.
- **Deciding approval with a route of the router**: its scores on one or two words are close to its threshold for unrelated words ([ADR-030](ADR-030-the-acknowledgement-thresholds-sit-above-the-noise-of-unrelated-sentences.md)), so a list is more predictable for a choice that cuts the voice.
- **Cutting the clips at voice detection**, as the replies: they would cut themselves on their own echo without headphones, and a clip cut is not resumed.
- **Turning off the hearing guard without looking at what sounds**: a reply arriving after a cut, still held for the speaker, would have been cut and dropped by the speaker going on.
- **A setting for the tools' quiet**: no measure yet asks for another value than a second.
