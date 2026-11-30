# ADR-049 — Each declared tool is accepted or refused in the terminal before the voice session opens

**Date**: 2026-11-29
**Status**: proposed, amends [ADR-015](ADR-015-the-main-agent-delegates-in-voice-sessions.md) for the tools of accepted servers and [ADR-047](ADR-047-command-sheets-are-mcp-tool-listings-drawn-up-from-machine-readable-sources-only.md) for when a sheet is drawn up; amended by [ADR-063](ADR-063-a-stop-spares-the-tools-of-the-users-applications.md): the tools of accepted servers are no longer refused after a stop

## Context

#125 wants the assistant to use the user's own tools by voice without being told they exist, and without ever answering that it is not allowed to: the tool hook of [ADR-015](ADR-015-the-main-agent-delegates-in-voice-sessions.md) refuses the main agent every tool outside its list, and a permission prompt cannot be answered without a screen. It decides that authorizing is a step of its own, behind a port, run in the terminal before the voice session opens and never by voice; that one validation per tool authorizes it for the assistant and leads to its command sheet; that a choice is kept in a state file next to the sheets; that an accepted tool is asked about again only when a new version brings new commands or changes the parameters of one, found by comparing sheets with no language model; and that a tool removed from the list loses its files and its access.

[ADR-047](ADR-047-command-sheets-are-mcp-tool-listings-drawn-up-from-machine-readable-sources-only.md) draws up a sheet by running the tool's description protocol, and `voice-bridge-sheets` ran it on every declared tool. A sheet drawn up before the user's consent would run a program the user may refuse.

Claude Code, checked on 2026-11-29 in [Configure permissions](https://code.claude.com/docs/en/permissions) and [Settings](https://code.claude.com/docs/en/settings): an allow rule `mcp__<server>` matches every tool of one server; `Bash(<command>)` and `Bash(<command> *)` match a command alone and with its arguments; `permissions.allow` lists merge across scopes, the file given to `--settings` included; `--mcp-config` adds servers for one session; a `PreToolUse` hook that refuses wins over an allow rule.

## Decision

- **A new ability, `authorize_tools`, in the `control` feature.** Its domain decides, as pure functions, the step of each declared tool from its choice and the fingerprint of its program: `ask` when it has no choice or was accepted as declared another way, `refused`, `recheck` when the program of an accepted tool changed, `keep` otherwise; which tools were forgotten; which commands of a new sheet need asking, those whose name and parameters are not among the ones accepted; and which tools are reachable, the accepted ones as they were declared. `Tool` moves to the feature's `domain`, shared by both abilities.
- **Ports.** `Consent` asks a question and answers accepted, refused or nothing; `Sheets` draws up a draft sheet without writing it, kept only once consent is given, and removes one; `Ledger` loads and saves the choices; `Programs` gives a program's fingerprint. The shell sets out `settle` for the start, `reconsider` for one tool, and `recheck` for drawing up again the sheet of an accepted tool.
- **Nothing is run before consent.** A tool never chosen is asked about with its declaration alone; its sheet is drawn up only once it is accepted. A refused tool, or one left unanswered, is never run and keeps no sheet.
- **A new version is found without running it.** The fingerprint is the SHA-256 of the program the `command` and the `mcp` command name, after their links, read and never run. When it changed, the accepted tool's sheet is drawn up again under the acceptance already given, compared with the commands the state file attests, and kept with no question when nothing is new or changed; otherwise the new or changed commands are asked about, and a refusal refuses the tool. A command that disappears asks nothing.
- **A choice that no longer holds is withdrawn.** An acceptance holds for the declaration accepted: a tool declared another way is asked about again and is out of reach until then. Left unanswered at start, a tool stays out of reach; reconsidered and left unanswered, it keeps its previous choice. A refusal is kept by alias.
- **First adapter: questions in the terminal.** `TerminalConsent` writes each question on the standard error and reads `y`, `yes`, `n` or `no` in any case, asking again for anything else; the end of the input leaves the tool unanswered.
- **The state file.** `authorizations.state.json` in `command_sheets.directory`, a name no alias can take since aliases hold no dot, written atomically. For each tool: the decision, the declaration, the fingerprint and the commands accepted with their parameters, as plain JSON. It attests the commands accepted, so a sheet drawn up again never replaces what was consented to.
- **Two commands.** `voice-bridge-authorize` settles every declared tool and is the launcher's first step; with `--alias`, it asks about the named tools again, whatever was chosen, which is how a refusal is undone or an acceptance withdrawn. `voice-bridge-sheets` now draws up again only the sheets of accepted tools, through `recheck`, and never runs a tool that is not accepted.
- **For Claude Code, everything is generated per session, in the repository.** `voice-bridge-claude-settings` reads the reachable tools from the state file: the MCP server of each becomes `tool-<alias>`, letters and digits between dashes, so that no alias takes the name of the bridge's own `voice` server or of a server of the user's own settings; `--mcp-servers` prints them for the launcher, which adds them to the session's `--mcp-config`; the settings it prints allow `mcp__tool-<alias>` and, for a `command` made only of safe characters, `Bash(<command>)` and `Bash(<command> *)`; and the tool hook gets `--server tool-<alias>` for each, so the main agent uses an accepted server directly instead of delegating. Two aliases that give the same server name stop the launch with both names.

## Consequences

- A voice session reaches the accepted tools with no prompt and no refusal from the hook, and nothing is written to the user's own Claude Code settings.
- Recheck runs the new version of an accepted tool before asking: its description protocol, under the rules of ADR-047, on the strength of the earlier acceptance. Asking first would mean asking with nothing to compare.
- A fingerprint sees a new version only when the program's own file changes. A console script whose package was upgraded, a server started through `uvx`, `npx` or an interpreter keeps its fingerprint: `voice-bridge-sheets` draws up its sheet again on request. An application known only by its D-Bus name has no fingerprint.
- An MCP server is accepted whole: a new version exposes its new tools to the assistant at once, until a recheck asks about them.
- A tool with only a `command` is allowed to Claude's agents through `Bash`, but nothing tells the assistant it exists; a tool with only a `dbus` name is not reachable by the assistant until the gateway of #129.
- After a stop, the hook still refuses the tools of accepted servers, like every tool but `reply` and `TaskStop`.
- The questions are in English, as the commands' output is; the voice packs are not used in the terminal.

## Alternatives considered

- **Writing the allow rules to `~/.claude/settings.json`.** They would apply to every session of the user, outside the bridge, and editing the user's settings is not the bridge's to do; the file given to `--settings` lasts one session.
- **Asking by voice.** #125 forbids it: a consent heard and transcribed in the street is not reliable.
- **Running every accepted tool at every start to compare its sheet.** It would run programs at each launch for nothing; #125 has the start compare only the state file with the list, and a fingerprint costs one read.
- **Keeping the accepted commands only in the sheet.** `voice-bridge-sheets` could overwrite it with new commands that were never accepted.
- **The alias itself as the server name.** An alias `voice` would replace the bridge's channel, and spaces or accents would leave Claude Code to rename the server, out of step with the allow rules.
- **`--allowedTools` on the launcher's command line.** The same rules, but built in shell rather than in tested Python, next to the settings the bridge already generates.
