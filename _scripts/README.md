# Localization validation

Run from the repository root with Node 18+ and Python 3.9+; no package installation is needed:

```sh
python3 _scripts/validate-localization.py
node _scripts/generate-language-manifest.mjs --check
python3 _scripts/update-localized-sitemap.py --check
python3 -m unittest discover -s _scripts/tests -p 'test_*.py'
node --test _scripts/tests/*.test.mjs
npm test --prefix edge/language-redirect
```

After a GitHub Pages/Jekyll build:

```sh
python3 _scripts/validate-localization.py --site _site
```

`_data/localized-pages.json` is the canonical registry. Each record has a stable
`id`, `default` language, `redirect` policy, `locales` map of published canonical
paths, and an `aliases` map from legacy URLs to that record's canonical targets.
Eleven German/English pairs are registered: six automatic app pairs and five manual
pairs (Studio, Support, Home, Apps and Games). Navigation items with a `page_id` resolve their target
from this registry. Other destinations remain explicitly English-only.

After editing the registry, regenerate and commit the Worker artifact:

```sh
node _scripts/generate-language-manifest.mjs
python3 _scripts/update-localized-sitemap.py
```

The generated manifest contains the eight direct-switch page groups with an explicit
`automatic` or `manual` policy, plus the exact selection paths declared by the
Home, Apps and Games groups. App entry URLs still negotiate from the shared
cookie or browser language. Studio/Support only save explicit `?lang=` choices;
their plain English/German URLs never negotiate. Home, Apps and Games switches link
to their selection paths; the other switches add `?lang=`. Canonicals and alternates remain query-free. Legacy
aliases retain their static redirects. Unknown redirect policies are rejected.
See the Worker's README for the staged deployment and rollback order.

The dictionaries under `_data/i18n` contain plain text, with identical key sets.
The shared header reads navigation labels from them. Pilot pages serialize their
dictionary as escaped JSON for the theme and consent scripts. Those scripts use
plain text for translated labels and retain their English fallback on unmigrated
pages. Existing consent storage and analytics gating are unchanged.

The source validator checks static page pairs, pilot identity and source-review
hashes, sitemap entries, and aliases. The built-site validator additionally checks
rendered headers, pilot SEO/runtime dictionaries, assets, and internal-file
exclusions. Generated metadata is checked after the real Jekyll build.

After reviewing a German translation against changed English copy, print its
current source hash and update that group's `reviewed_source.de.sha256`:

```sh
python3 _scripts/validate-localization.py --source-hash studio
python3 _scripts/validate-localization.py --source-hash support
```

The hash covers normalized English page content plus title/description. It
detects stale source baselines; it does not prove translation quality or replace
human review. German pilot copy must be reviewed before publication.

CI runs the structural checks on every PR and merge-group check. Refactors that promise identical
published output should also put `[no-output-change]` in the PR title to enable
the full base/head Jekyll comparison. The main-branch protection rule requires the stable
`Localization validation` check from GitHub Actions. See the
[release runbook](../_planning/localization-release.md) for enforcement verification,
regression coverage, deployment order and rollback.
