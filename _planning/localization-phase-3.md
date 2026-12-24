# Phase 3: localization data, validation, and a German studio pilot

Status: PRs 1 and 2 merged; PR #12's German Studio/Support pilot is deployed. PR 3 adds explicit preference persistence and scoped Worker routes, with no automatic studio redirects. It is prepared for review only; production behavior is unchanged until the Worker and Pages releases are authorized.

## Recommendation

Make the shared studio header from phase 2 locale-aware, establish one registry of translated page pairs, and publish two fully translated German pilot pages: Studio and Support. Finish this reusable path before adding more languages or translating the whole catalog.

This proposal continues the completed phase 1/2 work. There is no separate original localization roadmap in this checkout, so the pilot scope below is a recommendation rather than a claim about a previously agreed phase 3.

## Starting point

- The website supports German and English. Zweitwohnung and Ferienwohnung have six translated page pairs in total.
- Their German entry URLs use the Cloudflare Worker for automatic language selection. Explicit English URLs stay English; manual switch links persist a language cookie.
- Thirteen English studio pages share `_includes/site-header.html`, with `layout: null` front matter.
- Studio navigation labels and destinations are still hardcoded. Footers and SEO metadata remain page-specific.
- `js/theme.js` and `js/consent.js` generate English UI and accessibility strings at runtime; translating the header alone would leave those controls in English.
- `sitemap.xml`, HTML alternates, and `edge/language-redirect/src/manifest.js` currently repeat the language mapping.
- The `[no-output-change]` PR title marker enables the full Jekyll base/head output comparison. Intentional translation changes need a separate validation check.

## Scope and URL decisions

| Page | Existing English URL | New German URL |
| --- | --- | --- |
| Studio | `/company/` | `/de/company/` |
| Support | `/support/` | `/de/support/` |

Keep every existing URL. Keep the two existing app sections German-first with English under `/en/`; do not migrate them into the studio URL scheme. Preserve existing legacy redirect URLs as aliases, not additional canonical translations.

Use only `en` and `de` in this phase. A page is eligible for a language switch and `hreflang` only after its full main content and metadata have been translated and reviewed. Other studio pages, articles, and legal documents remain English in this phase.

On a German pilot page, navigation uses the German destination when it exists. Links to English-only pages explicitly indicate that the destination is English. Never send a page's language switch to an unrelated home page or present an English body as a German translation.

## Deliver in four PRs

### PR 1 — Data model and compatibility checks

Files:

- `_data/i18n/en.json` and `_data/i18n/de.json`: shared UI strings, including navigation, footer, language selection, theme controls, and consent labels.
- `_data/localized-pages.json`: canonical page identity, default language, published locale paths, aliases, and redirect policy.
- `_data/navigation.json`: navigation item IDs and their page IDs or explicitly English-only destinations.
- `_includes/site-header.html`: render the existing English header from the data while keeping its current include interface working.
- `_scripts/generate-language-manifest.mjs`: generate the Worker's manifest from the page registry; provide a check mode that fails on stale generated output.
- `edge/language-redirect/src/manifest.js`: committed generated artifact, preserving the existing six groups and behavior.
- `_scripts/validate-localization.py`: validate JSON data and the built HTML/XML using Python's standard library.
- `.github/workflows/site-validation.yml`: introduce the structural build/data check now, so it is available before the pilot PR merges.

Use JSON deliberately: Jekyll supports it in `_data`, and the generator and validators can read it without adding a package dependency or custom Jekyll plugin. Store page body copy separately from shared UI strings.

Give every canonical page a stable ID. Require explicit `lang` and page identity on localized pages; allow the existing English studio pages to default to English during migration. Do not apply a global Jekyll default that unexpectedly processes every static HTML file.

Initially register only the six already published app pairs. The two studio pairs enter the published registry in PR 2, alongside their actual pages. The registry must never advertise a translation that has not shipped.

Acceptance:

- The `[no-output-change]` full-site comparison passes.
- Existing Worker tests pass and all six app mappings are unchanged.
- Data validation rejects unknown languages, duplicate paths, mismatched dictionary keys, missing strings, and missing generated output.

### PR 2 — Two complete German pilot pages

Files:

- `_layouts/localized-studio.html`: a small document layout for the pilot pages, preserving the existing stylesheets and page content structure.
- `_includes/site-header.html`, `_includes/site-footer.html`, `_includes/language-switch.html`, and `_includes/localized-head.html`: shared locale-aware shell and metadata.
- `_includes/ui-strings.html`: safely serialize the current page's runtime UI dictionary for the existing scripts.
- `company/index.html`, `support/index.html`: migrate the two English originals to the pilot layout, preserving their URLs and English copy.
- `de/company/index.html`, `de/support/index.html`: reviewed German page bodies, front matter, and metadata.
- `js/theme.js`, `js/consent.js`: consume page-provided UI strings, retaining the current English fallback on unmigrated pages. Keep consent decisions, storage, and analytics gating unchanged.
- `_data/localized-pages.json` and `sitemap.xml`: publish the two new pairs and their reciprocal alternates.

Translate headings, body copy, button text, navigation, footer, image alternatives, browser title, descriptions, social metadata, consent controls, and dynamically updated accessibility labels. Use text content for translated UI labels; do not treat dictionary values as executable HTML.

Use a self-canonical URL on each translation, reciprocal `de`/`en` alternates, and an English `x-default` for the two studio pairs. Generate pilot metadata and sitemap alternates from the same page registry. Continue validating the existing static app metadata against that registry rather than rewriting all app templates in this PR.

Record a reviewed source-content hash for each German pilot translation. Calculate it from the English main content and page-specific title/description, excluding shared navigation and build metadata. When that source changes, CI flags the translation as needing review; updating the hash requires a human translation review rather than silently accepting stale copy.

Keep CSS references root-relative so `/de/` nesting cannot accidentally request missing stylesheets. Keep language controls visible at 320px. If an English legal page is linked from a German pilot page, label that destination as English; do not create an unreviewed legal translation.

Acceptance:

- Both German pages contain fully reviewed German main content and metadata.
- The switch stays on the corresponding page, marks the active language, and works without JavaScript.
- Existing English URLs and all pre-existing app page pairs still work.
- No placeholder keys, raw Liquid tags, duplicate header/theme controls, or false language alternates appear in the built site.
- At 320, 390, 768, and 1440px, both languages fit and all header controls are reachable.

### PR 3 — Explicit studio language selection and preference persistence

Files:

- `_data/localized-pages.json`: mark the two studio pairs as manual language selection; retain automatic selection for the six app pairs.
- `edge/language-redirect/src/index.js`: honor the registry's redirect policy after processing an explicit supported `?lang=` choice.
- `edge/language-redirect/wrangler.toml`: add routes limited to the two English studio sections and their German counterparts. Inspect existing Cloudflare routes before selecting the final patterns; do not add a blanket site-wide Worker route.
- `edge/language-redirect/test/index.test.js` and `README.md`: regression tests and an updated deployment/rollback matrix.
- `_includes/language-switch.html`: use the explicit preference query once the corresponding Worker routes are enabled.

Behavior:

1. A manual switch opens the paired language URL and saves the existing shared language cookie.
2. The Worker removes `lang`, preserves unrelated query parameters, and returns a non-cacheable redirect.
3. Both studio language URLs serve the language named by that URL, regardless of browser language or an older cookie. Do not automatically redirect the English studio URL to German in this phase.
4. Links between translated studio pages preserve the current locale. A subsequent visit to either existing German-first app still uses the shared preference as before.
5. Invalid choices, unrelated pages, assets, and unsupported methods keep their existing behavior.

This makes the policy difference explicit instead of assuming every page's default URL should redirect automatically. Automatic studio routing can be evaluated separately after the pilot is stable.

Acceptance:

- Tests cover all eight page pairs, both switch directions, regional language headers, conflicting cookies, query preservation, methods, cache headers, and same-origin targets.
- Direct English studio URLs stay English; direct German studio URLs stay German.
- Existing German-first app routing is unchanged.
- With the Worker disabled, the language links still load the requested static page. Preference persistence is the only Worker-dependent part of the manual studio switch.
- With cookies blocked, the pilot switch still reaches the requested language without bouncing to another page.

Route review (2026-12-24): inspected all 13 routes in the signed-in Cloudflare
zone dashboard. The language Worker currently owns only
`mathricks.com/zweitwohnung*` and `mathricks.com/ferienwohnung*`. None of the other
11 routes overlap `/company/*`, `/support/*`, `/de/company/*`, or `/de/support/*`.
The new patterns include the trailing slash to avoid matching sibling sections;
the trailing wildcard is necessary for query-string matching. Unregistered paths
within those sections pass through without preference handling. Recheck the
inventory at deployment time. No Cloudflare configuration was changed during
this review.

### PR 4 — Required validation and controlled release

Files:

- `.github/workflows/site-validation.yml`: complete the workflow introduced in PR 1, running on all content/template PRs with the same pinned Pages builder.
- `_scripts/validate-localization.py`: complete built-output checks.
- `_scripts/generate-language-manifest.mjs`: enforce generation consistency in CI.
- `_planning/localization-phase-3.md`: record final decisions and the verified release checklist.

The structural check is required for translation PRs; the exact-output comparison remains opt-in for refactors. Keep CI validation scripts in `_scripts`, generated preview artifacts outside the source tree, and verify that neither is copied into the published site.

Validation must fail for:

- A registry path that is missing or redirects to an unrelated canonical page.
- An incorrect `html lang`, canonical URL, switch target, or reciprocal alternate.
- An alternate containing a preference query parameter or pointing to an unpublished translation.
- Missing dictionary keys, unexpanded template syntax, duplicate canonical URLs, or stale Worker manifest data.
- A changed English pilot source whose German translation has not been reviewed against the new source-content hash.
- Missing local CSS/JS/image references and unexpected output changes outside the pilot's reviewed file list.

Human/browser checks cover complete translation quality, keyboard access, screen-reader labels after theme changes, initial consent visibility, saved preferences, disabled JavaScript, and blocked cookies. Run a whole-site 320px/1440px overflow regression pass before release, with additional 390px/768px checks on the pilot.

## Rollout and rollback

1. Merge PR 1 only after the byte-for-byte output comparison passes.
2. Publish the static pilot pages and metadata first. Confirm the new German URLs return 200 and links work before enabling new edge routes.
3. Deploy the reviewed Worker behavior and scoped routes. Then verify cookie persistence, direct URL behavior, cache headers, and the original app routing matrix on the live site.
4. Publish query-based switch links in coordination with the Worker release; their static fallback remains usable during rollout.
5. Make the structural validation check required after its first successful runs and confirm it is required in repository settings, not merely present in a workflow file.
6. If edge behavior fails, remove only the newly added studio routes or restore the previous Worker version. Preserve the existing app routes. If pilot templates fail, revert the pilot release while leaving the successful phase 2 shared header in place.

PRs 2 and 3 should be prepared together but deployed in this order. The PR numbers are implementation slices, not instructions to enable incomplete routing early. The validation workflow is introduced in PR 1; its full enforcement and release documentation are completed in PR 4.

## Definition of done

- Two additional fully translated page pairs are published: Studio and Support.
- The website still supports two languages, German and English; it now has eight published page pairs.
- A single registry defines the supported page mappings, and CI verifies HTML, sitemap, and Worker consistency.
- Existing English URLs, the six app pairs, language preferences, accessibility controls, and consent behavior pass regression checks.
- No page overflow or hidden language switch occurs at the tested viewport sizes.
- The pilot's German content has an identified reviewer, and its English source changes cannot silently bypass the localization checks.

## First implementation task

Start PR 1 with the data files, registry, manifest generator, and English-header compatibility path. Use the existing exact-output workflow as its merge gate. Do not begin by duplicating the full website into `/de/`.

## References

- Jekyll data files: https://jekyllrb.com/docs/datafiles/
- Jekyll front matter: https://jekyllrb.com/docs/front-matter/
- Google localized page annotations: https://developers.google.com/search/docs/specialty/international/localized-versions
- Google multilingual site guidance: https://developers.google.com/search/docs/specialty/international/managing-multi-regional-sites/

Jekyll supports JSON data and front matter without a custom localization plugin. Google's guidance favors distinct language URLs and reciprocal annotations, and cautions against translating only navigation while leaving the main content untranslated or automatically redirecting users away from their chosen language URL.
