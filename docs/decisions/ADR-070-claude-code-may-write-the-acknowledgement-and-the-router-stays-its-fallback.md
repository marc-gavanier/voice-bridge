# ADR-070 — Claude Code may write the acknowledgement, and the router stays its fallback

**Date**: 2026-11-30
**Status**: accepted, as a trial; leaves [ADR-010](ADR-010-semantic-routing-chooses-the-acknowledgement-and-detects-a-stop.md) and [ADR-026](ADR-026-words-the-acknowledgement-answers-bring-no-hold-music.md) as they are: the router still detects a stop, chooses the hold music and stays the default; amended by [ADR-072](ADR-072-the-written-acknowledgement-is-refused-only-for-what-the-voice-cannot-say-and-a-few-forbidden-words.md): no refusal for the length or for several sentences, fewer French forbidden patterns and a softer prompt

## Context

The acknowledgement is drawn from the sentences of the route the router understood ([ADR-010](ADR-010-semantic-routing-chooses-the-acknowledgement-and-detects-a-stop.md), [ADR-025](ADR-025-the-acknowledgements-follow-a-reviewed-set-of-principles.md), [ADR-032](ADR-032-a-question-no-route-understands-gets-a-neutral-acknowledgement-of-its-own.md)). It is instant and reviewed, but a third of real sentences got another kind than a person would pick, and a long question falls back on a neutral sentence that says little. ADR-010 set Haiku aside as a classifier for its round trip and its cost before an acknowledgement due within half a second.

The maintainer asked to try a sentence written by Haiku, paid by the Claude subscription only: no API key, no paid credit, the `claude` program unchanged, and no token read or kept by the bridge. Measured on 2026-11-30 on 17 of the speaker's sentences, with a French prompt asking for one to five words:

| How Claude Code runs | First word, median | Slowest |
|---|---|---|
| `claude -p` started for each sentence | 1.5 to 2.6 s | 4.1 s |
| One process kept open, `--input-format stream-json`, 34 turns | 0.66 s | 2.8 s, its first turn |
| Sessions replaced every 5 turns, started cold | 1.7 s | 8.7 s, a first turn |
| Sessions warmed by a first message before use, 16 turns | 0.79 s | 1.75 s |

The sentence ends 0.2 s after its first word; voicing it with Voxtral takes 0.3 to 0.9 s more. Thinking stayed at zero tokens with `alwaysThinkingEnabled` off and the effort at `low`. The first message of a session, `system` `init`, tells how it is paid: `apiKeySource` is `none` for a subscription.

The sentences were often good, « Oui, je t'entends bien. », « Parfait, je te suis. », but many broke the principles of ADR-025: they promised an action, « Je m'en occupe tout de suite. », « Bien reçu, je regarde ça. », « On part sur le 44 ! »; announced a stop, « D'accord, j'arrête. »; spoke of the model's role, « Je n'ai fait qu'accuser réception »; or held two sentences.

## Decision

- **A second adapter behind the acknowledgement port.** The `[acknowledgement]` section names it: `router`, the default and the only one before, or `claude_code`. The conversation's `Acknowledgement` port becomes asynchronous, so that the words may wait for a sentence; the router's adapter answers at once as before.
- **Claude Code through the subscription only.** The adapter runs `claude --print --input-format stream-json --output-format stream-json --verbose` with `--model` and `--effort` from the settings, `haiku` and `low` by default, the language's prompt as `--system-prompt`, `--tools ""`, `--strict-mcp-config` without any server, `--settings` turning off every hook and thinking, `--setting-sources project` in an empty temporary folder, `--disable-slash-commands` and `--no-session-persistence`. Its environment keeps only `HOME`, `PATH`, `USER`, `LOGNAME`, `LANG`, `LC_ALL`, `XDG_CONFIG_HOME`, `XDG_RUNTIME_DIR` and `CLAUDE_CONFIG_DIR`, so no `ANTHROPIC_API_KEY` nor token reaches it. A session whose `init` names another `apiKeySource` than `none`, or answers before it, is refused and closed. Claude Code keeps its own login; the bridge never reads it.
- **Warm sessions, replaced.** A spare session is always started and warmed by a first message, the language's `warm_up`, then waits. A session writes `turns` sentences, 5 by default, and is then closed and replaced by the spare, so that what it wrote before weighs little; a session that fails, breaks or takes more than `timeout` is replaced at once. Without a warm session, no sentence is asked. A session that cannot start is tried again after `retry`.
- **Asked from the first piece transcribed.** As soon as a piece of what the speaker said is transcribed, neither noise nor an order, its words are sent; the sentence is checked, then voiced. When the words are forwarded, the same words find it written or on its way; words joined from several pieces are asked afresh, and the pieces' sentences are forgotten. The words wait at most `wait` seconds, 0.6 by default, then the router's sentence is played. The words reach Claude that much later at most, since they carry the acknowledgement.
- **The domain checks the sentence.** A pure function keeps one sentence of at most `most_words` words, 6 by default, quotes and spaces around removed, and refuses an empty one, several sentences, markup or a second line, the sentence played just before, and any match of the language's `forbidden` patterns, read case-insensitively: in French, a first person that is not « je t'écoute », « je t'entends », « je te suis » and their like, a « on » that commits, a stop or a goodbye, words about the model, the other assistant or an apology, « tout de suite » and « OK ». Its rules are Gherkin scenarios, with Hypothesis properties. A refused sentence is logged with the rule it broke.
- **The router stays master.** The words of the routes listed in `routed`, `stop` and `end` by default, always get the router's sentence and are never sent. Whether words ask to stop, bring hold music or approve is still decided from the router's meaning and the language's approvals, never from the written sentence. The sentence played becomes the router's last one, so the router does not repeat it.
- **Only French writes.** The prompt, the warm-up and the forbidden patterns sit in the `[phrasing]` table of the language file; only French has one, and another language keeps the router with a warning.
- **Told by telemetry.** Each acknowledgement chosen through this adapter is an event `aican.acknowledgement.chosen` with its source, `phrased` or `routed`, the reason the router gave it, and how long the words waited, the model wrote and the voice took.
- **Reloaded at once.** `[acknowledgement]` is applied by a reload: a change ends the running sessions and starts new ones, and the router answers until they are warm. The adapter needs no rebuild between turns: the next words forwarded take it.

## Consequences

- With the settings unset, nothing changes but the port's signature.
- In the measured case the sentence is ready within the settle of 1.2 s after the end of the voice; with Smart Turn, or a sentence said in pieces, it is more often late, and the words wait up to `wait` before the router answers.
- Every piece of speech transcribed and every session started costs a request on the subscription: the spare's warm-up, one per `turns` sentences, and the pieces whose sentence is never played. When the subscription's limit is reached, Claude Code answers with an error, the router answers, and the session is replaced.
- Two Claude Code processes stay in memory while the adapter is chosen.
- The French rules pass 27 of the 101 sentences the trial's prompt wrote: 50 forbidden, 18 too long, 6 of several sentences. The prompt now names what it must not write, which is untried, so the router may still say most acknowledgements. The events tell how often each rule refuses, to tune the prompt and the patterns.
- A sentence can still misread the words: the model sees only the transcription, as the router does.
- Claude Code's own flags and the `init` message are not a stable interface: a change in a release may make every session refused, which falls back on the router and is logged.

## Alternatives considered

- **`claude -p` for each sentence**: 1.5 to 2.6 s to the first word, measured, too late for an acknowledgement.
- **The Claude API with a key**: faster to start, but paid apart from the subscription, which the maintainer ruled out.
- **The Agent SDK**: it drives the same `claude` program through the same stream-json, with a dependency more.
- **A small local model**: measured the same day with llama.cpp on the CPU, Qwen 3.5 0.8B wrote a sentence in 0.37 s in median and Gemma 4 E2B in 0.9 s; the quality of their French was not judged, and either can come later behind the same port.
- **Trusting the prompt alone**: the trial's sentences broke it often enough that a check in the domain is needed.
- **Letting the written sentence decide the stop or the hold music**: the router's meaning is instant and reviewed, and a stop must not depend on a model's round trip.
- **Asking for the joined words only, at the forward**: simpler, but the round trip would then start after the settle, always late.
