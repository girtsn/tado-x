# tado X v2026.12.9 — private radiator inventory

**Before upgrading an existing installation that uses radiator-weighted gas
allocation, preserve its installed inventory locally.** Follow the
[required migration order](docs/radiator_migration.md). HACS replaces the old
embedded inventory file; take a backup and run the preservation utility first.
Standard Tado controls and installations without optional allocation do not
need this step.

The integration now uses private config-entry inventory rather than shipping
household room aliases, physical radiator dimensions and catalogue ratings in
public code. On startup it imports a validated local snapshot once, retains
it for rollback and preserves the latest saved capacity overrides, room
assignments and unrelated options. Public fixtures use synthetic examples.
The capacity report exposes private inventory status and available group IDs.

Effective weights, number/entity/unique/statistic IDs, units, state classes,
EN442 reference semantics, v2 allocation math and reconciliation behavior are
preserved. Import makes no Recorder, cloud or equipment calls. A missing or
invalid mapping pauses optional allocation without guessing capacities;
normal Tado controls and existing explicit capacities remain available.

The standalone standard-library preservation utility reads the old source as
literal data and creates a private, atomic, non-overwriting local snapshot.
It excludes credentials and prints only counts/checksums/status. Migration,
restart/concurrency, corruption and allocation-boundary regressions are covered
by offline tests. Installation, loaded version and live behavior require
separate verification.

Household radiator details were also removed from current documentation and
dashboard text. Older Git commits, tags, published releases and distributed
copies remain unchanged. No historical measurements or equipment settings are
modified, and no new infrastructure or dependency is required.
