# 428-pack

## Mod changes and releases

Merging a mod change publishes nothing. After you add, update or remove mods, ask the user whether to release. On a yes, open a separate PR that sets the new `version` in every `packs/<pack>/pack.toml`, choosing it as `README.md` > "Choose the version" says, and check it with `scripts/release.py`.

## Agent skills

### Issue tracker

Issues and specs live as GitHub issues in `428world/428-pack`, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
