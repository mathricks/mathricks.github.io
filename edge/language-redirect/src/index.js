// Language redirect for mathricks.com, run as a Cloudflare Worker in front of
// GitHub Pages.
//
// It only ever answers with a 302 to another URL of this site that is listed
// in the manifest, or with the response from GitHub Pages. Language entry
// responses disable browser caching so a changed preference is evaluated. It reads
// no secrets, calls no other service and stores nothing.
//
// Rules, in order:
// 1. Anything but a GET or HEAD page navigation passes straight through.
// 2. `?lang=xx` (from the language switcher) stores the choice in a cookie and
//    redirects to that language's version of the page, without the parameter.
// 3. Manual Studio/Support groups never redirect without an explicit choice.
// 4. Only an automatic page's neutral entry URL (its x-default) redirects. Every other
//    URL, such as /zweitwohnung/en/, is always served as it is.
// 5. On an automatic entry URL the language is: the `lang` cookie, else the best match
//    from Accept-Language, else the page's default.
import { PAGE_GROUPS } from './manifest.js';

export const COOKIE_NAME = 'lang';
const COOKIE_MAX_AGE = 60 * 60 * 24 * 365;
const MAX_ACCEPT_LANGUAGE_LENGTH = 512;
const MAX_ACCEPT_LANGUAGE_ENTRIES = 20;
const LANGUAGE_TAG = /^[a-z]{1,8}(?:-[a-z0-9]{1,8})*$/;
const QUALITY = /^\s*q\s*=\s*(0(?:\.\d{0,3})?|1(?:\.0{0,3})?)\s*$/i;
// Preserve the original app routes' explicit-choice behavior on unmapped pages
// (for example app privacy pages), without extending it to studio legal pages
// or assets caught by the new section wildcard routes.
const LEGACY_APP_PREFIXES = ['/zweitwohnung', '/ferienwohnung'];

const SUPPORTED = new Set(PAGE_GROUPS.flatMap((group) => Object.keys(group.alt)));
const GROUP_BY_PATH = new Map();
for (const group of PAGE_GROUPS) {
  for (const path of Object.values(group.alt)) GROUP_BY_PATH.set(path, group);
}

export function parseAcceptLanguage(header) {
  if (!header || header.length > MAX_ACCEPT_LANGUAGE_LENGTH) return [];
  return header
    .split(',')
    .slice(0, MAX_ACCEPT_LANGUAGE_ENTRIES)
    .map((part, index) => {
      const [rawTag, ...params] = part.split(';');
      let q = 1;
      for (const param of params) {
        if (!/^\s*q\s*=/i.test(param)) continue;
        // A malformed quality value drops the entry instead of guessing.
        const match = QUALITY.exec(param);
        q = match ? Number(match[1]) : 0;
      }
      return { tag: rawTag.trim().toLowerCase(), q, index };
    })
    .filter((entry) => entry.q > 0 && LANGUAGE_TAG.test(entry.tag))
    .sort((a, b) => b.q - a.q || a.index - b.index);
}

// BCP 47 lookup: try each preferred tag, dropping subtags from the end
// (de-CH-1996 -> de-CH -> de) until one is available.
export function pickFromAcceptLanguage(header, available) {
  for (const { tag } of parseAcceptLanguage(header)) {
    const parts = tag.split('-');
    while (parts.length > 0) {
      const candidate = parts.join('-');
      if (available.includes(candidate)) return candidate;
      parts.pop();
    }
  }
  return null;
}

export function readLanguageCookie(header) {
  if (!header) return null;
  for (const part of header.split(';')) {
    const eq = part.indexOf('=');
    if (eq === -1 || part.slice(0, eq).trim() !== COOKIE_NAME) continue;
    const value = part.slice(eq + 1).trim().toLowerCase();
    return SUPPORTED.has(value) ? value : null;
  }
  return null;
}

function isPageNavigation(request) {
  if (request.method !== 'GET' && request.method !== 'HEAD') return false;
  const mode = request.headers.get('Sec-Fetch-Mode');
  if (mode) return mode === 'navigate';
  return (request.headers.get('Accept') || '').includes('text/html');
}

function languageCookie(language) {
  return `${COOKIE_NAME}=${language}; Path=/; Max-Age=${COOKIE_MAX_AGE}; Secure; HttpOnly; SameSite=Lax`;
}

// The target keeps the request's own origin: only the path changes, and only
// to a path from the manifest or the request itself. `lang` is dropped; any
// other query parameters are kept.
function redirect(url, targetPath, setCookie) {
  const location = new URL(url.href);
  location.pathname = targetPath;
  location.searchParams.delete('lang');
  const headers = new Headers({
    Location: location.href,
    'Cache-Control': 'private, no-store',
    Vary: 'Accept-Language, Cookie',
    'X-Content-Type-Options': 'nosniff',
  });
  if (setCookie) headers.append('Set-Cookie', setCookie);
  return new Response(null, { status: 302, headers });
}

// Returns a redirect Response, or null to let the request through unchanged.
export function decide(request) {
  if (!isPageNavigation(request)) return null;

  const url = new URL(request.url);
  const group = GROUP_BY_PATH.get(url.pathname);
  if (!group && !LEGACY_APP_PREFIXES.some((prefix) => url.pathname.startsWith(prefix))) return null;

  if (url.searchParams.has('lang')) {
    const choice = (url.searchParams.get('lang') || '').toLowerCase();
    if (SUPPORTED.has(choice)) {
      const target = (group && group.alt[choice]) || url.pathname;
      return redirect(url, target, languageCookie(choice));
    }
  }

  if (!group || group.redirect !== 'automatic' || group.alt[group.default] !== url.pathname) return null;

  const available = Object.keys(group.alt);
  const fromCookie = readLanguageCookie(request.headers.get('Cookie'));
  const language =
    (fromCookie && group.alt[fromCookie] ? fromCookie : null) ||
    pickFromAcceptLanguage(request.headers.get('Accept-Language'), available) ||
    group.default;

  const target = group.alt[language];
  if (target === url.pathname) return null;
  return redirect(url, target, null);
}

export default {
  async fetch(request, env, ctx) {
    // If anything below throws, Cloudflare sends the request on to GitHub
    // Pages as if this Worker did not exist.
    ctx.passThroughOnException();
    let response = null;
    try {
      response = decide(request);
    } catch {
      response = null;
    }
    if (response) return response;

    const originResponse = await fetch(request);
    const path = new URL(request.url).pathname;
    const group = GROUP_BY_PATH.get(path);
    if ((request.method !== 'GET' && request.method !== 'HEAD') ||
        !group || group.redirect !== 'automatic' || group.alt[group.default] !== path) return originResponse;

    // A cached German page could otherwise bypass the Worker after a visitor
    // changes their language. Protect entry URLs even on non-navigation GETs,
    // since browsers can reuse those responses for subsequent navigations.
    const entryResponse = new Response(originResponse.body, originResponse);
    entryResponse.headers.set('Cache-Control', 'private, no-store');
    const vary = entryResponse.headers.get('Vary') || '';
    const fields = vary.toLowerCase().split(',').map((field) => field.trim());
    if (!fields.includes('*')) {
      for (const field of ['Accept-Language', 'Cookie']) {
        if (!fields.includes(field.toLowerCase())) entryResponse.headers.append('Vary', field);
      }
    }
    return entryResponse;
  },
};
