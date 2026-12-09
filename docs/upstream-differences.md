# Fixes, additions and upstream contributions

This index makes the maintained distribution's changes visible without navigating through intermediate forks. It describes source and released behavior, not a live check of a particular installation.

## Comparison baseline

The original standalone package is [oliviertassinari/tado-x at 9bfc0ac](https://github.com/oliviertassinari/tado-x/tree/9bfc0ac00f92e50dd6636cdcc26f4da2729426c1). The inherited sixteen non-manifest implementation/data files match the directly Apache-licensed Moritz source; [licensing.md](licensing.md) is authoritative for that proof.

At audited maintained commit [3cad7a8](https://github.com/girtsn/tado-x/commit/3cad7a8683c1f6a1655f4017ee6eaf1df5312f96), GitHub reports the original standalone commit as the merge base, 70 commits ahead and none behind. This count includes documentation and governance; it is not a count of bugs fixed.

- [Pinned full comparison](https://github.com/girtsn/tado-x/compare/9bfc0ac00f92e50dd6636cdcc26f4da2729426c1...3cad7a8683c1f6a1655f4017ee6eaf1df5312f96)
- [Original standalone snapshot compared with the current maintained branch](https://github.com/girtsn/tado-x/compare/9bfc0ac00f92e50dd6636cdcc26f4da2729426c1...master)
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

## Related authentication work

Checked on 2026-12-08. Authentication reliability is an improvement included in this maintained fork; similar techniques exist in other integrations and upstream proposals.

| Project / source | Verified overlap | Observed state |
|---|---|---|
| [Original standalone package](https://github.com/oliviertassinari/tado-x) | Original username/password-era implementation, before these fixes | Archived/read-only; default branch remains `9bfc0ac`, last pushed 2024-12-14 |
| [Home Assistant Core PR #177970](https://github.com/home-assistant/core/pull/177970) | Preserve a rotated token in `finally` when a later coordinator update fails | Open/unmerged when checked; opened 2026-08-01, before this fork's October fixes. It does not add this fork's shared-client request wrapper |
| [dannydraper/ha-tadox v0.2.0](https://github.com/dannydraper/ha-tadox/blob/v0.2.0/custom_components/tadox/api.py) | An asynchronous refresh lock and immediate persistence callback for rotated tokens | Verified in released v0.2.0 (2026-10-25); separate integration with domain `tadox` |
| [rleatherb/ha-tado-x-enhanced v1.4.0](https://github.com/rleatherb/ha-tado-x-enhanced/blob/v1.4.0/custom_components/tado_x/api.py) | Serialized token renewal and a callback persisting updated credentials; retry/recovery handling | Verified in released v1.4.0 (2026-11-20); an independently maintained Exabird derivative with domain `tado_x` |
| [exabird/ha-tado-x v1.8.11](https://github.com/exabird/ha-tado-x/blob/v1.8.11/custom_components/tado_x/api.py) | Persists refreshed credentials through a callback and provides reauthentication on invalid credentials | Verified in released v1.8.11 (2026-02-14); inspected API lacks the explicit token lock seen in Enhanced |
| [ViktorRibchev/tado-x](https://github.com/ViktorRibchev/tado-x/tree/80a0910b7a2601c6206f3a58f912b153a3890098) | Contains this repository's `ae9a404` authentication commit and shared-wrapper implementation | Default head `80a0910` is descended from that commit; inherited work in a fork of this repository, not evidence of an independent implementation |

The fork survey checked 24 other discovered default branches in the original standalone network, using pinned refs and relevant source blobs. Five coordinator blobs matched the earlier licensed OAuth implementation; one checked descendant contains this repository's additional hardening. The remaining surveyed branches retain the older file layout. Unmerged branches and every unrelated Tado integration were not exhaustively audited.

Core PR #177970 and the released integrations are different delivery states. Core 2026.12.0's inspected coordinator still saves its token after the complete successful update sequence. Its config flow also rejects new Tado X setups; a Core authentication fix alone is not evidence of full Tado X support.

The other integrations have different domains, entity models, feature sets and migration requirements. This source comparison does not establish a safe drop-in replacement. Shared approaches can inform focused improvements and tests while preserving the current installation's IDs, statistics and behavior.

## Contributing useful fixes upstream

Since 9 December 2026, `girtsn/tado-x` is the root of its own GitHub fork network. The original standalone package, `oliviertassinari/tado-x`, is the historical source project and was archived/read-only when checked. Use the same-repository original-commit comparison above for this distribution's changes. New work for another project should start from that project's current branch and requirements; contributions to the original project additionally require it to be reopened. Contributions can target this maintained distribution or an active compatible project without routing through an intermediate packaging fork.

The licensed Moritz implementation and Home Assistant Core belong to a different source/network lineage: the standalone package imported those files into its own history. To contribute to Core, start from current Core and port a focused, generic change with its required tests and dependency/API updates.

Keep contributions small: choose one reproducible compatibility or reliability issue, recover current upstream requirements, and include a synthetic regression where appropriate. Avoid sending the entire maintained fork with optional household analysis or unrelated dashboard changes. Preserve entity/unique/statistic IDs, units, existing configuration, source measurements and contributor attribution. Never include household data or private mappings.

Changes for this maintained distribution can use a focused pull request here. Public contributors do not need access to the owner's private coordination repository. The public development/release rules are in [development.md](development.md).

## Repository association and visibility

GitHub Support completed an extraction on 9 December 2026: `girtsn/tado-x` is now a standalone network root, with `ViktorRibchev/tado-x`, `roytjoo/tado-x` and `uvisgrinfelds/tado-x` still attached as child forks. The repository was not deleted or recreated. Its id and URL, the saved branch/tag refs and release/PR records, and enabled workflow identities/states were retained.

The HACS repository URL remains `https://github.com/girtsn/tado-x`. The existing v2026.12.8 source archive was downloaded after extraction and its integration files and HACS metadata matched the immutable release tree. This verifies the GitHub download path; it is not a claim that an update was tested inside a particular running Home Assistant installation. The metadata operation changes no integration domain, entity/statistic identity, configuration or historical measurements.

This network change does not change source ancestry, licences or contributor credit. The original source links, [NOTICE](../NOTICE) and [licensing evidence](licensing.md) remain authoritative. Publishers continue to use this repository's own exact validated default-branch source; the original project is not a runtime dependency. Comparisons use the inherited original commit inside this repository, so they do not depend on two repositories remaining in the same GitHub fork network.
