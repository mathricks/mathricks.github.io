# Language preference Worker

Runs in front of GitHub Pages for eight German/English page pairs. The six
Zweitwohnung/Ferienwohnung pairs keep automatic selection at their German entry
URLs. Studio and Support save explicit choices without automatically redirecting
either their English or German URLs.

## Behavior

1. Only GET/HEAD page navigations can select a language.
2. A supported `?lang=en` or `?lang=de` on a registered page redirects to that
   page's chosen translation, saves the existing shared `lang` cookie, and removes
   `lang` while preserving other query parameters. The cookie remains host-only,
   `Secure; HttpOnly; SameSite=Lax`, with a one-year lifetime.
3. Manual Studio/Support URLs otherwise serve their named language, regardless of
   cookies or `Accept-Language`. They do not update a preference merely by being
   visited. Links between the German pilots stay German, and English stays English.
4. Automatic app entry URLs use the cookie, then browser language, then German.
   Explicit English app URLs stay English. Existing app paths, aliases and the
   original explicit-choice behavior on unmapped app pages remain unchanged.
5. Unregistered studio pages/assets, unsupported methods and non-navigations pass
   through. Invalid choices do not save a cookie. On automatic app entries, an
   invalid choice still leaves the existing automatic selection in effect.

The registry at `../../_data/localized-pages.json` supplies all eight groups and
policies. Run `node _scripts/generate-language-manifest.mjs` at the repository
root after changes; `--check` detects stale output. Canonical and hreflang URLs
remain query-free. Both pilot switch links use `?lang=` and work without JavaScript.
If the Worker is disabled or cookies are blocked, the requested static pilot page
still loads; persistence is the Worker-dependent part.

## Routes and cache behavior

`wrangler.toml` preserves the two existing app patterns and adds only:

- `mathricks.com/company/*`
- `mathricks.com/support/*`
- `mathricks.com/de/company/*`
- `mathricks.com/de/support/*`

Cloudflare requires the trailing wildcard to match URLs with query strings:
[route matching documentation](https://developers.cloudflare.com/workers/configuration/routing/routes/).
The Worker checks exact registered paths, so the necessary wildcard does not
activate preference handling on studio legal documents or support assets.

On 2026-12-24, the signed-in zone dashboard showed 13 existing routes. Only
`mathricks.com/zweitwohnung*` and `mathricks.com/ferienwohnung*` belonged to this
Worker; the other 11 did not overlap the four proposed section patterns. Recheck
before deployment and preserve all unrelated Workers. No routes were changed
while preparing this PR.

All redirects are same-origin, return 302, and carry `Cache-Control: private,
no-store`, `Vary: Accept-Language, Cookie`, and `X-Content-Type-Options: nosniff`.
Automatic German app entry responses also disable browser caching, preserving
existing Vary fields. Plain manual pilot pages keep origin caching because their
content never depends on cookies or browser language. Errors fall through to
GitHub Pages via `passThroughOnException`. There are no bindings or storage;
`workers.dev` and preview URLs remain disabled.

## Test

From the repository root:

```sh
npm test --prefix edge/language-redirect
node --test _scripts/tests/*.test.mjs
python3 _scripts/validate-localization.py
python3 -m unittest discover -s _scripts/tests -p 'test_*.py'
```

Tests cover all eight groups, both switch directions, GET/HEAD, regional headers,
conflicting preferences, query preservation, cookie attributes, cache headers,
no-cookie redirect completion, route scope and the six original app mappings.

## Staged release (not performed by this PR)

1. Recheck live routes and confirm all four deployed pilot URLs return 200. Save
   the current Worker version/deployment identifier for rollback.
2. Using the normal Wrangler login for the existing zone, deploy this PR's Worker
   and scoped routes from `edge/language-redirect` (`npx wrangler deploy`). Deploy
   the Worker **before** merging the query-link template into Pages. The already
   deployed static pilot links continue working during this stage.
3. Verify the matrix below using HTTP requests and a fresh browser session.
4. Merge the reviewed PR, wait for the Pages build, then verify actual switches
   at 320px and 1440px. A Pages merge alone does not deploy the Worker.

| Request/flow | Expected result |
| --- | --- |
| Any plain `/company/`, `/support/`, `/de/company/`, `/de/support/` with an opposite cookie/browser language | 200 in the URL's own language; no preference redirect or Set-Cookie |
| Either studio pair URL with `?lang=en` or `?lang=de` | 302 to that pair's selected URL; query removed; hardened cookie saved |
| `?lang=en&utm_source=test` on a German pilot | 302 to its English URL with `utm_source=test` retained |
| Follow either pilot switch without accepting the cookie | Chosen language loads without a bounce |
| Select EN on a pilot, then visit each German app entry | 302 to that app page's existing English URL |
| Select DE on a pilot, then visit each German app entry | German page stays German, even with an English browser |
| Any explicit English app URL with `lang=de` cookie | English page stays English |
| Studio legal page or `/support/styles.css?lang=de` | Origin response unchanged; no language cookie |
| POST/OPTIONS/non-navigation requests | Origin behavior unchanged |

For example, without changing browser preferences:

```sh
curl -sI -H 'Accept: text/html' -H 'Cookie: lang=de' https://mathricks.com/company/
curl -sI -H 'Accept: text/html' 'https://mathricks.com/de/company/?lang=en&utm_source=test'
curl -sI -H 'Accept: text/html' -H 'Cookie: lang=en' https://mathricks.com/ferienwohnung/support/
```

## Rollback

Remove only the four new section routes (or restore the saved pre-release Worker
version), preserving the two existing app routes and all unrelated Workers. The
pilot query links still load their explicit static translation without persistence.
Revert the query-link template if returning to query-free pilot URLs is desired.
Do not delete the whole Worker or disable the original app routes for a pilot-only
rollback. Confirm the original app matrix after any rollback.
