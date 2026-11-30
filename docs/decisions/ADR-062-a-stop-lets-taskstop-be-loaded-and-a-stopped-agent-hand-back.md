# ADR-062 — A stop lets TaskStop be loaded and a stopped agent hand back

**Date**: 2026-11-30
**Status**: proposed, amends [ADR-010](ADR-010-semantic-routing-chooses-the-acknowledgement-and-detects-a-stop.md), [ADR-015](ADR-015-the-main-agent-delegates-in-voice-sessions.md) and [ADR-058](ADR-058-the-users-programs-drive-the-bridge-on-the-session-bus-and-the-bridge-sets-the-priority-of-what-is-heard.md) for the tools left after a stop or a cut; amended by [ADR-063](ADR-063-a-stop-spares-the-tools-of-the-users-applications.md): the tools of the user's accepted applications are let through too

## Context

[ADR-010](ADR-010-semantic-routing-chooses-the-acknowledgement-and-detects-a-stop.md) has `voice-bridge-tool-hook` refuse every tool but `reply` and `TaskStop` while the stop flag exists, and [ADR-015](ADR-015-the-main-agent-delegates-in-voice-sessions.md) checks it first, for every agent. [ADR-058](ADR-058-the-users-programs-drive-the-bridge-on-the-session-bus-and-the-bridge-sets-the-priority-of-what-is-heard.md) hoists the same flag on a cut by a local program, so the same list holds after it.

On 2026-11-30, in the trial of #213, a sentence routed as a stop was followed, in the assistant's record of tool calls, by a `ToolSearch` for `select:TaskStop`, refused with `stop_refusal`, and by two `SubagentHandback` calls of the background agent at work, refused too (#214). `TaskStop` was a deferred tool in that Claude Code session: its schema has to be loaded with `ToolSearch` before it can be called, so the one tool left to stop work could not be reached, and the stopped agent could not say what it had already done, which `stop_refusal` itself asks for. Not checked: whether `TaskStop` was loaded up front when ADR-010 was decided, and whether Claude Code defers it in every configuration or only above some number of tools; it was deferred here, with the MCP servers of the user's tools loaded.

## Decision

- After a stop or a cut, the hook lets through `reply`, `TaskStop`, `ToolSearch` and `SubagentHandback`, one list, `AFTER_A_STOP`, for both. Every other tool is still refused, for every agent.
- `ToolSearch` is let through whatever its query: the hook does not read the tool's input. It only loads schemas and runs nothing; a tool it loads is still refused when called.
- `SubagentHandback` ends an agent's run with its report and runs nothing on the machine.
- The instructions, `stop_refusal`, `cut_while_talking` and `cut_while_silent` name the four tools in every language, and say that `ToolSearch` loads `TaskStop` when it is deferred.

## Consequences

- After a stop, the assistant can load and call `TaskStop` whether Claude Code defers it or not, and a stopped agent hands back what it did instead of being refused until the next message.
- The hook stays blind to tools' input: it decides on the tool's name only, as before.
- A `ToolSearch` after a stop may load the schema of any tool; the call that would use it is refused, so nothing more runs.

## Alternatives considered

- **Let `ToolSearch` through only when its query selects `TaskStop`**: the hook would read `tool_input` and depend on Claude Code's query syntax, `select:` with a comma-separated list or a keyword search, for a tool that runs nothing.
- **Keep `TaskStop` loaded up front**: Claude Code decides which tools it defers, not the bridge.
- **Leave the list as it is and rely on the instructions**: the trial shows the assistant following them and being refused.
