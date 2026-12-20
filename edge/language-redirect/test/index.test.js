import { test } from 'node:test';
import assert from 'node:assert/strict';
import worker, {
  decide,
  parseAcceptLanguage,
  pickFromAcceptLanguage,
  readLanguageCookie,
} from '../src/index.js';
import { PAGE_GROUPS } from '../src/manifest.js';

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

test('?lang on a page outside the manifest only sets the cookie', () => {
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
