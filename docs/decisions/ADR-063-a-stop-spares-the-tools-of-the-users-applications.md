# ADR-063 — A stop spares the tools of the user's applications

**Date**: 2026-11-30
**Status**: proposed, amends [ADR-010](ADR-010-semantic-routing-chooses-the-acknowledgement-and-detects-a-stop.md) and [ADR-062](ADR-062-a-stop-lets-taskstop-be-loaded-and-a-stopped-agent-hand-back.md) for the tools left after a stop, [ADR-049](ADR-049-each-declared-tool-is-accepted-or-refused-in-the-terminal-before-the-voice-session-opens.md), which kept the tools of accepted servers refused after it, and [ADR-058](ADR-058-the-users-programs-drive-the-bridge-on-the-session-bus-and-the-bridge-sets-the-priority-of-what-is-heard.md) for the tools left after a cut

## Context

[ADR-010](ADR-010-semantic-routing-chooses-the-acknowledgement-and-detects-a-stop.md) routes each sentence by its nearest examples, with MiniLM embeddings, and a sentence routed `stop` hoists the flag that refuses Claude's tools until the next sentence. [ADR-049](ADR-049-each-declared-tool-is-accepted-or-refused-in-the-terminal-before-the-voice-session-opens.md) kept the tools of the accepted servers, `mcp__tool-<alias>`, refused after a stop like any other; [ADR-062](ADR-062-a-stop-lets-taskstop-be-loaded-and-a-stopped-agent-hand-back.md) lets only `reply`, `TaskStop`, `ToolSearch` and `SubagentHandback` through.

On 2026-11-30, in the trial of #213, the speaker asked twice to stop VLC, which the assistant drives through its accepted server (#214). « Arrête VLC », transcribed « Arrête, Velsi. », was routed `stop` at 0.79, and « tu peux l'arrêter c'est bon », said of the video playing, at 0.82, both above the stop threshold of 0.75. Each was acknowledged with « J'arrête tout de suite. », and the tool that would have stopped VLC was refused until the next sentence; VLC was closed only after three more requests.

An embedding carries the topic of a sentence, not the object of its verb: ADR-010 already notes that it cannot see a negation or a quotation. « Tu peux l'arrêter, c'est bon » says nothing of what « l' » stands for, and differs by one pronoun from « Tu peux arrêter s'il te plaît ? », one of the stop's examples, whatever it is said about. Measured on the router's tests of each language, the equivalents take the route their words are closest to: in French, the words as transcribed and « Tu peux l'arrêter, c'est bon. » are stops while « Arrête VLC. » is neutral; in German, « Du kannst es stoppen, ist gut. » is a stop; elsewhere, « Stop VLC. » and its equivalents are neutral, and « You can stop it, that's fine. » and its equivalents are a yes, or a request in Italian. No route holds requests to stop an application, so nothing competes with `stop`.

## Decision

- After a stop, the hook lets through the tools of the accepted servers, every tool `served_by` one of the servers the launcher passes it, for every agent, besides the four tools of ADR-062. The rule names no tool and no application.
- The routes do not change: a sentence asking to stop an application stays a stop when its words are closest to the stop examples, as they are to the router. Its acknowledgement stays the stop's.
- The cut by a local program hoists the same flag, so the tools of the accepted servers stay allowed after a cut too.
- The instructions tell the assistant that when a stop is aimed at one of the user's applications, such as « arrête VLC » or « tu peux l'arrêter » while a video plays, it stops that application with its tool. The instructions, `stop_refusal`, `cut_while_talking` and `cut_while_silent` name these tools by their prefix, `mcp__tool-`, in every language.
- The router's tests of each language hold a request to stop an application by name and one by a pronoun, each with the route it takes today.

## Consequences

- A stop aimed at an application still reaches it: the assistant can call the application's tool, which the user accepted in the terminal before the session.
- A true stop no longer freezes the user's applications: a call to one of their tools still runs after a stop, such as a `Play` the assistant was about to send. The work on the machine, commands, files and agents, is still refused.
- « J'arrête tout de suite. » is still said when only an application is meant, and the background agents at work are still refused their tools until the next sentence, as after any stop.
- Whether a request to stop an application is a stop depends on its words and their transcription: the same request may be a stop in one language and not in another, as the router's tests show.

## Alternatives considered

- **A route for requests aimed at an application**, with examples such as « Arrête VLC », « Tu peux l'arrêter », « Coupe la musique », that wins over `stop` when closer: it would keep the acknowledgement right and the work going, but a real « arrête » said while an application plays may land there, and the hook would then refuse nothing. Two sentences of one trial do not tell how far apart the two routes would be; it waits for measures from the log.
- **Leave stopping an application to the direct orders of #130**, run by the bridge before routing: it does not exist yet, and it would not cover a pronoun such as « l' ».
- **Allow the tools of accepted servers after a stop but not after a cut**: the flag does not say which hoisted it, and the cut of ADR-058 already leaves the sound of the user's tools, which only their player can stop.
