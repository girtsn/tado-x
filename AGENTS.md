# Integration development instructions

## Ecosystem development workers

Read current default branch, this file, README/release notes, [development guide](docs/development.md), relevant tests and open issues/PRs before editing. The owner's private [Home Assistant coordination hub](https://github.com/girtsn/home-assistant-config/tree/main/docs/ecosystem) owns shared architecture, compatibility contracts, worker claims and installed/live evidence; detailed implementation requirements remain here. Public contributors need no access to private household configuration.

For owner ecosystem work: record the task, acceptance, exact base, unique branch, affected path prefixes/contracts and next action on an issue (central hub issue if local Issues are disabled). Acquire a compare-and-swap claim on the current hub ledger before edits. Inspect existing work; never reuse another session's branch, force-push or overwrite concurrent changes. Recheck latest base/claims before expected-head PR merge; run exact required checks and verify resulting main. Reserve repository release/version ownership separately. Do not silently take over a stale claim.

Authorized implementation includes validated publication when ready; do not ask for routine source review or release approval. Follow the local release policy/workflow, record exact commit/check/release URLs, and distinguish installation/loaded/live acceptance. A docs/test/workflow-only change with identical installable subtree and hacs.json needs no artificial HACS version bump. Never reuse a published version for changed installable content or move an existing tag. Do not bypass failed checks.

Preserve domains, entity/unique/statistic IDs, units, state classes, persistent stores and historical measurements. Derived/configuration values are not physical measurements. Coordinate producer/consumer changes and rollout order; preserve administrator authorization and versioned frontend assets. Synthetic fixtures only in this public repository; no household identifiers, credentials, runtime dumps or private mappings. Do not change equipment, offsets, schedules, battery parameters or submit provider data as part of analysis/testing without the user's specific instruction. Handover on the task issue includes actual evidence, remaining limits and next action.

## Confidentiality before upload

Follow [PRIVACY.md](PRIVACY.md) before writing to GitHub. Scan the staged Git tree and outgoing commits locally, including intermediate revisions, before every push. For API writes, scan a local candidate before creating remote blobs. Use a no-reply address. Check issue, PR and release text for personal information. Only use synthetic fixtures. Keep deployment-specific data, logs and credentials outside all repos. If a check fails, remove the data locally before uploading. Report only redacted categories.
