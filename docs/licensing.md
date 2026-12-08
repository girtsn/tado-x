# Licence and inherited source provenance

This maintained integration is distributed under [Apache License 2.0](../LICENSE.md). [NOTICE](../NOTICE) preserves origin and packaging credit. Third-party dependencies retain their own licences.

## Verified implementation origin

The inherited standalone Tado X implementation can be traced directly to [Moritz-Schmidt/hass-core at `4675216d222f68dc56d46f8d64e9c90cbe376038`](https://github.com/Moritz-Schmidt/hass-core/tree/4675216d222f68dc56d46f8d64e9c90cbe376038/homeassistant/components/tado), committed on 2024-12-02. That repository snapshot contains an [Apache-2.0 licence](https://github.com/Moritz-Schmidt/hass-core/blob/4675216d222f68dc56d46f8d64e9c90cbe376038/LICENSE.md), Git blob `261eeb9e9f8b2b4b0d119366dda99c6fd7d35c64`. The same licence text is restored unchanged at this repository's root.

All **sixteen non-manifest implementation/data files** in the standalone [oliviertassinari/tado-x snapshot](https://github.com/oliviertassinari/tado-x/tree/9bfc0ac00f92e50dd6636cdcc26f4da2729426c1/custom_components/tado) are byte-for-byte identical to that licensed origin, including the Tado X-specific climate, entity, sensor and connector extensions. The licensed snapshot predates the standalone initial import on 2024-12-14.

| Inherited file | Comparison | Licensed Git blob |
|---|---|---|
| `__init__.py` | Identical | `cc5dee7761764cc0410d4e1fb526d70c54b32955` |
| `binary_sensor.py` | Identical | `ce561fd0b4f13ca133f83867c2651d52ae167cac` |
| `climate.py` | Identical | `1b428101e5240434f497a57cc3e85ab3a84c35c7` |
| `config_flow.py` | Identical | `c7bb76849010da0427114ed66a0c6ab1f1007bd5` |
| `const.py` | Identical | `44546a56576d505333c51ed82d79f5b13b436332` |
| `device_tracker.py` | Identical | `95e031329c36e4e32acff881b2279a83a1f26ea3` |
| `entity.py` | Identical | `a269f2cdbe2bdcfbe8186c96858bbd2530410e80` |
| `helper.py` | Identical | `558aee164d05a30bfcf7745ee5e90e91f0422ae9` |
| `icons.json` | Identical | `c799bef0260acb5fd69a39113da8bbbc2f1256a7` |
| `manifest.json` | Version metadata only | `9b7e7c00ac566daeb8c2cbafb6f006990340541c` |
| `repairs.py` | Identical | `90e20c615f26f93c03680569d7856c06a024333c` |
| `sensor.py` | Identical | `a6a88c40851fa6b327a0eab80ad2ca82a1a4f5d5` |
| `services.py` | Identical | `89711808066797800d6741ca7d540cf28dc9c7f8` |
| `services.yaml` | Identical | `a5cfb919a41d4238c4fe9431b8639b904d9bbf98` |
| `strings.json` | Identical | `8124570f9c9c9b0b62d3eec0858550574c82bb45` |
| `tado_connector.py` | Identical | `93d18afb7db447eb0475f53c777fb7b4be539d7a` |
| `water_heater.py` | Identical | `6c964cfadddc94285468a06819b11f967b5b5cc4` |

Only `manifest.json` differs: the standalone package adds numeric `version: 2024.12`, plus file-format/newline differences. All other manifest fields match. The standalone HACS manifest adds a name and a minimum Home Assistant version. The subsequent original-fork commits rename directories/change manifest naming/version metadata; they do not alter any of the sixteen implementation files.

The [gergodomotor intermediate snapshot](https://github.com/gergodomotor/tado-x/tree/3fac6980c3bf29f0a24f580e842bf06a59501c04) retains every original tree entry unchanged and only adds a three-heading README. No additional runtime implementation from this intermediary was identified.

## Why an earlier comparison showed seven differing files

The initial comparison used a historical Home Assistant snapshot before its Tado X patch. The seven mismatches comprised six implementation files and the manifest. Comparing the complete Tado X implementation against the licensed Moritz snapshot resolves all six implementation differences; only packaging version metadata remains. Missing licence files in the two packaging repositories do not establish that they authored those extensions.

The related upstream [Home Assistant PR #129600](https://github.com/home-assistant/core/pull/129600) was closed without merging. Its PR-head snapshot differs in `climate.py`; use the pinned post-PR origin above for the full identical-source comparison. This record does not claim that Home Assistant Core merged or currently supports these Tado X features.

## Maintained fork and remaining scope

This repository subsequently added its own functionality and incorporated OAuth device-flow work from [karlbeecken's licensed Home Assistant fork](https://github.com/karlbeecken/ha-core/tree/tado-oauth-deviceflow/homeassistant/components/tado). The source finding establishes the inherited standalone base; it is not an independent audit of every later addition or third-party dependency.

No implementation unique to the two unlicensed packaging intermediaries is required as the licensing basis for that base. Preserve their historical packaging credit and Git history. Rewriting the integration or changing GitHub's fork relationship is unnecessary for this source finding. Further redistribution must retain the Apache licence and applicable notices, including notices for modified files.

This correction restores source documentation and attribution. It changes no installable integration files, HACS metadata, IDs, statistics, settings, application version or existing release tag. The release workflow uses GitHub source archives, so future tagged source archives include the root licence and notice automatically. Already-published tags/archives are immutable and do not acquire these files retroactively.

Exact revisions, file hashes, packaging differences and scope limits are recorded in [source-provenance.json](source-provenance.json). Detailed current implementation, validation and release rules remain in [development.md](development.md).
