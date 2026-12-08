# Development, compatibility and releases

Read AGENTS.md, current README/release notes, relevant source/tests and active work before changes. This repository owns `tado` implementation requirements. The owner's private Home Assistant hub coordinates shared interfaces and worker claims; public contributors do not need private household data. Home AI is outside that ecosystem project.

## Requirements and contracts

Preserve existing behavior, public APIs, HA registry identity, Recorder IDs/units/history and persistent stores. Distinguish physical measurements, configuration, derived diagnostics and estimates. Review consumers before changing source semantics. Keep administrator-only APIs, bounded cloud/Recorder load, graceful unavailable/restart behavior, versioned frontend assets and mobile navigation. Household mappings and runtime evidence belong in private configuration; public tests are synthetic.

## Worker protocol

Record task acceptance, exact base, unique branch, path/contract resources and next action on the task issue; central task tracking is the fallback when repository Issues are disabled. Owner ecosystem workers reserve overlapping paths and `@release` using current hub claims ledger SHA compare-and-swap. No automatic claim expiry. Use scoped PRs, inspect concurrent work, reconcile moved bases, require exact checks and expected-head merge, then verify main. Hand over actual evidence and blockers.

## Automated publication

Successful `Validate tado X HOPS controls and heating allocation` validation on a current `master` push triggers the serialized publisher. PR/manual/fork validation cannot publish.

Policy: `.github/release-policy.json`; guard: `.github/release_guard.py`; tests: `python -m unittest discover -s .github -p test_release_guard.py -v`. Canonical guard/test copies are versioned in the private coordination hub and read-only drift audit checks hashes; update intentional guard changes together. There is no runtime dependency on the hub or a private reusable action.

The guard verifies origin/event, successful current default-branch source, manifest/tag agreement, stable numeric ordering and immutable release inventory. Existing stable versions are skipped only when both `custom_components/tado` and `hacs.json` match the existing tag exactly. A runtime/distribution change without a new version fails. A tag without a stable release is investigated, never retargeted. New versions require `RELEASE_NOTES_{version}.md` (replace the version placeholder where present). Preserve existing source/ZIP HACS layout. Publishers are serialized and never cancel an in-flight publication. Do not merge unrelated default-branch changes while qualification runs.

Documentation/tests/workflow-only improvements with identical installable content require no artificial integration upgrade. Any changed runtime or distribution metadata requires a new integration version and successful publication. Record exact candidate/main SHA, successful validation and publisher runs, actual release/tag and limitations; verify publication by readback. CI/release is not installation or live acceptance. Back up before a later owner-performed HACS upgrade, preserve config entries and history, restart when required, and record installed files/loaded version/functional checks independently. No automatic Recorder repair or physical-setting changes are authorized by governance work.

## Audit follow-up

2026-12-08 governance: coordination/release safeguards only, unless a separately noted metadata candidate is present. Existing source fixtures/lifecycle coverage and repository licence/topics/Issues status must be assessed honestly; do not mask new validation failures or invent upstream licences. Current exact validation workflows remain authoritative. Four forks have Issues disabled; use central issue #3 for administration follow-up. Missing live evidence remains explicitly unknown.
