# Changelog

## 1.0.0-rc.1 — first public release candidate

- Consolidated the interface into nine main navigation sections; retained the existing application diary, pipeline, calendar, documents, analytics and optional source tools.
- Simplified discovery around major platforms, selected regional feeds and manual vacancy entry. Individual employer boards remain optional in Settings.
- Added a first-run database initializer and neutral candidate-profile defaults. Removed legacy personalized import scoring. Ranking remains an explainable heuristic, not eligibility verification.
- Kept existing V17.5 database schema and preference format compatible.
- Added installation and migration instructions, a privacy-first ignore file and a cross-platform CI workflow.
- 38 offline tests passed in the build environment. Windows UI smoke testing, fresh dependency installation and live source compatibility are not yet verified for this candidate.

## Known limitations

- Discovery is Canada-oriented. Job boards may restrict requests; source coverage is partial. Use only permitted automated access, or add jobs manually.
- Resume analysis is generated as a prompt for manual use with an external AI assistant, not an in-app language model.
- Local databases and saved documents are not encrypted by SmartJob. Keep backups private.
- Matching is rules-based, calendar dates depend on stored data, and duplicate candidates need human review.
