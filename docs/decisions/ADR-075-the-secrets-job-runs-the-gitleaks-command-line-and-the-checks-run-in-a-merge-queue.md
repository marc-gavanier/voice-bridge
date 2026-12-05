# ADR-075 — The secrets job runs the gitleaks command line, and the checks run in a merge queue

**Date**: 2026-12-05
**Status**: accepted

## Context

The repository moved from a personal account to the tin-can-agents organisation. The `secrets` job ran `gitleaks/gitleaks-action` v3.0.0, which exits with an error when the owner of the repository is an organisation and no `GITLEAKS_LICENSE` secret is set, and which accepts only the `push`, `pull_request`, `workflow_dispatch` and `schedule` events.

The `main` ruleset requires the checks `checks` and `secrets` by name. A merge queue builds each group on a temporary branch and asks for the required checks with a `merge_group` event: a workflow that does not listen to it never reports, and the group never merges.

## Decision

- The `secrets` job keeps its name and runs the gitleaks command line, the same tool as the commit hook. It downloads the archive of a pinned release from the official gitleaks/gitleaks releases and refuses it unless its SHA-256 matches the one in the workflow, the checksum the release publishes.
- It scans the commits the event brings, merges left out: from the base to the head of a pull request, from the base to the head of a merge group, and from the commit before a push to the one after it, or the whole history when the push creates the branch.
- The `Checks` workflow also runs on `merge_group` with `checks_requested`, so that both required checks report in a merge queue.

## Consequences

- The secret scan needs no licence and no token, and works for every event of the workflow.
- Renovate does not update the version and the checksum of gitleaks: they are raised by hand, from the checksum file of the new release.
- A merge queue on `main` can require `checks` and `secrets` as they are.

## Alternatives considered

- **A gitleaks licence stored as a secret**: keeps the action, but it adds a secret to manage, and the action would still fail on `merge_group`.
- **Another action that wraps gitleaks**: one more third party between the workflow and the tool, for a download and one command.
- **A PyPI package of gitleaks, through uv like the other tools (ADR-008)**: gitleaks publishes none.
