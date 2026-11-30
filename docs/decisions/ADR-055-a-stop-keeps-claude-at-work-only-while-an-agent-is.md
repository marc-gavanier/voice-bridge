# ADR-055 — A stop keeps Claude at work only while an agent is

**Date**: 2026-11-30
**Status**: accepted, partly supersedes [ADR-014](ADR-014-claude-codes-hooks-tell-when-claude-works.md) for the background tasks that keep Claude at work on a `Stop`

## Context

[ADR-014](ADR-014-claude-codes-hooks-tell-when-claude-works.md) has the activity hook say `busy` on a `Stop` with background tasks, of any type. The main session's `background_tasks` also lists the shells and monitors that subagents start, while the board keeps only the subagents ([ADR-022](ADR-022-the-board-of-agents-heals-and-says-when-it-cannot-be-trusted.md)). A shell left running is then enough to end every turn busy, with no upper bound, while the board is empty.

On 2026-11-18, two subagents left wait loops running, `until ! pgrep -f "mutmut run"`, that could never end: the pattern is in the command line of the `zsh -c` that runs them, so `pgrep` finds its own shell ([#114](https://github.com/marc-gavanier/voice-bridge/issues/114)). From 19:57 the bridge never heard that Claude Code was idle again, and the hold music came back two seconds after every turn, once for ten minutes without stopping. No event was lost: the hooks, the socket and the board all worked.

## Decision

- On a `Stop`, the activity hook says `busy` only when `background_tasks` holds at least one entry of type `subagent`, and `idle` otherwise, still with every task listed, so that the board reconciles as before.
- `UserPromptSubmit` still says `busy`, and `StopFailure` and `SessionEnd` still say `idle`. Scheduled wakeups still do not count.

## Consequences

- The hold music follows the board: after a turn, it plays only while the board can show an agent at work.
- A shell or a monitor left in the background, by a subagent or by the main agent, no longer brings the music. A long build or test run that the main agent starts in the background itself plays no music either; in a voice session the main agent delegates ([ADR-015](ADR-015-the-main-agent-delegates-in-voice-sessions.md)), so this should stay rare.
- A shell that never ends still holds a task in Claude Code; the bridge no longer hears of it, and stopping it is left to Claude with `TaskStop`.

## Alternatives considered

- **Keep counting every task, and stop the music after a delay without news from the hooks**, a `hold_music.longest_without_news`: it bounds the music but still plays it for that delay after each turn, and agents' tool calls reach only the board today, not turn taking, so they would have to come through as events. It stays possible as a safety net on top of this decision.
- **Decide from the board's agents at work rather than from the list**: the board may keep an agent at work whose stop was lost, such as a foreground one, which would bring back music with no end; the list is Claude Code's own registry at the moment of the stop.
- **Count shells and monitors too, but not those a subagent started**: the entries do not say who started a task.
