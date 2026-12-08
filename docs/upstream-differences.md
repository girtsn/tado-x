# Fixes, additions and upstream contributions

This index makes the maintained distribution's changes visible without navigating through intermediate forks. It describes source and released behavior, not a live check of a particular installation.

## Comparison baseline

The original standalone package is [oliviertassinari/tado-x at 9bfc0ac](https://github.com/oliviertassinari/tado-x/tree/9bfc0ac00f92e50dd6636cdcc26f4da2729426c1). The inherited sixteen non-manifest implementation/data files match the directly Apache-licensed Moritz source; [licensing.md](licensing.md) is authoritative for that proof.

At audited maintained commit [3cad7a8](https://github.com/girtsn/tado-x/commit/3cad7a8683c1f6a1655f4017ee6eaf1df5312f96), GitHub reports the original standalone commit as the merge base, 70 commits ahead and none behind. This count includes documentation and governance; it is not a count of bugs fixed.

- [Pinned full comparison](https://github.com/girtsn/tado-x/compare/9bfc0ac00f92e50dd6636cdcc26f4da2729426c1...3cad7a8683c1f6a1655f4017ee6eaf1df5312f96)
- [Live comparison directly against the original standalone package](https://github.com/oliviertassinari/tado-x/compare/master...girtsn:master)
- [Published releases](https://github.com/girtsn/tado-x/releases)
- [Current automated validation](https://github.com/girtsn/tado-x/actions/workflows/validate.yml)

## What differs from the original standalone package

| Area | Original standalone snapshot | Maintained distribution |
|---|---|---|
| Cloud sign-in and session reliability | Earlier username/password-era integration | OAuth device-code sign-in, plus maintained-fork fixes for rotating-token persistence and serialised shared-session requests |
| Dashboard | No bundled dashboard in the original file tree | Integration-managed Heating panel, shared calendar, Overview and Schedules, mobile navigation and versioned frontend resources |
| Heating controls | Base Tado X climate support | Schedule editor, home heating actions, restart-safe timed boosts, supported DHW/flow settings and post-action readback |
| Health and presence | Base integration entities | Cloud connectivity/staleness diagnostics and aligned selected/effective presence history |
| Device calibration tools | Earlier climate offset interface | Physical-device offset entities, explicit readback and history; the reported room temperature is not corrected twice |
| Optional analysis | No bundled analysis interface | Independent ambient-reference discovery, historical comparisons, source-quality/coverage indicators, optional Vaillant allocation and structured JSON export |
| Energy IQ tools | Earlier generic meter-reading action | Read-only history/diagnostics and guarded prepare/submit actions; submission is experimental |

Standard Tado X controls do not require Vaillant. The existing household energy option, off for fresh installations, gates the optional energy/optimisation extensions. It still contains legacy household radiator defaults; review those before enabling it elsewhere. Source measurements, configuration, calculated indicators and estimated room allocations remain distinct. Missing historical data is not fabricated.

## Authentication and session reliability

OAuth device-code sign-in was adopted from the licensed later Home Assistant integration. This maintained fork then added authentication-reliability fixes beyond that borrowed login flow:

- **Preserve rotated credentials during startup.** After authentication, update Home Assistant's config entry with the current refresh token before the first coordinator data fetch. A later data-fetch failure therefore does not skip that config-entry update. See the [refresh-token persistence fix](https://github.com/girtsn/tado-x/commit/dc17949c8e87e5bbe4d13d01d62207ccd3309dbb).
- **Preserve tokens on request-failure paths.** Calls through the shared request wrapper attempt to save the current rotated token in a `finally` block, including when a request raises. Token-save errors are logged without replacing the original API exception. See the [per-request persistence and serialization fix](https://github.com/girtsn/tado-x/commit/ae9a404056a1d111aad99e15593a35afafcb89b0).
- **Serialize access to the shared authenticated client.** Main polling, mobile-device updates and control calls use the same API lock. The extended Tado X/HOPS client reuses that authenticated PyTado client and wrapper instead of creating another login. This avoids concurrent refreshes in those shared-client call paths. See the [coordinator](../custom_components/tado/coordinator.py) and [extended client](../custom_components/tado/tadox_ext.py).
- **Remove explicit refresh-token values from setup/coordinator debug messages.** Those messages describe authentication/persistence status rather than printing the stored or newly rotated refresh token. This scope covers the explicit refresh-token logging in those two components; review other diagnostic fields separately before sharing.

These changes address avoidable repeated sign-in associated with losing refreshed credentials or concurrent token refreshes. Revoked credentials or provider outages may still require a fresh sign-in. Installation-specific outcomes are recorded separately from these implemented safeguards.

## Selected reliability and compatibility fixes

| Improvement | Evidence |
|---|---|
| Preserve rotated OAuth tokens during startup and failed requests; serialize shared-client access | [Token persistence](https://github.com/girtsn/tado-x/commit/dc17949c8e87e5bbe4d13d01d62207ccd3309dbb), [serialization](https://github.com/girtsn/tado-x/commit/ae9a404056a1d111aad99e15593a35afafcb89b0) |
| Managed panel updates its frontend assets without manual resource/YAML maintenance | [2026.11.17](../RELEASE_NOTES_2026.11.17.md) |
| Panel loading registers before its dependencies, displays a retry state and prevents repeated version-reload loops | [2026.11.21](../RELEASE_NOTES_2026.11.21.md) |
| Selected Home/Away/Auto mode is separate from the cloud's effective presence; unknown states remain unknown | [2026.11.25](../RELEASE_NOTES_2026.11.25.md) |
| Explicit device offset readback handles delayed confirmation without resending the offset write | [2026.11.34](../RELEASE_NOTES_2026.11.34.md), [2026.11.36](../RELEASE_NOTES_2026.11.36.md) |
| Optional ambient-reference discovery excludes appliance/configuration temperatures and derived analytical values | [2026.11.36](../RELEASE_NOTES_2026.11.36.md), [2026.11.37](../RELEASE_NOTES_2026.11.37.md) |
| One structured heating-analysis JSON export separates historical coverage from current values | [2026.12.2](../RELEASE_NOTES_2026.12.2.md) |
| Energy IQ history accepts the observed readings envelope while rejecting ambiguous/error responses | [2026.12.7](../RELEASE_NOTES_2026.12.7.md) |

These are changes in this maintained distribution. Where a feature did not exist in the original package, a later reliability fix is not a claim that the original package had that feature's defect. Release notes retain specific validation and live-verification limits.

## Contributing useful fixes upstream

The current GitHub network root is `oliviertassinari/tado-x`. Comparisons and pull requests in that network can target that original directly; there is no need to merge through `gergodomotor/tado-x` first. Use the original repository as the base and your scoped branch as the head.

The licensed Moritz implementation and Home Assistant Core belong to a different source/network lineage: the standalone package imported those files into its own history. To contribute to Core, start from current Core and port a focused, generic change with its required tests and dependency/API updates.

Keep contributions small: choose one reproducible compatibility or reliability issue, recover current upstream requirements, and include a synthetic regression where appropriate. Avoid sending the entire maintained fork with optional household analysis or unrelated dashboard changes. Preserve entity/unique/statistic IDs, units, existing configuration, source measurements and contributor attribution. Never include household data or private mappings.

Changes for this maintained distribution can use a focused pull request here. Public contributors do not need access to the owner's private coordination repository. The public development/release rules are in [development.md](development.md).

## Repository association and visibility

GitHub's displayed fork parent is metadata, not a runtime dependency or release source. This repository's publishers use its own exact validated default-branch source. The direct original/source links above remain useful regardless of that parent label.

GitHub [omits forks from ordinary repository search by default](https://docs.github.com/en/search-github/searching-on-github/searching-in-forks). Reparenting within the same network would still leave this repository a fork; becoming a standalone repository is a separate administration decision. [GitHub's detachment documentation](https://docs.github.com/en/pull-requests/how-tos/work-with-forks/detaching-a-fork) warns about metadata loss and distinguishes support-assisted detachment/extraction. Preserve the existing URL, commit/tag history, releases, PRs and collaborators; do not recreate or rewrite the repository as a documentation cleanup.
