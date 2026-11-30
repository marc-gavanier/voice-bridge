# ADR-058 — The user's programs drive the bridge on the session bus, and the bridge sets the priority of what is heard

**Date**: 2026-11-30
**Status**: accepted, amended by [ADR-062](ADR-062-a-stop-lets-taskstop-be-loaded-and-a-stopped-agent-hand-back.md): after a cut, `ToolSearch` and `SubagentHandback` run too; amended by [ADR-063](ADR-063-a-stop-spares-the-tools-of-the-users-applications.md): so do the tools of the user's accepted applications; amended by [ADR-065](ADR-065-every-sound-below-the-voice-goes-down-by-its-priority-in-the-mix-and-pauses-at-nothing.md): the low priorities go down by one rule in the mix, below a clip asked

## Context

#124: only the speaker's voice and Claude Code's hooks could act on the bridge. A program of the same user, such as a timer that expires, could neither cut the bridge off nor make it say something; it had to wait for a silence, and the assistant never knew it happened. #126, a call rung by a system timer, depends on it.

The issue left the protocol open: D-Bus on the user's session bus, or JSON-RPC on the Unix socket the hooks already use (`activity.sock`, [ADR-014](ADR-014-claude-codes-hooks-tell-when-claude-works.md)), with a same-user check from the runtime directory's permissions and the peer's credentials. It also left open what the assistant is told, and whether an announcement made while the speaker talks is mixed over their voice or said at the first pause.

The maintainer decided on 2026-11-30:

- D-Bus on the user's session bus, with dbus-fast, already the bridge's D-Bus client ([ADR-047](ADR-047-command-sheets-are-mcp-tool-listings-drawn-up-from-machine-readable-sources-only.md), [ADR-051](ADR-051-an-application-on-d-bus-is-described-by-the-files-it-publishes-and-served-by-the-bridge.md)).
- What the bridge tells the assistant lives in the language packs, with every other sentence of the bridge.
- Three priorities of what is heard, fixed by the bridge from the kind of sound, never by the program that asks, so that no program can declare itself above a voice:

  | Priority | Kinds | When outranked |
  |---|---|---|
  | High | the speaker's voice, the assistant's voice | — |
  | Medium | notifications (a task finished, a timer) | waits for the first pause, and expires after a delay set per kind in the settings |
  | Low | the sound of the user's tools, the hold music | goes down under the voices, then back up, as [ADR-046](ADR-046-the-sound-of-the-users-tools-comes-back-through-an-output-the-bridge-creates-and-goes-down-under-every-voice.md) does |

  A higher priority plays over a lower one; between equals the speaker's voice cuts the assistant's, as before. « Never happens » is a notification that expired before it could pass.
- Starting or stopping a recording, by voice or by this interface, is a tool call, out of scope.

The [D-Bus specification](https://dbus.freedesktop.org/doc/dbus-specification.html#message-protocol-names-bus) asks for a well-known name in reverse domain order of a domain the author controls, with a dash turned into an underscore; for a project on GitHub, the common practice is `io.github.<user>.<Project>`, as Flatpak's [application IDs](https://docs.flatpak.org/en/latest/conventions.html#application-ids) recommend. The session bus's own configuration, `session.conf`, admits only connections authenticated as the user who owns it, with `EXTERNAL`.

## Decision

- **A name and an object of the bridge's own on the session bus.** The `take_orders` ability of the control feature owns `io.github.marc_gavanier.VoiceBridge`, with `DO_NOT_QUEUE`, and answers at `/io/github/marc_gavanier/VoiceBridge`, interface `io.github.marc_gavanier.VoiceBridge`:
  - `Cut()`: cuts everything the bridge plays, as below;
  - `Announce(s sentence, s kind)`: has the bridge say a notification, as below, or fails with `io.github.marc_gavanier.VoiceBridge.Error.UnknownKind`, `.NothingToSay` or `.TooLong` and the reason.

  No signal nor property: nothing in #124 or #126 needs one. A dbus-fast message handler answers the two methods and the introspection, so that the code needs no class; every call on the path is logged with its caller's unique name. A bus out of reach, a name another program owns, such as a second bridge, or a bus that goes away leaves local control off with a warning, never the bridge down. `local_control.adapter = "none"` leaves the bus alone.
- **The description is published.** `interfaces/io.github.marc_gavanier.VoiceBridge.xml` is the introspection XML, with a `tp:docstring` per member, so that a `[[tools]]` entry can link it with `dbus_description` as ADR-051 wants; a test compares it with what the bridge serves. `docs` holds the decisions only, so `interfaces` is a root entry of its own.
- **The bridge, not the program, sets the priority.** A kind is one of the keys of `local_control.notifications`, which gives the seconds a notification may wait for a pause: a `timer` a minute and a `task` ten by default. An unknown kind is refused, and a program cannot pass a priority, a delay nor a layer.
- **A cut is an event of turn taking.** It drops the assistant's voice, what it still had to say, the synthesis under way, the clips and the hold music, and nothing of it comes back: not after a noise, not as what the speaker's words had paused. The speaker's next words are not marked as an interruption, and a cut during the goodbye keeps the session going. It hoists the stop flag of [ADR-010](ADR-010-semantic-routing-chooses-the-acknowledgement-and-detects-a-stop.md), so `voice-bridge-tool-hook` refuses every tool but `reply` and `TaskStop` until the speaker's next words, as after a spoken stop. It is its own command, `CutOff`, so that the log and the telemetry never count it as the speaker cutting in. It leaves the sound of the user's tools, a live layer only its player can stop, and the notifications still waiting, which a program asked to say later.
- **A notification is medium: voiced at once, said at the first pause.** Turn taking holds each notification asked and has it voiced at once, so it is ready when the pause comes. It says it when the agents' announcement would be said ([ADR-019](ADR-019-the-bridge-announces-only-two-or-more-tasks-at-work.md)): once nobody speaks, the speaker's words have gone, and the assistant has nothing left to say, so it never plays over a voice and follows the end of a reply or the acknowledgement of the speaker's words. The hold music stops for it and comes back after it. It plays as a clip of [ADR-048](ADR-048-a-short-word-cuts-what-the-bridge-plays-unless-it-approves.md): a reply that arrives meanwhile plays after it, and only the speaker's words cut it, never their voice alone, which its own echo would be without headphones. One that finds no pause within the delay of its kind, or whose voice fails, is never said. Notifications are said in the order they were asked; a sentence is at most 300 characters once its spaces are joined.
- **The assistant is told, from fixed sentences only.** The assistant port gains `tell`, a channel notification that is not the speaker's words, so it neither lowers the stop flag nor counts as words forwarded. `local_control` in each language pack holds four sentences: a cut while the assistant talked, so that it knows the user missed the end of its reply, a cut while the bridge was silent, a notification said, and one never said, the last two naming its kind. After a cut the assistant is asked to stop the work in progress and wait, without speaking, for the user's next message; after a notification said, not to repeat it; after one never said, to tell the user at the next suitable moment that one of that kind came. The program's sentence never reaches the assistant.

## Consequences

- Any program of the user drives the bridge with tools already installed: `busctl --user call io.github.marc_gavanier.VoiceBridge /io/github/marc_gavanier/VoiceBridge io.github.marc_gavanier.VoiceBridge Announce ss "Le thé est prêt." timer`, or `gdbus`, from a systemd timer's `ExecStart`, a hook or a script; no client of the bridge is needed.
- Another user's programs cannot reach the session bus, so they cannot reach the bridge; the bridge adds no check of its own.
- A notification asked while the speaker talks waits for the end of their words and for the acknowledgement; while the assistant gives a long reply, for its last sentence. A long exchange may make it expire: the assistant is then told the kind, so it can say that something came.
- Telling the assistant starts a turn of Claude Code: its `UserPromptSubmit` hook reports it busy, so the hold music may come after `hold_music.delay` while it reads the message, as after the speaker's words.
- The tool hook's refusal after a cut says that the speaker asked to stop: the flag does not say who hoisted it.
- A notification voiced at once costs one more synthesis while the assistant may be speaking; Voxtral serves them one after the other.
- Reloading the settings from D-Bus is left to #88, which brings a reload on SIGHUP and `voice-bridge-reload`; a `Reload` method could later do the same.

## Alternatives considered

- **JSON-RPC on the activity socket.** It needs its own framing and client, a same-user check from the peer's credentials, and a format no tool of the system speaks; the socket also carries the hooks' events, in their own format.
- **A client command of the bridge**, `voice-bridge-control`, as the issue first proposed: `busctl` and `gdbus` already call any method of the session bus.
- **dbus-fast's `ServiceInterface`.** It needs a class, and its signatures as annotations Ruff and basedpyright read as unknown names or imports needed only for typing; a message handler answers the same two methods.
- **Mixing a notification over the speaker's voice**, as the issue asked about: a voice of lower priority would cover a higher one, which the priorities forbid.
- **Synthesizing the notification when the pause comes**, as a sentence of a reply: it would arrive a synthesis later, past the second the real trial of #124 allows, and the speaker's voice alone would cut it on its own echo.
- **Letting the program choose the priority or the delay**: any program could then put itself above a voice.
- **A cut dropping the notifications still waiting**: a timer that cuts, then announces, would lose nothing either way, but a cut asked for silence now would also lose a task's notification asked earlier.
- **The `org.freedesktop.Notifications` interface**: it shows a notification on the desktop, has no notion of a pause or of a voice, and the bridge would compete with the desktop's notification server for its name.
