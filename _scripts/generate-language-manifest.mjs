import { readFile, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { resolve } from 'node:path';
import { realpathSync } from 'node:fs';

const root = new URL('../', import.meta.url);
const registryURL = new URL('_data/localized-pages.json', root);
const manifestURL = new URL('edge/language-redirect/src/manifest.js', root);
const pathPattern = /^\/(?:[a-z0-9-]+\/)*(?:[a-z0-9-]+\.html)?$/;

export function generateManifest(registry) {
  if (registry.version !== 1 || !Array.isArray(registry.languages) ||
      registry.languages.length !== 2 || new Set(registry.languages).size !== 2 ||
      !registry.languages.every((language) => ['en', 'de'].includes(language)) ||
      !Array.isArray(registry.pages) || registry.pages.length === 0) {
    throw new Error('Expected registry version 1 with en/de languages and published pages.');
  }
  const ids = new Set();
  const paths = new Set();
  const groups = registry.pages.map((page) => {
    if (typeof page.id !== 'string' || !/^[a-z0-9-]+$/.test(page.id) || ids.has(page.id)) {
      throw new Error(`Invalid or duplicate page ID: ${page.id}`);
    }
    ids.add(page.id);
    if (!['automatic', 'manual'].includes(page.redirect)) {
      throw new Error(`Worker does not yet support redirect policy for ${page.id}: ${page.redirect}`);
    }
    const locales = page.locales;
    if (!locales || typeof locales !== 'object' || Array.isArray(locales) ||
        Object.keys(locales).length !== 2 ||
        !Object.keys(locales).every((language) => registry.languages.includes(language)) ||
        !Object.hasOwn(locales, page.default)) {
      throw new Error(`Invalid languages or default for ${page.id}`);
    }
    for (const path of Object.values(locales)) {
      if (typeof path !== 'string' || !pathPattern.test(path) || paths.has(path)) {
        throw new Error(`Unsafe or duplicate canonical path: ${path}`);
      }
      paths.add(path);
    }
    // Manual studio pairs are served statically until PR 3 adds preference routes.
    return page.redirect === 'automatic' ? { default: page.default, alt: locales } : null;
  }).filter(Boolean);
  return '// Generated from _data/localized-pages.json. Do not edit by hand.\n' +
    '// Run: node _scripts/generate-language-manifest.mjs\n' +
    '// Aliases stay with GitHub Pages; only canonical paths enter the Worker.\n' +
    '// Manual-selection groups remain static and are not routed through this Worker.\n' +
    `export const PAGE_GROUPS = ${JSON.stringify(groups, null, 2)};\n`;
}

async function main() {
  if (process.argv.slice(2).some((arg) => arg !== '--check')) {
    throw new Error('Usage: node _scripts/generate-language-manifest.mjs [--check]');
  }
  const generated = generateManifest(JSON.parse(await readFile(registryURL, 'utf8')));
  if (process.argv.includes('--check')) {
    let existing;
    try { existing = await readFile(manifestURL, 'utf8'); } catch { /* Missing output is stale. */ }
    if (existing !== generated) {
      throw new Error('Worker manifest is missing or stale. Run node _scripts/generate-language-manifest.mjs');
    }
    console.log('Worker manifest matches the page registry.');
  } else {
    await writeFile(manifestURL, generated);
    console.log('Generated edge/language-redirect/src/manifest.js');
  }
}

if (process.argv[1] && realpathSync(resolve(process.argv[1])) === fileURLToPath(import.meta.url)) {
  main().catch((error) => { console.error(error.message); process.exitCode = 1; });
}
