# Phase 3 localization: final decisions

PRs 1–3 are merged and deployed. PR 4 completes required validation and the release
runbook. The site supports German and English, with eight translated page pairs.

## Scope and behavior

| Section | Page pairs | Language selection |
| --- | --- | --- |
| Zweitwohnung and Ferienwohnung | Home, Support, Changelog for each app | German entry URLs use the saved preference, then browser language; explicit English URLs stay English |
| Studio and Support | Two pairs: English at `/company/`, `/support/`; German under `/de/` | URLs always serve their named language; switches explicitly save the shared preference |

No new languages, translated legal documents, or automatic studio redirects are
part of this phase. German pages identify links to English-only destinations.
Switches preserve page identity and work as ordinary links without JavaScript.
If cookies or the Worker are unavailable, the selected studio translation still
loads; only persistence depends on the Worker.

## Sources of truth

- `_data/localized-pages.json`: canonical page identity, language paths, aliases,
  default language, manual/automatic policy and reviewed English source hashes.
- `_data/i18n`: plain-text interface dictionaries with matching keys.
- `_data/navigation.json`: locale-aware destinations and explicit English fallbacks.
- Generated Worker manifest and sitemap: regenerate after changing the registry.
- Page bodies: German copy is reviewed against the English source; hashes detect
  later source drift but do not certify translation quality.

## Merge gate

The main-branch protection rule must require **Localization validation** from **GitHub
Actions**, with the branch up to date. Repository settings enforce this rule;
a workflow file alone does not. Keep the job name stable and recheck enforcement
after changing workflows or branch protection.

The job runs for every PR targeting main, without path/title filters, and for
merge-group checks. It validates dictionaries, navigation, all eight pairs,
aliases, metadata, source-review hashes, local assets, generated files and output
exclusions. Negative tests verify that broken inputs fail. Internal tooling,
environment files and local release notes must not enter the published build.

`[no-output-change]` remains an additional opt-in comparison for refactors; it is not
required for content changes. PR 4 also adds a no-script visibility fallback to
the four pilot pages, so its final output review permits only those HTML changes.

## Release and regression evidence

The pilot was published before preference routing. The preference Worker was
then deployed and verified before the site's query-based switches. Live checks
confirmed both switch directions, saved preferences, stable manual URLs, and the
six existing app pairs at mobile and desktop widths.

See [the release runbook](localization-release.md) for future release order,
rollback, private operational records and the regression checklist. PR 4 records
its final regression results there before handoff. No Worker or site deployment
is part of preparing PR 4.
