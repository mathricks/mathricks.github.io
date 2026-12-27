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
    return (!page.switch_mode || page.switch_mode === 'direct')
      ? { default: page.default, redirect: page.redirect, alt: locales } : null;
  });
  // Each selection path maps to one registered page and language. Declared paths
  // are generated in static mode too, so the Worker can ship before the switches.
  const selectionPaths = {};
  const occupied = new Set(paths);
  for (const page of registry.pages) {
    for (const alias of Object.keys(page.aliases ?? {})) {
      if (!pathPattern.test(alias) || occupied.has(alias)) throw new Error(`Invalid alias: ${alias}`);
      occupied.add(alias);
    }
  }
  for (const page of registry.pages) {
    const mode = page.switch_mode ?? 'direct';
    if (!['direct', 'static', 'selector'].includes(mode) || page.switch_mode === null ||
        (mode !== 'direct' && page.redirect !== 'manual')) {
      throw new Error(`Invalid switch mode for ${page.id}`);
    }
    if (mode === 'selector' && !Object.hasOwn(page, 'selection_paths')) {
      throw new Error(`Missing selection paths for ${page.id}`);
    }
    if (!Object.hasOwn(page, 'selection_paths')) continue;
    const selections = page.selection_paths;
    if (mode === 'direct' || !selections || typeof selections !== 'object' || Array.isArray(selections) ||
        Object.keys(selections).length !== 2 || !Object.keys(selections).every((lang) => registry.languages.includes(lang))) {
      throw new Error(`Invalid selection paths for ${page.id}`);
    }
    for (const [language, path] of Object.entries(selections)) {
      if (typeof path !== 'string' || occupied.has(path) || path !== `/language/${page.id}/${language}/`) {
        throw new Error(`Invalid or duplicate selection path: ${path}`);
      }
      occupied.add(path);
      selectionPaths[path] = { language, target: page.locales[language] };
    }
  }
  return '// Generated from _data/localized-pages.json. Do not edit by hand.\n' +
    '// Run: node _scripts/generate-language-manifest.mjs\n' +
    '// Aliases stay with GitHub Pages; only canonical paths enter the Worker.\n' +
    '// Manual groups save explicit choices but never negotiate a language.\n' +
    `export const PAGE_GROUPS = ${JSON.stringify(groups.filter(Boolean), null, 2)};\n\n` +
    '// Exact selection path -> saved language and canonical destination.\n' +
    `export const SELECTION_PATHS = ${JSON.stringify(selectionPaths, null, 2)};\n`;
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
