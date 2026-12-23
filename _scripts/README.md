# Localization validation

Run from the repository root with Node 18+ and Python 3.9+; no package installation is needed:

```sh
python3 _scripts/validate-localization.py
node _scripts/generate-language-manifest.mjs --check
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
Only the existing six German/English pairs are registered. English-only studio
navigation destinations remain explicit in `_data/navigation.json`; they are not
advertised as translated pages.

After editing the registry, regenerate and commit the Worker artifact:

```sh
node _scripts/generate-language-manifest.mjs
```

The generated manifest contains only canonical paths. Legacy aliases retain
their existing static redirects. Both tools deliberately reject redirect modes
other than `automatic` until a later PR implements and tests that policy in the
Worker. Do not register a new policy before the runtime supports it.

The dictionaries under `_data/i18n` contain plain text, with identical key sets.
The shared header now reads navigation labels from them. Other strings are staged
for the pilot; this change does not add translated studio pages or change the
runtime theme/consent scripts. Existing pages without a front-matter `lang`
continue using the English header.

The source validator checks current static page pairs and their sitemap and
alias metadata. The built-site validator additionally checks rendered shared
headers, active navigation, and exclusion of internal source directories. Extend
the source checks when introducing templated pilot pages; the built output is
always the authority for generated metadata.

CI runs the structural checks on every PR. Refactors that promise identical
published output should also put `[no-output-change]` in the PR title to enable
the full base/head Jekyll comparison. Workflow presence alone does not make a
check required: branch-protection enforcement is a separate release decision.
