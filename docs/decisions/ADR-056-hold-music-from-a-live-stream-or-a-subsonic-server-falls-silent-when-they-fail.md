# ADR-056 — Hold music from a live stream or a Subsonic server falls silent when they fail

**Date**: 2026-11-30
**Status**: accepted, details the audio sources of [ADR-035](ADR-035-every-brick-of-the-voice-chain-is-swappable-behind-a-port.md) for the hold music, amends [ADR-054](ADR-054-the-domain-is-pure-and-tools-hold-it.md) for a hold music that cannot be read at start; amended by [ADR-065](ADR-065-every-sound-below-the-voice-goes-down-by-its-priority-in-the-mix-and-pauses-at-nothing.md): the hold music reads only as far as its layer plays

## Context

#75 asks for the hold music to come from a folder, an internet radio or Marc's Navidrome library, rather than from one file. #87 put a source port in the speaking feature's domain, shared by `play` and the hold music, with a file and a folder as its first adapters, chosen with `[hold_music.source]` and its `adapter` key as ADR-035's settings by port say. Two things were still missing:

- The hold music decoded its source whole at startup and looped it in memory, about 23 MB for a four-minute track. A folder only ever gave the one track drawn at start, and a radio or a library cannot be decoded whole at all.
- No adapter reached the network. Icecast and Shoutcast serve a radio as a plain HTTP stream, which FFmpeg opens like a file. Navidrome implements the [Subsonic API](https://www.subsonic.org/pages/api.jsp), version 1.16.1 with [OpenSubsonic](https://opensubsonic.netlify.app/) extensions: `getRandomSongs` gives a batch of random songs, with optional `genre`, `fromYear`, `toYear` and `musicFolderId` filters, and `stream` gives a song's audio, transcoded on request with `format` and `maxBitRate`. Its token authentication sends `u`, a salt `s` and `t`, the MD5 of the password followed by the salt, with `v`, `c` and `f=json`.

A network source fails in ways a file does not: a server out of reach, one that accepts and never answers, an HTTP error, a wrong password, a stream that drops. None of these may end a conversation.

Checked on 2026-11-30:

- [py-opensonic](https://github.com/khers/py-opensonic), the maintained Python client of the OpenSubsonic API, is GPL-3.0 only and built on aiohttp. The bridge is MIT and speaks HTTP through httpx. py-sonic, the client it was forked from, is GPL too and no longer follows OpenSubsonic.
- OpenSubsonic's [API key extension](https://opensubsonic.netlify.app/docs/extensions/apikeyauth) would spare the password, but [Navidrome's page on the API](https://www.navidrome.org/docs/developers/subsonic-api) does not say it supports it, and every Subsonic server supports the token.

## Decision

- **The hold music decodes as it plays.** It pulls frames from its audio source in a worker thread, a little ahead so that the fade out has music to fall over, and picks the next audio when one ends: a file loops, a folder goes through its shuffled passes. Between holds it keeps the audio and its position: a hold is a pause, not a restart.
- **A live audio is opened again at each hold.** `Audio` says whether it is live. A live audio, and what was decoded ahead of it, is dropped when the hold fades out, and the next hold picks it again, rather than holding a connection open or reading it only to throw it away.
- **A failure leaves the rest of the hold silent.** A source that refuses or cannot be read, or an audio that fails or ends before giving any sound, ends the music of that hold, logged as `hold music silent` with the reason; the next hold tries again. An audio cut after its first sound gives way to the next one, which is how a dropped radio is opened again within the hold. Every failure of FFmpeg, network ones included, ends the frames with an `AudioUnreadable` value, and a Subsonic server that cannot be asked gives an `AudioRefused`, the values of [ADR-054](ADR-054-the-domain-is-pure-and-tools-hold-it.md). Since nothing is decoded at start any more, a source that cannot be read no longer stops the bridge at start, as ADR-054 still had it through the entry point's `HoldMusicError`: it is found, and logged, at the first hold.
- **A stream is an adapter of the source port.** `AudioStream` decodes an HTTP or HTTPS address with FFmpeg through PyAV, live, chosen with `adapter = "stream"` and `[hold_music.source.stream]`. Its decoder bounds the opening and each read with PyAV's `timeout`, 10 s by default, and asks FFmpeg's HTTP protocol to reconnect a live stream that drops, with `reconnect`, `reconnect_streamed` and `reconnect_delay_max` set to the same timeout. It is named in the log by its host and path only.
- **A Subsonic server is an adapter of the source port.** `SubsonicLibrary` asks `getRandomSongs` for a batch, with the filters set, plays its songs in turn and asks for another batch when it runs out; each song is decoded from `stream`, not live, so a hold picks it up where the last one stopped. Chosen with `adapter = "subsonic"` and `[hold_music.source.subsonic]`.
- **httpx, not a client library**, for the two endpoints, as for the speech server. The pure part, signing a request from a given salt, building the filters and reading the answer into songs or a refusal returned as a value, is in the speaking feature's domain.
- **The token, never the password, and a salt for each request.** The salt is 16 random hexadecimal digits from `secrets`. The address of a stream carries the token, so it is kept out of every reason the decoder gives, and a song is logged by its artist and title.
- **The password comes from the environment.** It is a `SecretStr` that no setting shows, and like the Mumble password it is not required in `config.toml`: `VOICE_BRIDGE_HOLD_MUSIC__SOURCE__SUBSONIC__PASSWORD`, merged with the rest of the section read from the file, which the README advises through the launcher's environment file.
- **Spotify is set aside.** Its Web API controls playback but gives no audio, its Web Playback SDK plays only in a browser behind DRM, and its terms forbid recording or re-streaming its content.

## Consequences

- The memory of the hold music no longer grows with the length of a track, and a folder plays every one of its tracks.
- The first chunk of a stream or a song waits for its connection: a radio starts as late as its server answers, up to the timeout. Opening the source during `hold_music.delay`, as #75 suggests, is not done yet.
- Without music, a hold whose source is down stays silent rather than playing a default file, as #75 first proposed: `hold_music.file` no longer exists since the settings by port, and a fallback source would be a second source to configure.
- A song from Navidrome resumed after a long pause reads from a connection the server may have closed; it then fails after its first sound, and the next song plays.
- Loudness differs from one song to the next: ReplayGain tags, and OpenSubsonic's `replayGain` field, are not read yet, and `volume` applies to every source alike.
- The password reaches the bridge's process environment, readable by the user's own processes, as the Mumble password already does.
- The tests serve a WAV file from a local HTTP server, leave a socket unanswered and fake the Subsonic server with httpx's `MockTransport`, so they need no network.

## Alternatives considered

- **py-opensonic as the Subsonic client**: its GPL-3.0 licence does not fit an MIT package, and it would bring aiohttp beside httpx for two endpoints.
- **The OpenSubsonic API key instead of the password**: it spares the password, but Navidrome's support for it is not documented, and the token works with every Subsonic server. It can become a second way to authenticate once a server shows it in `getOpenSubsonicExtensions`.
- **A password file**, such as a systemd credential: a standard alternative, but the bridge is started by the launcher from Claude Code, not by systemd, and the environment variable already keeps the password out of `config.toml`, as for Mumble.
- **Retrying a failed source within the hold, with a backoff**: a source that fails at once would be asked again and again for the length of a hold. FFmpeg's reconnection covers a stream that drops, and the next hold tries again.
- **Fetching the stream with httpx and handing PyAV a file object**: it would keep the token out of FFmpeg entirely, at the cost of a reader of our own between httpx and PyAV; FFmpeg's HTTP protocol, its reconnection and its timeouts are the standard way, and the token is kept out of the log instead.
- **Keeping a radio's connection open between holds**: the radio goes on without the listener, so resuming means either a stalled stream or audio read and thrown away.
