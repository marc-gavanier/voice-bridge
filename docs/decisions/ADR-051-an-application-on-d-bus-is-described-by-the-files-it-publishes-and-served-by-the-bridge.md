# ADR-051 — An application on D-Bus is described by the files it publishes and served by the bridge

**Date**: 2026-11-30
**Status**: accepted, amends [ADR-047](ADR-047-command-sheets-are-mcp-tool-listings-drawn-up-from-machine-readable-sources-only.md) for the sources of a D-Bus tool's sheet and adds `desktop-launch` to its family of actions

## Context

#129 wants the assistant to drive the applications that publish their actions on D-Bus, VLC through MPRIS first, without knowing D-Bus, and with the consent and security of an MCP server accepted under [ADR-049](ADR-049-each-declared-tool-is-accepted-or-refused-in-the-terminal-before-the-voice-session-opens.md). [ADR-047](ADR-047-command-sheets-are-mcp-tool-listings-drawn-up-from-machine-readable-sources-only.md) drew up a D-Bus sheet by introspecting the running application: an application that is not running gets no sheet, the sheet changes with the version and the state of what runs, and a sheet drawn up later would mean starting the application to find out what it offers.

The interfaces of such an application are often published as files: the MPRIS specification keeps the introspection XML of `org.mpris.MediaPlayer2` and `org.mpris.MediaPlayer2.Player` in its repository, with a `tp:docstring` for each member. Checked on 2026-11-30 at commit `84d2ccffdf`: dbus-fast's `Node.parse` reads both files, 41 commands come out of them, and their node names, `/Media_Player` and `/Player_Interface`, are not the object path, which the specification gives only in its text, `/org/mpris/MediaPlayer2`. The `DesktopEntry` property of MPRIS names the desktop entry, but it can only be read from a running application.

`gio launch <file.desktop> <arguments>`, checked on GLib 2.84: it refuses an unknown leading-dash argument as an option of its own, turns `--` into a stray file argument, passes every argument through `g_file_new_for_commandline_arg`, and returns at once once the application is started.

## Decision

- **Declared description links.** A `[[tools]]` entry takes `dbus_description`, a flat list of https links or local paths, and `dbus_path`, the object they describe, required with it. When the links are given, the bridge never introspects the application for that tool; live introspection stays only for a D-Bus tool with no description. A link is read at most 1 MiB, and a redirection that leaves https is refused.
- **A desktop entry, named explicitly.** `desktop = "<id>"` names `<id>.desktop` in the `applications` folder of the XDG data directories. A small pure parser reads only the keys needed of its `[Desktop Entry]` group, `Type`, `Hidden`, `Name`, `Comment`, `Exec` and `TryExec`, with the escapes, the quoting and the field codes of the Desktop Entry specification. It gives one `launch` command, which takes addresses for `%u` and `%U`, files for `%f` and `%F`, one or several, and nothing otherwise; an entry that is hidden, not an application, or whose `TryExec` program is not installed gives none.
- **Nothing is started to discover anything, and the sheet never changes while the bridge runs.** The links and the entry are read at each start, when the tools are checked, and their digests join the fingerprint of ADR-049: a change is compared as a new version of a program is, new or changed commands are asked about again in the terminal, removed ones are not. A link that cannot be read keeps the accepted sheet, says so, and never withdraws the tool. No digest is declared next to a link: pinning a commit in the link is how a description is frozen.
- **A service per accepted tool.** `voice-bridge-serve-tool --alias <alias>`, a new entry point, serves over stdio, with the MCP SDK's low-level `Server`, the commands of the tool's stored sheet whose name and parameters the state file attests, and only the actions it runs itself: `dbus-method`, `dbus-property` and `desktop-launch`; a tool refused, never chosen, declared another way or without a sheet exposes nothing. `voice-bridge-claude-settings --mcp-servers` gives each accepted tool with a `dbus` name and no `mcp` server this service as `tool-<alias>`, so the allow rule and the tool hook of #125 cover it unchanged.
- **D-Bus calls through a static proxy.** A call goes through dbus-fast's `MessageBus.get_proxy_object`, with an introspection `Node` built from the action the sheet keeps, its signature and what it returns, never from introspecting the application, and with `NO_AUTO_START`, so that no call starts an application through D-Bus activation. Each JSON value is checked against its D-Bus type before anything is sent, since a message the bus refuses, such as an invalid object path, makes the daemon drop the connection; a variant takes a boolean, a number or a text.
- **The launch through gio, checked first.** `launch` runs `gio launch <entry> <targets>`, without a shell, its standard output kept off the MCP stream and in a session of its own, after a pure domain check that each target is an absolute path or an absolute URI with its scheme, which no target starting with a dash can be; anything else is refused before gio runs, and `--` is never passed.
- **A closed family of actions, one more kind.** `desktop-launch`, with the entry's path and what it takes, joins ADR-047's family. Writing and reading an action now sit in the feature's domain, so the sheet and the service share them, and a document of another kind, or whose fields lack their types, is no action and never runs.

## Consequences

- VLC gets a sheet with no VLC running and no network access but GitLab's at start, the same on every machine for the same commit of the specification, each command described in the words of the specification.
- An application whose interfaces publish no file keeps live introspection, and its sheet still needs it running.
- The service runs only what the user accepted, as it was declared: a description that changes adds nothing to what the assistant may call until it is accepted again in the terminal.
- Reading the docstrings parses the XML with ElementTree, which Ruff's S314 flags; the file is linked by the user, at most 1 MiB, and expat refuses entity expansion attacks since 2.4.1, as dbus-fast's own parsing of the same text already relied on.
- `gio` from GLib becomes a runtime requirement of the launch; without it, `launch` answers why.
- The fingerprint of a described tool needs its links read at every start; an unreachable link costs the timeout of `command_sheets.dbus.timeout` before the start goes on.

## Alternatives considered

- **Live introspection at start.** It needs the application running, and the sheet would follow its version and state.
- **Launching the application at start to introspect it.** #129 forbids starting anything to find out what it offers, and it would start a player, and its sound, at every launch of the bridge.
- **A hard-coded MPRIS specification.** It would hold one standard inside the bridge, out of step with the published one; a link to the published files works for any standard.
- **[mcdbus](https://pypi.org/project/mcdbus/).** MIT, one author, it discovers the bus at runtime and lets calls through on the session bus without confirmation, the full access #129 rules out.
- **subpop/mcp_dbus and rmcp-mpris.** The first exposes the bus generically to an MCP client, the second MPRIS only, in Rust; neither reads declared descriptions nor fits the consent of ADR-049.
- **PyGObject and Gio for the calls and the launch.** It binds GLib and wants its main loop beside anyio; dbus-fast is already the D-Bus client of ADR-047, and `gio launch` gives the launch of a desktop entry without the binding.
- **pyxdg for the desktop entry.** No release since 2022; the few keys needed are read by a parser of ours, property-tested against the specification's quoting.
- **A `Bash(vlc *)` rule.** It would give VLC any argument, Lua scripts and `--sout` writes to any file included.
- **FastMCP's OpenAPI support.** Kept in mind for the OpenAPI way of #130, out of scope here.
