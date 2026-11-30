# ADR-066 — The bridge runs an order that names a tool from its accepted sheet, recognised with hassil

**Date**: 2026-11-30
**Status**: proposed, builds on [ADR-047](ADR-047-command-sheets-are-mcp-tool-listings-drawn-up-from-machine-readable-sources-only.md) for the sheets, [ADR-048](ADR-048-a-short-word-cuts-what-the-bridge-plays-unless-it-approves.md) for the stop route, [ADR-049](ADR-049-each-declared-tool-is-accepted-or-refused-in-the-terminal-before-the-voice-session-opens.md) for what was accepted and [ADR-051](ADR-051-an-application-on-d-bus-is-described-by-the-files-it-publishes-and-served-by-the-bridge.md) for D-Bus calls

## Context

#130: a short order to a running tool, such as « pause », goes through the assistant, which takes a turn and then calls the tool; 3.65 s and 4.29 s were measured from the end of the voice to the reply (#44). The command sheets of ADR-047 already list, for each accepted tool, what the bridge may run by itself, and `voice-bridge-serve-tool` already runs those commands on the session bus.

The maintainer decided on 2026-11-30:

- No spoken confirmation for an order that cannot be undone: naming the tool and a settled turn are enough.
- « stop <alias> » stops playback, MPRIS `Stop`; « quit <alias> » closes the application, MPRIS `Quit`.
- The basic vocabulary comes from Home Assistant: the templates of `home-assistant-intents`, matched with `hassil`.
- The first version covers D-Bus tools only.
- Success is silent. A failure goes back to the assistant as the speaker's request, with what failed; the bridge says no failure sentence of its own, whether the tool is not running, the order cannot run, or the call fails.
- An order that names a tool wins over the stop route.
- No code proper to one tool, VLC included.

## Decision

- **The D-Bus calls and their executor belong to the control feature.** `calls.py`, the outcome of a call and the `Bus` port move to the feature's `domain`, `SessionBus` and the reading of accepted commands to its `implementation`, so that `serve_tools` and the new ability `recognize_orders` share them; `serve_tools` is unchanged.
- **An order is recognised two ways, from the accepted sheets only.** First the alias then the title of an accepted D-Bus method without arguments, compared as lower-case words without punctuation, with a title in camel case said as words; this needs no table and works for any application. Then a `Grammar` port, whose adapter runs hassil on the sentences of Home Assistant for the language, kept to the intents of the standard tables, and on the language pack's `[orders]`, which take precedence through hassil's `best_metadata_key`. The aliases are the `name` list, each in the context of the Home Assistant domains of the standards its commands follow, so that a media sentence never names a tool that is not a player.
- **The standards are data keyed by interface.** One table per standard D-Bus interface maps an intent to a command of that interface and says whether it can be undone, from the standard alone: for `org.mpris.MediaPlayer2.Player`, `Pause`, `Play`, `PlayPause`, `Next`, `Previous` and the `Volume` set from a percentage can be undone, `Stop` cannot; for `org.mpris.MediaPlayer2`, `Quit` cannot. A command outside every table cannot be undone.
- **Transcription carries the verdict, turn taking decides, the shell runs.** `Transcribed` says whether the words are an order, runnable or not. An order said alone runs once the turn settles, through `RunOrder`, with no acknowledgement, no forward and no hold music; an order with other words in the same turn reaches the assistant with them. An order never cuts the assistant's voice, even when it matches the stop route, and is never forwarded, so the stop flag of ADR-048 is not raised. A failure comes back as `OrderFailed`, which forwards the words with the reason, carried to the assistant as the `order_failed` attribute of the channel message, which the instructions of every language explain.

## Consequences

- An order to a running player costs the end of the turn and one D-Bus call instead of a turn of the assistant.
- `hassil` and `home-assistant-intents` become dependencies, both under Apache-2.0, imported only by the hassil adapter; a protected contract holds it. The intents are taken at a version older than the ten days of `exclude-newer`.
- The Home Assistant intents are named `Hass…`, a word typos does not know.
- Several languages of Home Assistant read « stop <name> » as a pause; the pack's own `stop` sentences win, so the maintainer's meaning holds.
- Not yet done: orders without a name, which need to know which players are running and which played last; the `undoable` setting per tool and per command; reloading the sheets while the bridge runs; the end-to-end test with Navidrome.

## Alternatives considered

- **Running every order at transcription, as ADR-048 cuts.** Set aside for now: an order that cannot be undone must wait for the turn to settle, so that « VLC stop… no, pause » never stops anything; running undoable orders earlier remains possible.
- **A bridge sentence for a failed order.** Set aside by the maintainer: the assistant knows the context and the other tools, so it recovers better than a fixed sentence.
- **Matching titles only, with no grammar.** Set aside: « pause VLC » or « mets VLC en pause » are what people say, and Home Assistant maintains those sentences in every language of the packs.
- **A language model to classify orders.** Set aside, as for the sheets: recognition stays deterministic and local.
