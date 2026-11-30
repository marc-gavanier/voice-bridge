# ADR-068 — A tool runs once, and a launch opens its targets in the running instance

**Date**: 2026-11-30
**Status**: proposed, amends [ADR-051](ADR-051-an-application-on-d-bus-is-described-by-the-files-it-publishes-and-served-by-the-bridge.md) and [ADR-061](ADR-061-a-tool-may-declare-the-command-that-launches-it-and-every-launch-is-told-the-bridges-output.md) for what `launch` does when the tool already runs and when it answers `done`

## Context

#231: with VLC declared as `launch = ["cvlc", "--control", "dbus"]` and already running, a second `launch` with a radio address answered `done` and started a second process. That process could not take `org.mpris.MediaPlayer2.vlc` and took `org.mpris.MediaPlayer2.vlc.instance<pid>`, as the MPRIS specification's Bus Name Policy asks of a second instance. Its sound reached the call, but every command of the tool went to the first process: nothing could pause, lower or stop what was heard.

[ADR-061](ADR-061-a-tool-may-declare-the-command-that-launches-it-and-every-launch-is-told-the-bridges-output.md) starts the program without looking at the bus, and says that what the program does after `setsid` has forked is no longer seen. The launch through a desktop entry of [ADR-051](ADR-051-an-application-on-d-bus-is-described-by-the-files-it-publishes-and-served-by-the-bridge.md) only escapes it with VLC, whose own entry hands the targets to the running instance; an entry that is neither `DBusActivatable` nor single-instance by itself duplicates the same way.

The served tool sends every call to the one name the user declares in `dbus`. Two standard interfaces open targets in a running application: MPRIS's `org.mpris.MediaPlayer2.Player.OpenUri(s)`, one URI, which a player plays at once in place of what it played, and the Desktop Entry specification's `org.freedesktop.Application.Open(as, a{sv})`, a list of URIs and platform data. Both take URIs, not paths.

## Decision

- **One instance per tool, the one the bridge drives.** Before either launch, the service asks the bus whether the tool's declared name has an owner (`org.freedesktop.DBus.NameHasOwner`). The name reaches the service from the tool's `dbus` setting; the sheet does not change, so no tool is asked about again.
- **A name without an owner: the tool is launched as before**, with `PULSE_SINK`.
- **A name with an owner: nothing is started.**
  - With targets, they are opened in the running instance through a standard command of its accepted sheet, and only such a command, so the consent of [ADR-049](ADR-049-each-declared-tool-is-accepted-or-refused-in-the-terminal-before-the-voice-session-opens.md) is unchanged: `OpenUri` for a single target, otherwise `org.freedesktop.Application.Open` with no platform data. A method counts only when its destination is the declared name and its interface, member, signature and lack of return value are the standard's. A path becomes a `file:` URI. The answer says the targets were opened in the running tool.
  - With targets and no such command, or several targets and only `OpenUri`, the call fails and says the tool already runs and that none of its accepted commands opens them.
  - Without targets, the answer says the tool already runs.
- **`done` means the tool can be driven.** After a start, the service waits up to `command_sheets.dbus.timeout` for the declared name to get an owner, listening for `NameOwnerChanged` before asking `NameHasOwner` so that a name taken in between is not missed, and fails otherwise.
- **Stray instances are told, never driven.** Every answer of `launch` names the owners of `<name>.instance…` it found, as running without the bridge driving them.
- Which standard command opens which targets is a pure function of the `serve_tools` domain; the bus is reached through a port, adapted with dbus-fast.

## Consequences

- « Lance VLC sur FIP » twice leaves one VLC, playing FIP, which « mets en pause » reaches.
- A launch now needs the session bus: without it, `launch` fails before starting anything, where it used to start the program blind.
- A program that takes its name later than `command_sheets.dbus.timeout`, or never, is reported as failed although it runs; the user raises the timeout for a slow program.
- A program that exits at once on a bad argument, which ADR-061 reported as started, is now reported as failed, since its name is never taken.
- A tool whose sheet the user accepted without `OpenUri` or `Application.Open` cannot change what it plays through `launch` while it runs; the assistant can still use the tool's other commands, such as `Quit`, then launch again.
- An application meant to run in several instances at once is held to one; a setting per tool could lift this later, if one is needed.
- A stray instance left by an earlier version of the bridge keeps playing until the user ends it; it is named in every answer of `launch` until then.

## Alternatives considered

- **Refusing a launch of a running tool and leaving `OpenUri` to the assistant.** The user asked for one player that changes what it plays; the assistant would have to know which command opens targets, which the bridge can tell from the standard interfaces.
- **Calling `OpenUri` once per target.** Each call replaces what the player plays: only the last target would remain, while the answer would claim them all.
- **Driving the instance names.** A second instance would still play beside the first; the specification gives those names to tools meant to run several times, which the bridge does not drive.
- **Polling `NameHasOwner` after a start.** Listening for `NameOwnerChanged` is the bus's own way of telling a name taken, without a delay to choose.
- **Waiting for the name only after a declared launch.** A desktop entry that is not single-instance duplicates the same way, so both launches go through the same check.
