# 428-pack

## Mod changes and releases

Merging a mod change publishes nothing. When you add, update or remove mods, ask the user whether to release before you open the PR. On a yes, set the new `version` in every `packs/<pack>/pack.toml` in the same PR, choosing it as `README.md` > "Choose the version" says, and check it with `scripts/release.py`. On a no, leave the version for a later release. Never create or push a `v*` tag: an admin starts the release, as `README.md` > "Release" says.

Label the PR `dependencies` when it adds, updates or removes mods, and `release` when it sets a new `version`. A PR that does both gets both labels.

## Agent skills

### Issue tracker

Issues and specs live as GitHub issues in `428world/428-pack`, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
