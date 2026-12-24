# Localization release runbook

## Required validation

Before merging, confirm that **Localization validation** has passed on the PR's
latest commit and that the branch is up to date. In Settings → Rules → Rulesets,
the active main-branch rule must require that exact check from GitHub Actions.
Do not rename the job or introduce path filters without updating and verifying
the rule. Merge-group runs use the same gate. No new approval count is required.

Run from the repository root:

```sh
python3 _scripts/validate-localization.py
node _scripts/generate-language-manifest.mjs --check
python3 _scripts/update-localized-sitemap.py --check
python3 -m unittest discover -s _scripts/tests -p 'test_*.py'
node --test _scripts/tests/*.test.mjs
npm test --prefix edge/language-redirect
```

CI also builds with the pinned GitHub Pages builder and runs:

```sh
python3 _scripts/validate-localization.py --site _site
```

For refactors promising identical published output, add `[no-output-change]` to
the PR title. Its base/head comparison supplements the required structural gate.

## Regression checklist

- Enumerate the built site's HTML pages; check all at 320px and 1440px for page
  overflow. Treat redirect aliases separately and verify their destinations.
- Check the four pilot pages additionally at 390px and 768px. Confirm both
  switches are visible, active-language markers match, and keyboard activation works.
- Exercise EN→DE→EN on all eight page pairs. Check canonicals, reciprocal
  alternates, x-defaults, sitemap entries and local asset references.
- Save each language on Studio/Support, then visit all six German app entries.
  They must honor the saved choice. Explicit English app URLs stay English.
- Direct English/German studio URLs stay in their named language despite a
  conflicting preference or browser language. German pilot navigation stays German.
- Verify query preservation, cookie/redirect/cache headers, invalid choices,
  unsupported methods, and unrelated-path pass-through with Worker tests.
- Verify pilot switches with JavaScript disabled and without accepting the
  preference cookie. With the Worker disabled, links must still load the selected
  static translation. Check initial consent and localized theme labels as well.
- Inspect any overflow visually before classifying it; measure again after fixes.
  Record actual coverage and limitations, not a blanket claim about untested devices.

## Deployment order

1. Review the German copy and source baseline, pass the gate, and confirm the
   intended static destinations are already published. A new translation must
   ship before it is added to active edge routing.
2. Recheck the signed-in Cloudflare route inventory for conflicts. Preserve the
   existing app routes and all unrelated Workers. Record the last known-good
   Worker version and site commit in private release notes.
3. If Worker behavior or routes changed, deploy that reviewed Worker first using
   the normal authenticated Wrangler flow. Verify manual choices, cookie/query
   behavior and all six app pairs before publishing dependent switch links.
4. Merge the reviewed site PR and wait for the Pages deployment to succeed.
   Merging the site does not deploy the Worker. Documentation/validator-only
   changes require no Worker deployment.
5. Verify the live pilot switches and saved preferences at 320px and 1440px,
   including app routing. Check all translated URLs return 200 and that internal
   folders are not published. Record a short outcome in the PR.

## Rollback

For an edge regression, restore the privately recorded, verified Worker version
through the authenticated dashboard or normal Wrangler rollback flow. Verify the
app routing matrix immediately afterward. Version rollback does not substitute
for route review: remove only the four studio section routes if disabling pilot
persistence, preserving the original app routes and unrelated Workers. Static
pilot switches continue to load their named translation without persistence.

For a site/template regression, revert the affected site commit through a PR,
pass the same gate and wait for Pages to rebuild. Verify the live page pairs and
assets again. Prefer a scoped revert; do not remove previously working app
translations or disable the merge gate to ship a fix.

## Public communication and private records

Keep public PR descriptions to behavior, concise validation and any material
limitation. Link to CI instead of pasting logs. Do not post credentials, cookies,
account/zone identifiers, deployment/version IDs, or private rollback records.
A Worker version ID is a reference rather than a credential, but it does not help
most reviewers. Look up deployment history in the authenticated service when needed.

Use a private release record or ignored `.local-release/` folder for local
operational notes. Never add that folder to the published site. Editing a public
comment is housekeeping, not credential revocation; report and rotate an actual
exposed secret through the private incident process.

## PR 4 verification

Results are recorded here after the final build and regression pass. Branch-rule
enforcement is verified in repository settings, not inferred from passing CI.
