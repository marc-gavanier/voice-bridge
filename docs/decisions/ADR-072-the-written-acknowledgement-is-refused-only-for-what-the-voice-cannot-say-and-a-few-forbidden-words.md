# ADR-072 — The written acknowledgement is refused only for what the voice cannot say and a few forbidden words

**Date**: 2026-12-01
**Status**: accepted, as a trial; amends [ADR-070](ADR-070-claude-code-may-write-the-acknowledgement-and-the-router-stays-its-fallback.md) for the rules that check the written sentence and for the French prompt

## Context

ADR-070 checks the sentence Haiku writes before it is voiced: at most `most_words` words, one sentence, no markup, not the sentence played just before, and none of the language's `forbidden` patterns, which in French refuse a first person other than « je t'écoute » and its like, and an apology.

The trial of the evening of 2026-12-01 counted 85 sentences refused for a forbidden word and 16 refused as too long. Of 20 refusals for « je » read again, 6 were good acknowledgements, for which the router said one of its fixed sentences instead. Haiku also copies the words of the prompt: it wrote « flou », taken from « Si le sens est flou, dis seulement que tu as bien entendu. », and the examples « je regarde », « je m'en occupe », « je vérifie », quoted as what not to say, prime the phrasing of the router's sentences.

The maintainer decided to stop refusing sentences for their content or their length during the trial, and to judge the rules again from what a new trial writes.

## Decision

- **No refusal for the length.** `most_words` and the rule of one sentence are removed: a sentence of any length, or several sentences, is voiced. The setting `acknowledgement.most_words` is refused at start with a message saying it is gone, as the repository does for every removed key.
- **The check keeps what the voice cannot say.** An empty sentence, markup the speech engine would read aloud or a second line, and the sentence played just before are still refused.
- **Fewer French forbidden patterns.** The first person « je » and « j' » with their exceptions, « désolé » and « pardon » leave the list. The rest stays until the maintainer judges it: a « on » or « nous » that commits, a stop or a goodbye, the words about the model, the other assistant, an acknowledgement or a transmission, « en tant que » and « excuse », « tout de suite » and « immédiatement », and « OK ».
- **A softer prompt.** The French prompt asks for a short sentence, about ten words at most in general, instead of one sentence of one to five words; it still tells the model not to promise any action, without quoting examples of one, and no longer tells it what to say when the meaning is unclear.

## Consequences

- More written sentences are voiced, some of them promising an action in the first person or apologising: the events `aican.acknowledgement.chosen` keep each sentence, so the next trial tells which rules to bring back.
- A long sentence takes longer to write and to voice, and more often comes after `wait`, when the router answers instead; the events tell how often.
- A configuration that still sets `most_words` no longer starts; removing the line is enough.
- The language pack and the check are read at start: the change needs a restart of the bridge, not a reload.

## Alternatives considered

- **Widening the exceptions to « je »**: each trial found new good sentences outside them, and the list grows without telling which promise it misses.
- **Raising `most_words`**: keeps a hard cut that refuses a good sentence one word too long, where the prompt alone asks for a short one.
- **Removing every forbidden pattern**: the maintainer asked to keep the others until he judges them from the new trial.
