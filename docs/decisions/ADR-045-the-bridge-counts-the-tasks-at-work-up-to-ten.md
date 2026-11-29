# ADR-045 — The bridge counts the tasks at work up to ten

**Date**: 2026-11-29
**Status**: accepted, partly supersedes [ADR-019](ADR-019-the-bridge-announces-only-two-or-more-tasks-at-work.md) for the sentences

## Context

[ADR-019](ADR-019-the-bridge-announces-only-two-or-more-tasks-at-work.md) gives each language one sentence for two to five tasks in progress and one for more than five, such as « Plus de cinq tâches en cours. ». Voice sessions now often hand out more than five tasks at once, and from six on the speaker hears the same sentence each time the count changes: going from six to nine, or from eight to seven, says nothing new, and the speaker cannot tell how much is left. Marc asked to hear the exact count up to ten.

## Decision

- Each language's `announcements` table has one sentence for each count from two to ten tasks in progress, and one for more than ten, such as « Dix tâches en cours. » and « Plus de dix tâches en cours. ».
- The wording domain is unchanged: it picks the sentence of the count from the list, and the sentence for more when the count goes past the list.

## Consequences

- From six to ten tasks, the speaker hears the exact count each time it changes, going up or down.
- Beyond ten, the same sentence comes back at each change, as beyond five before.
- Each language has five more sentences to voice at startup, cached by text on disk as before; « Plus de cinq tâches en cours. » and its translations are no longer said, and their clips stay unused in `cache_directory/announcements`.

## Alternatives considered

- **Keep five**: the most common case of several tasks is two or three, but the speaker loses the count exactly when the work is the largest.
- **Count without a limit**: a sentence for every count means voicing sentences that are almost never said, and the numbers to write in each language grow without end; ten tasks at once is already more than the speaker follows by ear.
- **Build the sentence from a number at runtime**: it would need each language's rules for numbers and plurals in code, where a list of sentences in the TOML file keeps them in the hands of whoever writes the language.
