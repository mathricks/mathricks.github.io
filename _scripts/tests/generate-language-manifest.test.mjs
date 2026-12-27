import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, mkdir, readFile, writeFile, copyFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { generateManifest } from '../generate-language-manifest.mjs';

const registryURL = new URL('../../_data/localized-pages.json', import.meta.url);
const registry = JSON.parse(await readFile(registryURL, 'utf8'));

test('preserves all six previously deployed Worker page groups exactly', async () => {
  const generated = await import('data:text/javascript,' + encodeURIComponent(generateManifest(registry)));
  const automatic = generated.PAGE_GROUPS.filter((group) => group.redirect === 'automatic');
  assert.deepEqual(automatic.map(({ default: language, alt }) => ({ default: language, alt })), [
    { default: 'de', alt: { de: '/zweitwohnung/', en: '/zweitwohnung/en/' } },
    { default: 'de', alt: { de: '/zweitwohnung/support/', en: '/zweitwohnung/en/support/' } },
    { default: 'de', alt: { de: '/zweitwohnung/changelog/', en: '/zweitwohnung/en/changelog/' } },
    { default: 'de', alt: { de: '/ferienwohnung/', en: '/ferienwohnung/en/' } },
    { default: 'de', alt: { de: '/ferienwohnung/support/', en: '/ferienwohnung/en/support/' } },
    { default: 'de', alt: { de: '/ferienwohnung/changelog/', en: '/ferienwohnung/en/changelog/' } },
  ]);
});

for (const [name, mutate] of [
  ['unknown language', (data) => { data.languages.push('fr'); }],
  ['duplicate page ID', (data) => { data.pages[1].id = data.pages[0].id; }],
  ['duplicate path', (data) => { data.pages[1].locales.en = data.pages[0].locales.en; }],
  ['missing default', (data) => { data.pages[0].default = 'fr'; }],
  ['unsafe path', (data) => { data.pages[0].locales.en = '//other.example/'; }],
  ['unsupported policy', (data) => { data.pages[0].redirect = 'unknown'; }],
]) {
  test(`rejects ${name} instead of generating an unsafe or misleading manifest`, () => {
    const data = structuredClone(registry);
    mutate(data);
    assert.throws(() => generateManifest(data));
  });
}

test('manual studio pairs carry an explicit manual policy in the Worker manifest', async () => {
  const generated = await import('data:text/javascript,' + encodeURIComponent(generateManifest(registry)));
  assert.equal(generated.PAGE_GROUPS.length, 8);
  assert.deepEqual(generated.PAGE_GROUPS.filter((group) => group.redirect === 'manual'), [
    { default: 'en', redirect: 'manual', alt: { en: '/company/', de: '/de/company/' } },
    { default: 'en', redirect: 'manual', alt: { en: '/support/', de: '/de/support/' } },
  ]);
});

test('check mode rejects missing and stale output and accepts regenerated output', async (context) => {
  const root = await mkdtemp(join(tmpdir(), 'mathricks-manifest-'));
  context.after(() => rm(root, { recursive: true, force: true }));
  await Promise.all(['_data', '_scripts', 'edge/language-redirect/src'].map((path) => mkdir(join(root, path), { recursive: true })));
  await copyFile(registryURL, join(root, '_data/localized-pages.json'));
  const script = join(root, '_scripts/generate-language-manifest.mjs');
  await copyFile(new URL('../generate-language-manifest.mjs', import.meta.url), script);
  const check = () => spawnSync(process.execPath, [script, '--check'], { encoding: 'utf8' });
  assert.notEqual(check().status, 0, 'missing output must fail');
  assert.equal(spawnSync(process.execPath, [script]).status, 0);
  assert.equal(check().status, 0);
  await writeFile(join(root, 'edge/language-redirect/src/manifest.js'), '// stale\n');
  assert.notEqual(check().status, 0, 'stale output must fail');
});

test('direct defaults preserve the deployed Worker manifest', () => {
  const data = structuredClone(registry);
  data.pages.find((page) => page.id === 'studio').switch_mode = 'direct';
  assert.equal(generateManifest(data), generateManifest(registry));
});

test('maps each selection path to its own registered page and language', async () => {
  const generated = await import('data:text/javascript,' + encodeURIComponent(generateManifest(registry)));
  assert.deepEqual(generated.SELECTION_PATHS, {
    '/language/home/en/': { language: 'en', target: '/' },
    '/language/home/de/': { language: 'de', target: '/de/' },
    '/language/apps/en/': { language: 'en', target: '/apps.html' },
    '/language/apps/de/': { language: 'de', target: '/de/apps/' },
    '/language/games/en/': { language: 'en', target: '/games.html' },
    '/language/games/de/': { language: 'de', target: '/de/games/' },
  });
});

test('activating selector switches needs no Worker change', () => {
  const data = structuredClone(registry);
  for (const page of data.pages) if (page.selection_paths) page.switch_mode = 'selector';
  assert.equal(generateManifest(data), generateManifest(registry));
});

for (const [name, mutate] of [
  ['unknown switch mode', (page) => { page.switch_mode = 'unknown'; }],
  ['null switch mode', (page) => { page.switch_mode = null; }],
  ['missing selector map', (page) => { delete page.selection_paths; }],
  ['null selector map', (page) => { page.selection_paths = null; }],
  ['missing selector language', (page) => { delete page.selection_paths.de; }],
  ['unknown selector language', (page) => { page.selection_paths.fr = '/language/studio/fr/'; }],
  ['external selector', (page) => { page.selection_paths.de = 'https://other.example/'; }],
  ['query selector', (page) => { page.selection_paths.de += '?lang=de'; }],
  ['wrong group selector', (page) => { page.selection_paths.de = '/language/support/de/'; }],
  ['wrong language selector', (page) => { page.selection_paths.de = '/language/studio/en/'; }],
  ['canonical collision', (page) => { page.selection_paths.de = '/de/company/'; }],
  ['alias collision', (page) => { page.selection_paths.de = '/zweitwohnung/changelog/en/'; }],
  ['direct selector map', (page) => { page.switch_mode = 'direct'; }],
  ['automatic selector policy', (page) => { page.redirect = 'automatic'; }],
]) {
  test(`rejects ${name}`, () => {
    const data = structuredClone(registry);
    const page = data.pages.find((page) => page.id === 'studio');
    page.switch_mode = 'selector';
    page.selection_paths = { en: '/language/studio/en/', de: '/language/studio/de/' };
    mutate(page);
    assert.throws(() => generateManifest(data));
  });
}
