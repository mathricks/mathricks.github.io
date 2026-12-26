import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import vm from 'node:vm';

const source = await readFile(new URL('../../js/main.js', import.meta.url), 'utf8');
const copy = JSON.parse(await readFile(new URL('../../_data/pages/home/de.json', import.meta.url))).runtime;

function element(active = false) {
  const classes = new Set(active ? ['active'] : []);
  return {
    events: {}, attrs: {},
    classList: { contains: value => classes.has(value), add: value => classes.add(value), remove: value => classes.delete(value) },
    addEventListener(name, callback) { this.events[name] = callback; },
    setAttribute(name, value) { this.attrs[name] = value; },
  };
}

function loadHome(reducedMotion = false) {
  const slides = [element(true), element(), element()];
  slides[2].classList.add('game-slide');
  const dots = [element(true), element(), element()];
  const library = element();
  const qr = element();
  qr.dataset = { qr: 'https://apps.apple.com/app/id6753334821' };
  qr.images = [{ alt: '' }];
  qr.querySelectorAll = () => qr.images;
  let timers = 0;
  const context = {
    window: { matchMedia: () => ({ matches: reducedMotion }) },
    navigator: {},
    setInterval() { timers++; return 1; }, clearInterval() {}, setTimeout() { return 1; }, clearTimeout() {},
    document: {
      getElementById: id => id === 'mathricks-page-strings' ? { textContent: JSON.stringify(copy) } : null,
      querySelector: () => library,
      querySelectorAll: selector => ({ '.hero .slide': slides, '.slider-dots .dot': dots, '.qr-wrap[data-qr]': [qr] }[selector] || []),
    },
  };
  vm.runInNewContext(source, context);
  return { context, slides, dots, library, qr, timers };
}

test('carousel initializes without the optional QR library and QR rendering follows its load event once', () => {
  const home = loadHome();
  assert.equal(home.timers, 1);
  assert.equal(home.qr.classList.contains('qr-ready'), false);
  home.dots[2].events.click();
  assert.equal(home.slides[2].classList.contains('active'), true);
  assert.equal(home.dots[2].attrs['aria-pressed'], 'true');
  let drawings = 0;
  home.context.QRCode = Object.assign(function (el, options) {
    drawings++;
    assert.equal(options.text, home.qr.dataset.qr);
  }, { CorrectLevel: { M: 0 } });
  home.library.events.load();
  home.library.events.load();
  assert.equal(drawings, 1);
  assert.equal(home.qr.classList.contains('qr-ready'), true);
  assert.equal(home.qr.images[0].alt, copy.qr_image);
});

test('reduced motion stops automatic rotation while slide controls remain usable', () => {
  const home = loadHome(true);
  assert.equal(home.timers, 0);
  home.dots[1].events.click();
  assert.equal(home.slides[1].classList.contains('active'), true);
  assert.equal(home.dots[1].attrs['aria-pressed'], 'true');
});

test('both home pages load interactive features before the optional deferred QR dependency', async () => {
  for (const path of ['../../index.html', '../../de/index.html']) {
    const page = await readFile(new URL(path, import.meta.url), 'utf8');
    assert.ok(page.indexOf('  - /js/main.js') < page.indexOf('  - https://cdnjs.cloudflare.com/'));
  }
});
