# ADR-046 — The sound of the user's tools comes back through an output the bridge creates, and goes down under every voice

**Date**: 2026-11-29
**Status**: proposed, amends [ADR-038](ADR-038-the-transport-pulls-what-it-sends-from-one-player.md) for how the layers meet and what stopping drops; amended by [ADR-048](ADR-048-a-short-word-cuts-what-the-bridge-plays-unless-it-approves.md) for the hold music over the tools' sound; amended by [ADR-065](ADR-065-every-sound-below-the-voice-goes-down-by-its-priority-in-the-mix-and-pauses-at-nothing.md): the ducking applies to every layer below the voice, from `[ducking]`, and pauses a sound that can resume at nothing

## Context

#120 asks for a music player driven by voice, with no integration proper to any player: the player plays to a virtual audio output that the bridge creates at start and removes at stop, on a machine with no prior setup, and the bridge takes its sound back into the call through the Linux audio system. While someone speaks, the speaker or the bridge, the music goes down: a quick first drop as soon as speech begins, then a fade towards nothing as the exchange lasts, and a smooth return after a short quiet time, with levels and durations as settings.

ADR-038 mixes two layers, the voice and the music, in a pure domain; a sound on an idle layer waits for everything already queued, and stopping drops every layer. It says that changing how the layers meet, such as the music fading under the voice, changes that rule alone.

Checked on 2026-11-29 with PipeWire 1.0.5, on an output of test fed with a generated sine, the default output and input unchanged throughout:

- `pw-record` given `media.class` `Audio/Sink` as a property is an output of its own: other programs see it and play to it, and it writes what they play to its standard output as raw PCM. The output exists while the process runs and goes away with it.
- Given `stream.capture.sink` and `--target`, `pw-record` takes what an existing output plays instead.
- An output idle is suspended and writes nothing; a monitor of an existing output writes silence.
- The output declares the lowest `priority.session` and `priority.driver`, so it is never chosen as the default.

## Decision

- **An output of the bridge's own, from one process.** The `relay_tools` ability of the speaking feature has a `Capture` port; its PipeWire adapter runs `pw-record` as a child process, mono, 16 bits, at the rate of the call, as an output named `tool_sound.pipewire.sink`, `voice-bridge` by default, with the lowest priorities. The output lives exactly as long as the process: the bridge creates it at start, and ends the process, then kills it after a grace, when it stops. `tool_sound.pipewire.target` names an existing output to take the sound of instead. The adapter `none` leaves it out.
- **Nothing proper to a player.** Any program that plays to that output is heard in the call; the bridge's own voice never passes through it, since it goes straight to the mix.
- **A third layer, live.** The `TOOLS` layer of the mix takes what the capture gives, whole samples only, and drops what is all silence. Unlike the bridge's layers, it plays at once rather than after what is queued, and nothing waits for it; it holds at most `tool_sound.held`, 0.2 s by default, dropping its oldest sound beyond, so the two clocks, PipeWire's and the transport's, never let it drift late; and it plays a frame only once a whole one is there.
- **Ducking in the pure domain.** The level of the `TOOLS` layer moves on every frame the transport pulls, as a ramp within the frame: whenever the voice layer sounds or the speaker's voice is detected, it drops from full to `tool_sound.lowered` within `tool_sound.drop`, then on to nothing within `tool_sound.fade`; once nobody has spoken for `tool_sound.quiet`, it rises back to full within `tool_sound.rise`. The speaker's voice counts from the first frame voice detection keeps, before any interruption is decided, until the utterance is closed or dismissed; the entry point hands these moments from listening to the player. The rules are scenarios in `ducking.feature`.
- **Stopping drops the bridge's own sound only.** The conversation's stop still drops the voice and the music layers, as ADR-038 says, and no longer the `TOOLS` layer, nor its level: speaking over the bridge cuts the bridge, not the user's music.

## Consequences

- Nothing needs setting up on the machine, and nothing is left on it when the bridge ends normally. If the bridge is killed, `pw-record` may live on until it next writes to its closed output, so the output may linger until something plays to it; this was not tried.
- A player has to be pointed at the output, by its own setting or by the user's; the bridge does not move streams.
- At zero, the music keeps playing unheard: pausing it, so that nothing of a track is lost, needs the orders of #130 over MPRIS, and telling a track from a live stream too.
- The hold music still plays on its own layer, at its own volume, over the tools' sound, which it does not duck.
- Clock drift between PipeWire and the transport shows as a frame of 20 ms skipped now and then, or the oldest sound held dropped.
- The ramp is applied in pure Python to every frame of the tools' layer, on the event loop: a frame of 20 ms with the voice and the tools' sound costs about 0.19 ms, measured on the development machine, against 0.12 ms for the two layers of ADR-038.
- With loudspeakers in the room, the speaker's microphone may hear the music, and voice detection may then keep it down; the first slice assumes a headset or a close microphone, as #120 says.

## Alternatives considered

- **`pactl load-module module-null-sink`**, the PulseAudio way: a module of the server that outlives the bridge when it is killed, has to be unloaded by its index, and needs a second process to read its monitor.
- **`pw-cli create-node` with `support.null-audio-sink`**: the node belongs to the `pw-cli` process that created it, so a process must stay alive anyway, and one more process still has to read it.
- **The output's sound through the sound card**, played to the speakers and heard again by the microphone: the echo of #35, and no music for the listener on the other side of the call.
- **The tools' sound on the music layer**: the hold music and the user's music would queue one after the other, and stopping would drop both.
- **Ducking decided in turn taking**, with `Duck` and `Unduck` commands: turn taking does not see the acknowledgements and announcements as voice, and the levels move with the frames played, which only the mix knows.
- **Stopping only the layer of the channel that stops**: the conversation stops the voice and the hold music together, the fall of the music following its stop, so the voice layer alone would leave a second of music queued.
