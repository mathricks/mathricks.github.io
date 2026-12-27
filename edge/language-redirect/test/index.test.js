import { test } from 'node:test';
import assert from 'node:assert/strict';
import worker, {
  decide,
  parseAcceptLanguage,
  pickFromAcceptLanguage,
  readLanguageCookie,
} from '../src/index.js';
import { PAGE_GROUPS, SELECTION_PATHS } from '../src/manifest.js';
import { readFileSync } from 'node:fs';

const ORIGIN = 'https://mathricks.com';

function page(path, headers = {}, method = 'GET') {
  return new Request(ORIGIN + path, {
    method,
    headers: { 'Sec-Fetch-Mode': 'navigate', Accept: 'text/html', ...headers },
  });
}

function expectRedirect(response, location) {
  assert.ok(response, 'expected a redirect');
  assert.equal(response.status, 302);
  assert.equal(response.headers.get('Location'), ORIGIN + location);
  assert.equal(response.headers.get('Cache-Control'), 'private, no-store');
  assert.equal(response.headers.get('Vary'), 'Accept-Language, Cookie');
  assert.equal(response.headers.get('X-Content-Type-Options'), 'nosniff');
}

// --- Accept-Language parsing -------------------------------------------------

test('orders languages by quality, then by position', () => {
  const tags = parseAcceptLanguage('fr;q=0.5, en-US, de;q=0.9, *;q=0.1').map((e) => e.tag);
  assert.deepEqual(tags, ['en-us', 'de', 'fr']);
});

test('drops q=0, wildcards, malformed tags and malformed q values', () => {
  const tags = parseAcceptLanguage('de;q=0, *, <script>, en;q=2, fr;q=abc, tr').map((e) => e.tag);
  assert.deepEqual(tags, ['tr']);
});

test('ignores oversized headers', () => {
  assert.deepEqual(parseAcceptLanguage('de,'.repeat(300)), []);
});

test('falls back from regional tags to the base language', () => {
  assert.equal(pickFromAcceptLanguage('de-CH,fr;q=0.8', ['de', 'en']), 'de');
  assert.equal(pickFromAcceptLanguage('fr-FR,en-GB;q=0.7', ['de', 'en']), 'en');
  assert.equal(pickFromAcceptLanguage('fr-FR,it', ['de', 'en']), null);
});

test('reads only known values from the lang cookie', () => {
  assert.equal(readLanguageCookie('a=1; lang=EN; b=2'), 'en');
  assert.equal(readLanguageCookie('lang=xx'), null);
  assert.equal(readLanguageCookie('lang=de%0d%0aSet-Cookie:x'), null);
  assert.equal(readLanguageCookie('mylang=en'), null);
  assert.equal(readLanguageCookie(null), null);
});

// --- Redirect decisions --------------------------------------------------------

test('redirects an English browser from the German entry URL', () => {
  expectRedirect(decide(page('/zweitwohnung/', { 'Accept-Language': 'en-US,en;q=0.9' })), '/zweitwohnung/en/');
  expectRedirect(decide(page('/ferienwohnung/support/', { 'Accept-Language': 'en' })), '/ferienwohnung/en/support/');
});

test('keeps a German browser on the German entry URL', () => {
  assert.equal(decide(page('/zweitwohnung/', { 'Accept-Language': 'de-DE,de;q=0.9,en;q=0.8' })), null);
});

test('serves the default when no language matches or none is sent', () => {
  assert.equal(decide(page('/zweitwohnung/', { 'Accept-Language': 'fr-FR' })), null);
  assert.equal(decide(page('/zweitwohnung/')), null);
});

test('never redirects away from a language-specific URL', () => {
  assert.equal(decide(page('/zweitwohnung/en/', { 'Accept-Language': 'de' })), null);
  assert.equal(decide(page('/zweitwohnung/en/', { 'Accept-Language': 'de', Cookie: 'lang=de' })), null);
});

test('the lang cookie beats Accept-Language', () => {
  assert.equal(decide(page('/zweitwohnung/', { 'Accept-Language': 'en', Cookie: 'lang=de' })), null);
  expectRedirect(
    decide(page('/zweitwohnung/changelog/', { 'Accept-Language': 'de', Cookie: 'lang=en' })),
    '/zweitwohnung/en/changelog/',
  );
});

test('keeps other query parameters on a redirect', () => {
  expectRedirect(
    decide(page('/zweitwohnung/?utm_source=app&x=1', { 'Accept-Language': 'en' })),
    '/zweitwohnung/en/?utm_source=app&x=1',
  );
});

test('passes through pages that are not in the manifest', () => {
  assert.equal(decide(page('/zweitwohnung/privacy/', { 'Accept-Language': 'en' })), null);
  assert.equal(decide(page('/zweitwohnung/index.html', { 'Accept-Language': 'en' })), null);
  assert.equal(decide(page('/summit/', { 'Accept-Language': 'de' })), null);
});

test('passes through assets, non-navigations and other methods', () => {
  const english = { 'Accept-Language': 'en' };
  assert.equal(decide(page('/zweitwohnung/', { ...english, 'Sec-Fetch-Mode': 'no-cors' })), null);
  assert.equal(
    decide(new Request(ORIGIN + '/zweitwohnung/', { headers: { ...english, Accept: 'image/avif' } })),
    null,
  );
  assert.equal(decide(page('/zweitwohnung/', english, 'POST')), null);
  assert.equal(decide(page('/zweitwohnung/', english, 'OPTIONS')), null);
  expectRedirect(decide(page('/zweitwohnung/', english, 'HEAD')), '/zweitwohnung/en/');
});

// --- Language switcher (?lang=) -------------------------------------------------

test('?lang sets a hardened cookie and lands on that language without the parameter', () => {
  const response = decide(page('/zweitwohnung/?lang=de', { 'Accept-Language': 'en' }));
  expectRedirect(response, '/zweitwohnung/');
  assert.equal(
    response.headers.get('Set-Cookie'),
    'lang=de; Path=/; Max-Age=31536000; Secure; HttpOnly; SameSite=Lax',
  );
  expectRedirect(decide(page('/zweitwohnung/?lang=en')), '/zweitwohnung/en/');
  expectRedirect(decide(page('/ferienwohnung/en/changelog/?lang=de&a=b')), '/ferienwohnung/changelog/?a=b');
});

test('?lang on an unmapped app page preserves the original cookie-only behavior', () => {
  const response = decide(page('/zweitwohnung/privacy/?lang=en'));
  expectRedirect(response, '/zweitwohnung/privacy/');
  assert.match(response.headers.get('Set-Cookie'), /^lang=en;/);
});

test('an unknown ?lang value sets nothing', () => {
  assert.equal(decide(page('/zweitwohnung/?lang=xx')), null);
  const response = decide(page('/zweitwohnung/?lang=%0d%0aSet-Cookie:evil', { 'Accept-Language': 'en' }));
  expectRedirect(response, '/zweitwohnung/en/');
  assert.equal(response.headers.get('Set-Cookie'), null);
});

// --- Open-redirect safety ---------------------------------------------------------

test('every redirect stays on the request origin', () => {
  const paths = [
    '//evil.example/?lang=en',
    '/\\evil.example/?lang=en',
    '/zweitwohnung/?lang=en&next=https://evil.example',
    '/%2F%2Fevil.example/?lang=de',
  ];
  for (const path of paths) {
    const response = decide(page(path, { 'Accept-Language': 'en' }));
    if (response) assert.equal(new URL(response.headers.get('Location')).origin, ORIGIN, path);
  }
});

test('every manifest target is a same-site absolute path', () => {
  for (const group of PAGE_GROUPS) {
    assert.ok(group.alt[group.default], 'default language must have a URL');
    for (const path of Object.values(group.alt)) {
      assert.match(path, /^\/[a-z0-9\-/]+\/$/, path);
    }
  }
});

// --- Worker entry point -------------------------------------------------------

test('passes non-redirect requests to the origin untouched', async () => {
  const originResponse = new Response('page', { headers: { 'X-From': 'origin' } });
  let seen = null;
  const realFetch = globalThis.fetch;
  globalThis.fetch = async (request) => {
    seen = request;
    return originResponse;
  };
  try {
    const request = page('/zweitwohnung/en/');
    const ctx = { passThroughOnException() {} };
    const response = await worker.fetch(request, {}, ctx);
    assert.equal(response, originResponse);
    assert.equal(seen, request);
  } finally {
    globalThis.fetch = realFetch;
  }
});

test('enables pass-through on exceptions before doing anything', async () => {
  let enabled = false;
  const ctx = { passThroughOnException() { enabled = true; } };
  const response = await worker.fetch(page('/zweitwohnung/', { 'Accept-Language': 'en' }), {}, ctx);
  assert.ok(enabled);
  assert.equal(response.status, 302);
});

test('entry pages cannot be reused from browser cache after a language change', async () => {
  const realFetch = globalThis.fetch;
  try {
    for (const method of ['GET', 'HEAD']) {
      for (const mode of ['navigate', 'cors']) {
        const originResponse = new Response(method === 'HEAD' ? null : 'German page', {
          status: 200,
          headers: { 'Cache-Control': 'max-age=600', Vary: 'Accept-Encoding', 'X-From': 'origin' },
        });
        globalThis.fetch = async () => originResponse;
        const response = await worker.fetch(page('/zweitwohnung/', {
          'Accept-Language': 'en', Cookie: 'lang=de', 'Sec-Fetch-Mode': mode,
        }, method), {}, { passThroughOnException() {} });
        assert.equal(response.status, 200);
        assert.equal(response.headers.get('Cache-Control'), 'private, no-store');
        assert.equal(response.headers.get('Vary'), 'Accept-Encoding, Accept-Language, Cookie');
        assert.equal(response.headers.get('X-From'), 'origin');
        assert.equal(await response.text(), method === 'HEAD' ? '' : 'German page');
        assert.equal(originResponse.headers.get('Cache-Control'), 'max-age=600');
        if (mode === 'navigate') {
          expectRedirect(decide(page('/zweitwohnung/', { Cookie: 'lang=en' })), '/zweitwohnung/en/');
        }
      }
    }
  } finally {
    globalThis.fetch = realFetch;
  }
});

test('entry-page cache protection preserves wildcard and existing Vary fields', async () => {
  const realFetch = globalThis.fetch;
  try {
    for (const vary of ['*', 'Accept-Encoding, cookie, accept-language']) {
      globalThis.fetch = async () => new Response(null, { headers: { Vary: vary } });
      const response = await worker.fetch(page('/ferienwohnung/support/'), {}, { passThroughOnException() {} });
      assert.equal(response.headers.get('Vary'), vary);
    }
  } finally {
    globalThis.fetch = realFetch;
  }
});

// --- Studio/Support persistence and app regressions ---------------------------

test('every page pair saves either explicit choice from either URL on GET and HEAD', () => {
  assert.equal(PAGE_GROUPS.length, 8);
  for (const group of PAGE_GROUPS) {
    for (const source of Object.values(group.alt)) {
      for (const choice of ['de', 'en']) {
        for (const method of ['GET', 'HEAD']) {
          const opposite = choice === 'en' ? 'de' : 'en';
          const response = decide(page(source + '?utm_source=switch&lang=' + choice + '&tag=a&tag=b', {
            'Accept-Language': opposite + '-CH', Cookie: 'lang=' + opposite,
          }, method));
          expectRedirect(response, group.alt[choice] + '?utm_source=switch&tag=a&tag=b');
          assert.equal(response.headers.get('Set-Cookie'),
            `lang=${choice}; Path=/; Max-Age=31536000; Secure; HttpOnly; SameSite=Lax`);
          assert.equal(response.body, null);
        }
      }
    }
  }
});

test('direct studio URLs never negotiate from cookies or regional browser languages', () => {
  for (const group of PAGE_GROUPS.filter((group) => group.redirect === 'manual')) {
    for (const path of Object.values(group.alt)) {
      for (const cookie of ['', 'lang=en', 'lang=de', 'lang=xx']) {
        for (const accept of ['', 'en-GB,en;q=0.9', 'de-CH,de;q=0.9', 'fr-FR']) {
          for (const query of ['', '?utm_source=app', '?lang=xx', '?lang=', '?lang=%0d%0aevil']) {
            assert.equal(decide(page(path + query, { Cookie: cookie, 'Accept-Language': accept })), null, path);
          }
        }
      }
    }
  }
});

test('saved studio preference controls later app entries while studio URLs stay explicit', () => {
  const apps = PAGE_GROUPS.filter((group) => group.redirect === 'automatic');
  for (const manual of PAGE_GROUPS.filter((group) => group.redirect === 'manual')) {
    for (const choice of ['en', 'de']) {
      const selected = decide(page(manual.alt[choice] + '?lang=' + choice));
      const cookie = selected.headers.get('Set-Cookie').split(';')[0];
      for (const group of apps) {
        const request = page(group.alt.de, { Cookie: cookie, 'Accept-Language': choice === 'en' ? 'de-DE' : 'en-US' });
        if (choice === 'en') expectRedirect(decide(request), group.alt.en);
        else assert.equal(decide(request), null);
      }
      for (const path of Object.values(manual.alt)) {
        assert.equal(decide(page(path, { Cookie: cookie })), null);
      }
    }
  }
});

test('blocking the preference cookie cannot bounce a manual switch back to another language', () => {
  for (const group of PAGE_GROUPS.filter((group) => group.redirect === 'manual')) {
    for (const choice of ['en', 'de']) {
      const opposite = choice === 'en' ? 'de' : 'en';
      const response = decide(page(group.alt[opposite] + '?lang=' + choice, { 'Accept-Language': opposite }));
      expectRedirect(response, group.alt[choice]);
      // Follow the redirect without accepting Set-Cookie.
      assert.equal(decide(page(group.alt[choice], { 'Accept-Language': opposite })), null);
    }
  }
});

test('all six app groups retain their automatic entry and explicit English behavior', () => {
  for (const group of PAGE_GROUPS.filter((group) => group.redirect === 'automatic')) {
    expectRedirect(decide(page(group.alt.de, { 'Accept-Language': 'en-GB,en;q=0.8' })), group.alt.en);
    expectRedirect(decide(page(group.alt.de, { Cookie: 'lang=en', 'Accept-Language': 'de-CH' })), group.alt.en);
    assert.equal(decide(page(group.alt.de, { Cookie: 'lang=de', 'Accept-Language': 'en-US' })), null);
    assert.equal(decide(page(group.alt.de, { 'Accept-Language': 'fr-FR' })), null);
    assert.equal(decide(page(group.alt.en, { Cookie: 'lang=de', 'Accept-Language': 'de-DE' })), null);
  }
});

test('new section routes do not change unrelated pages or assets even with a lang query', () => {
  for (const path of ['/company/privacy-policy.html', '/company/workplace-policy.html',
    '/company/terms-of-service.html', '/support/styles.css', '/de/company/missing/',
    '/de/support/missing/', '/company/index.html', '/support/index.html', '/company-other/']) {
    assert.equal(decide(page(path + '?lang=de')), null, path);
  }
  // The original app route behavior on unmapped pages is deliberately retained.
  expectRedirect(decide(page('/zweitwohnung/privacy/?lang=en')), '/zweitwohnung/privacy/');
});

test('manual choices ignore unsupported methods and non-navigation requests', () => {
  for (const group of PAGE_GROUPS) {
    for (const path of Object.values(group.alt)) {
      for (const method of ['POST', 'PUT', 'DELETE', 'OPTIONS']) {
        assert.equal(decide(page(path + '?lang=en', {}, method)), null);
      }
      for (const mode of ['cors', 'no-cors', 'same-origin']) {
        assert.equal(decide(page(path + '?lang=de', { 'Sec-Fetch-Mode': mode })), null);
      }
    }
  }
});

test('manual origin responses keep their original cache and Vary headers', async () => {
  const realFetch = globalThis.fetch;
  try {
    for (const group of PAGE_GROUPS.filter((group) => group.redirect === 'manual')) {
      for (const path of Object.values(group.alt)) {
        for (const method of ['GET', 'HEAD']) {
          const origin = new Response(method === 'HEAD' ? null : 'studio', {
            headers: { 'Cache-Control': 'public, max-age=600', Vary: 'Accept-Encoding' },
          });
          globalThis.fetch = async () => origin;
          const response = await worker.fetch(page(path, { Cookie: 'lang=de', 'Accept-Language': 'en-US' }, method), {}, { passThroughOnException() {} });
          assert.equal(response, origin);
          assert.equal(response.headers.get('Set-Cookie'), null);
          assert.equal(response.headers.get('Cache-Control'), 'public, max-age=600');
          assert.equal(response.headers.get('Vary'), 'Accept-Encoding');
        }
      }
    }
  } finally { globalThis.fetch = realFetch; }
});

test('route configuration preserves app patterns and keeps new routes narrow', () => {
  const config = readFileSync(new URL('../wrangler.toml', import.meta.url), 'utf8');
  assert.deepEqual([...config.matchAll(/pattern = "([^"]+)"/g)].map((match) => match[1]), [
    'mathricks.com/zweitwohnung*', 'mathricks.com/ferienwohnung*',
    'mathricks.com/company/*', 'mathricks.com/support/*',
    'mathricks.com/de/company/*', 'mathricks.com/de/support/*',
    'mathricks.com/language/*',
  ]);
});

test('static discovery pages stay outside language negotiation and preference persistence', () => {
  for (const path of ['/', '/de/', '/apps.html', '/de/apps/', '/games.html', '/de/games/']) {
    for (const choice of ['en', 'de']) {
      for (const query of ['', '?lang=' + choice]) {
        assert.equal(decide(page(path + query, { Cookie: 'lang=' + choice, 'Accept-Language': choice })), null, path);
      }
    }
  }
});

// --- Selection paths ------------------------------------------------------------

const SELECTIONS = Object.entries(SELECTION_PATHS);
const HARDENED = '; Path=/; Max-Age=31536000; Secure; HttpOnly; SameSite=Lax';

test('every selection path saves its own language and lands on its page', () => {
  assert.equal(SELECTIONS.length, 6);
  for (const [path, { language, target }] of SELECTIONS) {
    const opposite = language === 'en' ? 'de' : 'en';
    for (const method of ['GET', 'HEAD']) {
      const response = decide(page(path, { Cookie: 'lang=' + opposite, 'Accept-Language': opposite }, method));
      expectRedirect(response, target);
      assert.equal(response.headers.get('Set-Cookie'), `lang=${language}${HARDENED}`);
      assert.equal(response.body, null);
    }
  }
});

test('queries cannot change where a selection path leads or what it saves', () => {
  for (const [path, { language, target }] of SELECTIONS) {
    const opposite = language === 'en' ? 'de' : 'en';
    const response = decide(page(`${path}?lang=${opposite}&utm_source=x&tag=a&tag=b`));
    expectRedirect(response, target + '?utm_source=x&tag=a&tag=b');
    assert.equal(response.headers.get('Set-Cookie'), `lang=${language}${HARDENED}`);
    const hostile = decide(page(path + '?url=//evil.example&next=https://evil.example/'));
    const location = new URL(hostile.headers.get('Location'));
    assert.equal(location.origin, ORIGIN);
    assert.equal(location.pathname, target);
  }
});

test('unregistered selection paths pass through without saving anything', () => {
  for (const path of ['/language/', '/language/home/', '/language/home/fr/', '/language/home/de',
    '/language/home/de/index.html', '/language/home/de/extra/', '/language/HOME/de/', '/language/summit/de/',
    '/language/studio/de/', '/language/home/%64e/', '/language//evil.example/', '/language/__proto__/',
    '/language/constructor/en/', '/languages/home/de/']) {
    for (const query of ['', '?lang=de']) assert.equal(decide(page(path + query)), null, path + query);
  }
});

test('selection paths ignore unsupported methods and non-navigations', () => {
  for (const [path] of SELECTIONS) {
    for (const method of ['POST', 'PUT', 'DELETE', 'OPTIONS']) assert.equal(decide(page(path, {}, method)), null);
    for (const mode of ['cors', 'no-cors', 'same-origin']) {
      assert.equal(decide(page(path, { 'Sec-Fetch-Mode': mode })), null);
    }
  }
});

test('blocking the cookie still completes a selection, and direct discovery URLs never negotiate', () => {
  for (const [path, { language, target }] of SELECTIONS) {
    const opposite = language === 'en' ? 'de' : 'en';
    expectRedirect(decide(page(path)), target);
    assert.equal(decide(page(target, { Cookie: 'lang=' + opposite, 'Accept-Language': opposite })), null);
  }
});

test('a saved discovery choice controls all six app entries', () => {
  for (const [path, { language }] of SELECTIONS) {
    const cookie = decide(page(path)).headers.get('Set-Cookie').split(';')[0];
    for (const group of PAGE_GROUPS.filter((group) => group.redirect === 'automatic')) {
      const response = decide(page(group.alt.de, { Cookie: cookie, 'Accept-Language': language === 'en' ? 'de' : 'en' }));
      if (language === 'en') expectRedirect(response, group.alt.en);
      else assert.equal(response, null);
      assert.equal(decide(page(group.alt.en, { Cookie: cookie })), null);
    }
  }
});

// --- Preloads -------------------------------------------------------------------

test('preloading an explicit choice is refused and saves nothing', () => {
  const choices = [...SELECTIONS.map(([path]) => path), '/zweitwohnung/privacy/?lang=en',
    ...PAGE_GROUPS.flatMap((group) => Object.values(group.alt).flatMap((path) => [path + '?lang=en', path + '?lang=de']))];
  for (const path of choices) {
    for (const purpose of ['prefetch', 'prefetch;prerender', 'prefetch;anonymous-client-ip']) {
      for (const mode of ['navigate', 'no-cors']) {
        const response = decide(page(path, { 'Sec-Purpose': purpose, 'Sec-Fetch-Mode': mode }));
        assert.equal(response.status, 503, path);
        assert.equal(response.headers.get('Cache-Control'), 'private, no-store');
        assert.equal(response.headers.get('Set-Cookie'), null);
        assert.equal(response.headers.get('Location'), null);
      }
    }
    // The click that follows is an ordinary navigation and saves the choice.
    assert.match(decide(page(path)).headers.get('Set-Cookie'), /^lang=(en|de);/);
  }
});

test('preloading ordinary pages is unaffected', () => {
  const preload = { 'Sec-Purpose': 'prefetch', 'Accept-Language': 'en' };
  for (const path of ['/company/', '/de/support/', '/zweitwohnung/en/', '/language/home/fr/', '/company/?lang=xx']) {
    assert.equal(decide(page(path, preload)), null, path);
  }
  const entry = decide(page('/zweitwohnung/', preload));
  expectRedirect(entry, '/zweitwohnung/en/');
  assert.equal(entry.headers.get('Set-Cookie'), null);
});
