# Language redirect (Cloudflare Worker)

Sends visitors of a multilingual page to their language before the request
reaches GitHub Pages. Phase 1 covers only Zweitwohnung and Ferienwohnung
(German default, English under `/en/`). They stay German and English only.

How it decides, in order:

1. Only `GET`/`HEAD` page navigations are looked at. Everything else passes
   through untouched.
2. `?lang=de` or `?lang=en` (the language switcher's links) stores the choice
   in a `lang` cookie (`Secure; HttpOnly; SameSite=Lax`, one year) and
   redirects to that language's page without the parameter.
3. Only a page's x-default URL (the German one) can redirect. `/en/` URLs are
   always served as they are.
4. There, the language is the `lang` cookie, else the best match from the
   browser's `Accept-Language`, else German.

Pages are registered in [`../../_data/localized-pages.json`](../../_data/localized-pages.json).
[`src/manifest.js`](src/manifest.js) is generated from that registry. From the
repository root, run `node _scripts/generate-language-manifest.mjs` after editing
it. `--check` detects missing or stale generated output. The localization
validator checks the registry against page `hreflang` tags and `sitemap.xml`.
The Studio/Support pilot groups use manual selection through static URLs and are
intentionally excluded from this Worker's generated groups and routes.

## Security properties

- Redirects go only to paths from the manifest, or to the requested path with
  `lang` removed, always on the request's own origin. No open redirect.
- Cookie and `?lang` values are checked against the supported languages.
  Anything else is ignored. `Accept-Language` is length-limited and
  strictly parsed.
- German entry-page responses carry `Cache-Control: private, no-store` and
  vary on `Accept-Language` and `Cookie`, preserving existing `Vary` fields.
  This ensures a cached page cannot bypass a changed language preference.
  Other origin responses are returned unchanged. Redirects also carry
  `Cache-Control: private, no-store`, `Vary: Accept-Language, Cookie` and
  `X-Content-Type-Options: nosniff`.
- On any error the request falls through to GitHub Pages
  (`passThroughOnException`).
- No secrets, bindings, storage or outgoing calls. No `*.workers.dev` or
  preview URL: the code runs only on the two routes in `wrangler.toml`.

## Test

```bash
npm test
```

Uses Node's built-in test runner. No dependencies to install.

## Deploy

Needs a Cloudflare login with access to the `mathricks.com` zone.

```bash
npx wrangler login
```

```bash
npx wrangler deploy
```

Then check the live behaviour:

```bash
curl -sI -H 'Accept: text/html' -H 'Accept-Language: en-US,en;q=0.9' https://mathricks.com/zweitwohnung/ | grep -iE '^(HTTP|location|cache-control)'
```

Expect a `302` to `/zweitwohnung/en/`. With `-H 'Cookie: lang=de'` added,
expect a `200`. Also check that `https://mathricks.com/edge/language-redirect/README.md`
returns `404` (the folder is excluded from the GitHub Pages build).

To roll back, remove the Worker's routes in the Cloudflare dashboard, or run
`npx wrangler delete`. The site keeps working without it; the switcher's
`?lang=` links then just load the page.
