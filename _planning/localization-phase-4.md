# Phase 4: German discovery pages

Status: PRs 1–3 merged and the preference endpoint deployed and verified; PR 4 activation prepared for review. Phase 3 is complete through PR #14: eight
German/English page pairs are published, preference persistence is deployed, and
Localization validation is required on main. The scope and sequence below define the next implementation phase.

## Outcome and scope

Complete the German discovery journey from the homepage through Apps/Games to
Studio, Support, and the existing German app pages. Add three page pairs, bringing
the total to eleven while retaining exactly two supported languages.

| Page | Existing English URL | New German URL |
| --- | --- | --- |
| Home | `/` | `/de/` |
| Apps | `/apps.html` | `/de/apps/` |
| Games | `/games.html` | `/de/games/` |

Keep all existing URLs and the six German-first app pairs. Use manual selection
for the three new pairs: a direct URL always serves its named language. German
headers, logos, footer Home links, and catalog navigation use German destinations
where published translations exist. Product detail pages, stories, Notes/blog
articles, and legal documents remain in their current language and are labeled
as English-only when linked from German pages. Product names remain unchanged.

Do not add another language, automatic homepage negotiation, translated legal
text, or a full product-detail translation program in this phase.

## Important architecture decisions

### Keep root routing narrow

The homepage introduces a constraint the Studio/Support pilot did not have.
Cloudflare route matching includes query strings; matching `/?lang=en` with a
trailing wildcard would require a site-wide route. Do not add that route.

Use a dedicated selection route for the three new pairs:

- One additional Worker pattern: `mathricks.com/language/*`, subject to a fresh
  live route-conflict check before deployment.
- Six explicit selector paths, such as `/language/home/en/`,
  `/language/home/de/`, `/language/apps/en/`, and the corresponding Games paths.
- Resolve each selector to a registered page ID and supported locale. No arbitrary
  return URL or redirect destination is accepted. GET/HEAD navigations save the
  existing hardened cookie and redirect to the registry's canonical destination.
- Keep unrelated query parameters and the existing private/no-store redirect
  headers. Unknown selectors/languages and unsupported requests do not save a choice.
- Publish a script-free static fallback at each selector path, with a canonical
  URL, noindex, meta refresh, and an accessible continuation link to its translation.
  The same switch still reaches the correct page if the Worker is unavailable.
- Selector paths are not additional translations and never appear as hreflang
  targets or sitemap translations.

Keep the original app routes and the existing Studio/Support routes and switches
unchanged. No migration of old bookmarks or language-query links is necessary.
Ordinary home/catalog requests need no new Worker interception.

Reference: [Cloudflare route matching](https://developers.cloudflare.com/workers/configuration/routing/routes/).

### Make staged publication explicit

Extend the registry with a switch mode separate from the redirect policy:
`static`, `direct`, or `selector`, plus optional per-locale selection paths.
Existing groups retain their current direct-switch behavior by default. New pairs
start in static mode, using ordinary paired URLs until selection is deployed.

The validator must distinguish the switch action from its resolved translation:
each action must resolve to the same page ID and chosen locale. Canonicals,
alternates, and sitemap entries always refer to canonical pages. Missing fallback
pages, unknown destinations, duplicate selector paths, and incorrect language
choices fail CI.

### Handle the homepage's runtime text

Reuse the localized shell but support page-specific styles, scripts, and structured
metadata. Preserve the homepage carousel, rocket controls, app previews, QR codes,
and English content. Audit nested-page resource paths; `js/main.js` is currently
relative and must resolve correctly from `/de/`.

Use a page-specific English/German dictionary, separate from the common UI payload,
for canvas messages, restart instructions, slider labels, QR descriptions, and
other runtime text. Serialize it safely and render translations as text. Extend
translation source baselines to cover English page-specific strings and localized
structured-data text, so those edits also require German review.

Give `js/theme.js` sole ownership of theme controls: `js/main.js` currently has
another theme initialization/listener block. Also select one reveal controller
rather than initializing both the home observer and the shared observer. Preserve
reduced-motion behavior and the no-script visibility fallback. Reuse existing
media; review any embedded English text separately from surrounding German copy.

## Implementation sequence

| PR | Concrete changes | Acceptance before moving on |
| --- | --- | --- |
| 1 — Shared foundation | Add switch-mode/selection-path validation and fallback-layout support; prepare shell hooks for home assets/metadata and locale-aware Home destinations. Existing page output and routing remain unchanged. | Existing 73 tests remain green; add negative schema/selector tests; full Jekyll base/head comparison passes. No new translated URLs advertised or Worker deployment needed. |
| 2 — German discovery pages | Migrate the three English pages to the shared shell and add their complete German counterparts. Register home/apps/games as manual pairs in static-switch mode. Add reviewed copy, localized metadata/structured data, home runtime strings, root-relative assets, source baselines, and locale-aware header/footer/catalog links. Consolidate home theme/reveal ownership. | Eleven valid pairs; no partial translations or missing assets; German copy reviewed before publication; carousel, game controls, QR fallback, consent, themes and no-script content work. Existing eight pairs regress cleanly. Publish these static destinations first. |
| 3 — Selector service and fallbacks | Publish the six static selection fallback pages; generate the selector map from the registry; add Worker handling and the one scoped route. Leave published discovery switches in static mode. Document deploy/rollback checks. | Both requested locales resolve correctly for all three pairs; no open-ended destinations; cookie/query/cache/no-cookie tests pass; original eight-pair behavior is preserved. After fallback pages are live, deploy and probe the reviewed Worker before activating UI selector links. |
| 4 — Activate and verify | Set the three new groups to selector-switch mode; finalize German discovery navigation and run the complete release regression. Update the runbook and coverage record. | Live switches persist both choices; direct URLs never negotiate; all eleven pairs and the six automatic app entries pass at mobile/desktop widths. Required Localization validation passes on the latest commit. |

These are implementation slices, not GitHub PR numbers. Publish each slice in
order using the existing release runbook.

## Link and content rules

- Translate the entire new page: body copy, headings, buttons, alt/title text,
  navigation, footer, browser/social descriptions and relevant runtime labels.
- Keep German links within the translated studio journey. Remove an English-only
  label only when that exact destination has a published German translation.
- For Zweitwohnung/Ferienwohnung, follow the existing Support-page convention:
  German links explicitly select `?lang=de`; English links use the explicit `/en/`
  path. A conflicting saved preference must not unexpectedly change the destination.
- Preserve App Store URLs, product identities, source facts, and existing download
  tracking/consent behavior. Do not invent localized product availability.
- Do not use a language switch to send visitors to a different page or present an
  English product detail page as a German translation.

## Verification and release

1. Run the required data, generated-file, browser-script syntax, unit/Worker and
   real Jekyll/built-output checks. Keep the required check name unchanged.
2. Test the six new canonical pages at 320, 390, 768 and 1440px. Both switches and
   all header controls must remain reachable, with no horizontal page overflow.
3. Exercise both switch directions on all eleven pairs, including active-language
   markers, keyboard activation, browser Back, direct URLs with conflicting
   cookies/browser languages, and query preservation.
4. Verify the three new pairs with JavaScript disabled, without accepting the
   preference cookie, and with the Worker disabled. Static selector fallbacks must
   reach the correct translation; persistence is the only Worker-dependent part.
5. Save EN and DE on each new discovery pair, then visit all six German app entries.
   Verify the existing negotiation matrix and explicit English app URLs. Recheck
   Studio/Support manual behavior and old language-query links.
6. Check home carousel/canvas labels, touch/keyboard controls, theme changes,
   consent visibility, QR fallback and reduced motion. Do not accept optional
   analytics just to test layout.
7. Repeat the whole built-site 320px/1440px overflow pass. Review output differences
   against the intended page/asset changes; use exact-output comparison for PR 1.
8. Recheck live routes and existing destination availability at deployment time.
   Publish static pages/fallbacks, deploy and verify the selector Worker, then
   publish dependent selector links. Verify production again after each stage.

Rollback remains scoped: disable only the new selector route or restore its
verified previous Worker version, preserving all existing routes. Published
selector fallback pages keep language navigation usable without persistence.
Revert selector activation to static links if needed. Roll back page/template
changes separately through the required gate.

## Completion and handoff

Done means eleven reviewed German/English pairs, a German Home → Apps/Games →
Studio/Support journey, no automatic studio redirects, unchanged existing app
routing, and a passing required gate plus documented browser/live verification.

Public PR descriptions stay short: behavior, concise validation and any material
limitation. Keep deployment/version identifiers and rollback records in private
release notes. PR 2 builds on the merged foundation. Selector dispatch and preference
persistence for discovery pages remain in the subsequent implementation slices.


## PR 1 foundation contract

`switch_mode` is optional and defaults to `direct`, preserving the existing
canonical URL plus `?lang=…` switch links. `static` uses canonical URLs without a
query. `selector` uses `selection_paths`, a complete `en`/`de` map with exact
`/language/<page-id>/<locale>/` paths. Only manual groups can use static/selector
modes; automatic app groups retain direct switches. Selection paths cannot collide
with canonicals, aliases, or other actions. The deployed Worker manifest remains
unchanged by these frontend staging fields until PR 3 adds selector dispatch.

Static groups may declare selection paths to stage fallbacks before activating
selector links. Every declared path must have an otherwise empty source file:

```yaml
---
layout: language-selection
lang: de
localization_id: home
---
```

The fallback layout derives its destination from that group's canonical locale;
there is no destination override. Validation checks its rendered language,
identity, canonical, noindex, zero-delay refresh, script-free output, and visible
continuation link. Selection paths are excluded from sitemap entries/alternates;
canonical page alternates continue to use only canonical translations. No actual
selector pages or registry selection paths are published in PR 1.

The shared shell retains `styles` and adds optional `scripts` (deferred, ordered
after shared site initialization) and `structured_data` (a JSON object serialized
with `<` escaped). Use root-relative asset paths. Page-specific runtime dictionaries
and English source-hash coverage are part of PR 2, before these hooks carry
translated content. Existing common UI dictionaries stay unchanged. Header logos
and footer Home links resolve the registered `home` locale once that pair is
published; until then they retain `/` and the existing English-only footer label.


## PR 2 implementation

Home, Apps and Games now use the localized shell with complete German sources,
reciprocal metadata, sitemap alternates and reviewed English source hashes. The
three new groups use static switches. Canonical discovery paths stay outside the
Worker's generated direct-switch map, which remains byte-identical to the existing
eight groups. No routes or selector endpoints are added by this PR.

Home copy in `_data/pages/home/<locale>.json` supplies localized runtime labels
and Organization structured data. The English payload participates in the source
hash alongside body text and metadata; CI validates the rendered payloads separately
from common UI strings. The shared theme and reveal scripts own those controls.
Home retains its slider, keyboard/pointer rocket controls, previews and App Store
links. Interactive features initialize before the optional QR CDN; QR generation has a static localized continuation link when its
CDN or scripts are unavailable. Reduced motion stops automatic slide rotation. Home script/style URLs are versioned
to avoid mixing the new pages with previously cached home assets.
Existing English artwork and gameplay media are reused; untranslated product
pages and stories are explicitly marked on German pages. Translation does not
imply that a linked product or its embedded game UI is available in German.


PR 2 verification: 113 tests pass (52 validator, 26 generator, three home-runtime, 32 Worker), plus
source/generated-file/script checks and the real Jekyll/built-output gate. The
209-file preview comparison adds only the three German discovery pages and changes
the three English discovery pages, two German pilot navigation/footer outputs,
home script/style and sitemap. The theme's SECURITY.html revision cache key is
normalized; product pages and all other assets are unchanged.

Chrome testing covers all six new/migrated pages at 320/390/768/1440px, all eleven
pairs in both switch directions at 320/1440px (44 transitions), keyboard selection
and Back, and all 87 non-redirect HTML pages at 320/1440px (174 overflow checks).
A cramped mobile hero title was fixed by stacking the icon above the heading.
Shared light/dark/monochrome controls, three carousel slides, mobile/desktop rocket
controls and restart, localized game-over/HUD copy, muted previews and five QR
codes were checked. With the optional CDN blocked and Worker absent, the five
localized App Store continuation links work. Native Chrome no-script testing
confirmed visible Home/Apps/Games content and both switch directions at 320px;
reduced-motion emulation stops auto-rotation and preview loading. Debugging and
viewport overrides were restored. Tests use resized Chrome, not physical devices.

Static discovery switches leave saved app preferences intact. German property-app
catalog links explicitly select German; English links name the English URL.
No merge, site deployment, Worker deployment or routing change was performed.


## PR 3 implementation

The registry declares selection paths for Home, Apps and Games, and the generator
emits them as an exact path map for the Worker. Six static fallback pages use the
existing layout. The only new route is `mathricks.com/language/*`. Switches remain
static, and activating them in PR 4 leaves the generated Worker map unchanged.

Preloads of an explicit choice are refused with an uncacheable 503, for both the
new paths and the existing `?lang=` links. Passing them through could let a click
reuse the preloaded page without saving the choice.

Release order: publish the fallbacks, deploy and verify the Worker, then PR 4.

## PR 4 implementation

Home, Apps and Games now use selector switches, so a language chosen there also
applies to the property-app pages. The generated Worker map and routes are
unchanged; no Worker deployment is needed. Without cookies or the Worker, the
fallback pages still open the chosen translation.

To undo the activation alone, set the three groups back to `static`.
