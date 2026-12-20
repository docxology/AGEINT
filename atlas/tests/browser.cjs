// Run with node --test atlas/tests/browser.cjs, playwright-core and SHELL_BROWSER set
// to a local Chromium executable. No server, package download or live network access.
const {after, before, test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync, statSync} = require('node:fs');
const {createHash} = require('node:crypto');
const {resolve} = require('node:path');
const {fileURLToPath, pathToFileURL} = require('node:url');
const {chromium} = require('playwright-core');

const entry = pathToFileURL(resolve(__dirname, '../index.html'));
let browser;
before(async () => {
  assert.ok(process.env.SHELL_BROWSER, 'Set SHELL_BROWSER to a local Chromium executable.');
  browser = await chromium.launch({executablePath: process.env.SHELL_BROWSER, headless: true});
});
after(async () => { await browser?.close(); });

async function open(t, hash = '', {mobile = false, noStorage = false} = {}) {
  const context = await browser.newContext({
    offline: true, serviceWorkers: 'block', acceptDownloads: true,
    viewport: mobile ? {width: 375, height: 812} : {width: 1366, height: 900},
    isMobile: mobile, hasTouch: mobile
  });
  const errors = [];
  t.after(async () => {
    await context.close();
    assert.deepEqual(errors, [], 'The atlas should run without network access or browser errors.');
  });
  await context.route(/^https?:/, route => {
    errors.push('External request ' + route.request().url());
    return route.abort();
  });
  const page = await context.newPage();
  page.on('pageerror', error => errors.push(error.message));
  page.on('console', message => {
    if (message.type() === 'error') errors.push(message.text());
  });
  page.setDefaultTimeout(6000);
  if (noStorage) {
    await page.addInitScript(() => Object.defineProperty(window, 'localStorage', {
      get() { throw new DOMException('Storage disabled', 'SecurityError'); }
    }));
  }
  await page.goto(entry.href + hash);
  await page.locator('main h1').waitFor();
  return page;
}

async function fits(page) {
  const size = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]);
  assert.ok(size[0] <= size[1] + 1, 'Horizontal overflow at ' + page.url() + ': ' + size.join(' > '));
}

async function plan(page) {
  await page.locator('nav a[href="#plan"]').click();
  await page.locator('[data-print]').waitFor();
}

function exportProgress(page) {
  return downloadJSON(page, '[data-export]', 'ageint-progress.json');
}

async function downloadJSON(page, selector, filename) {
  const downloading = page.waitForEvent('download');
  await page.locator(selector).click();
  const file = await downloading;
  assert.equal(file.suggestedFilename(), filename);
  const chunks = [];
  for await (const chunk of await file.createReadStream()) chunks.push(chunk);
  return JSON.parse(Buffer.concat(chunks).toString('utf8'));
}

async function importProgress(page, data) {
  await page.locator('#file').setInputFiles({
    name: 'ageint-progress.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(data))
  });
}

test('opens the file directly and connects every phase, figure and source to the bound reader', async t => {
  const page = await open(t);
  const catalog = await page.evaluate(() => window.AGEINT_ATLAS);
  const {provenance, modules, parts, figures, routes, sources, pages} = catalog;
  assert.equal(await page.locator('.map button').count(), parts.length);
  assert.equal(await page.locator('#list a').count(), modules.length);
  assert.equal(await page.locator('#main h1').textContent(), modules[0].title);
  assert.equal(await page.locator('.exports a').count(), 2);
  const localFile = href => {
    const target = new URL(href, entry);
    assert.equal(target.protocol, 'file:');
    const name = fileURLToPath(target);
    assert.ok(statSync(name).isFile(), href);
    return name;
  };
  const digest = createHash('sha256').update(readFileSync(localFile(provenance.manifest))).digest('hex');
  assert.equal(digest, provenance.manifestSha256);
  const reader = readFileSync(localFile(provenance.reader), 'utf8');
  const ids = new Set([...reader.matchAll(/\sid="([^"]+)"/g)].map(match => match[1]));
  localFile(provenance.pdf);
  assert.equal(pages.length, provenance.pages);
  const files = new Set(pages.map(p => localFile(p.href)));
  assert.equal(files.size, pages.length);
  for (const route of [...routes, ...sources, ...modules, ...figures]) {
    localFile(route.href);
    assert.ok(ids.has(new URL(route.href, entry).hash.slice(1)), route.href);
  }
  for (const figure of figures) localFile(figure.src);
  for (const m of modules) {
    assert.equal(m.phases.length, 5);
    for (const phase of m.phases) {
      assert.ok(phase.pages.length > 0);
      for (const link of phase.pages) assert.ok(files.has(localFile(link.href)));
    }
  }
  await fits(page);
});

test('keyboard search, map filters, empty results and a split studio keep their proper reading order', async t => {
  const page = await open(t);
  await page.keyboard.press('/');
  assert.equal(await page.evaluate(() => document.activeElement.id), 'search');
  await page.locator('#search').fill('ageint001 intelligence');
  assert.equal(await page.locator('#list [href="#module/1"]').count(), 1);
  await page.locator('#search').fill('unmatched-text-91428');
  await page.locator('[data-clear]').click();
  assert.equal(await page.locator('#search').inputValue(), '');
  await page.locator('[data-part="11"]').click();
  assert.equal(await page.locator('#parts').inputValue(), '11');
  await page.locator('#list [href="#module/32"]').click();
  await page.locator('[data-plan="32"]').waitFor();
  assert.equal(new URL(page.url()).hash, '#module/32');
  const studio = page.locator('.phase').nth(1);
  assert.equal(await studio.locator('a').count(), 3);
  for (const [i, href] of (await studio.locator('a').evaluateAll(links => links.map(a => a.href))).entries()) {
    assert.ok(href.includes('01-practice-studio-0' + (i + 1) + '~'));
  }
  await page.locator('[data-phase="32:practice"]').check();
  await page.reload();
  assert.ok(await page.locator('[data-phase="32:practice"]').isChecked());
  for (const phase of await page.locator('[data-phase]').all()) await phase.check();
  await page.locator('#unfinished').check();
  assert.equal(await page.locator('#list [href="#module/32"]').count(), 0);
  await page.locator('.pager a[href="#module/33"]').click();
  await page.locator('[data-plan="33"]').waitFor();
  assert.equal(await page.locator('.phase').nth(1).locator('a').count(), 2);
  await page.goBack();
  await page.locator('[data-plan="32"]').waitFor();
  assert.equal(await page.locator('[data-phase]:checked').count(), 5);
});

test('plan persists, reorders, prints, exports and validates replacement before changing saved data', async t => {
  const page = await open(t);
  await page.locator('[data-plan="1"]').click();
  await page.locator('[data-phase="1:overview"]').check();
  await page.locator('.pager a[href="#module/2"]').click();
  await page.locator('[data-plan="2"]').click();
  await plan(page);
  await page.locator('[data-move="2"][data-by="-1"]').click();
  await page.reload();
  assert.deepEqual(await page.locator('article h2 a').evaluateAll(nodes => nodes.map(n => n.hash)), ['#module/2', '#module/1']);
  assert.ok(await page.locator('[data-move="2"][data-by="-1"]').isDisabled());
  assert.ok(await page.locator('[data-print]').isEnabled());
  await page.emulateMedia({media:'print'});
  assert.ok(await page.locator('header').isHidden());
  assert.ok(await page.locator('[data-reset]').isHidden());
  assert.equal(await page.locator('.worksheet:visible').count(), 2);
  assert.equal(await page.locator('.rubric dt:visible').count(), 5);
  const pdf = await page.pdf({format:'A4'});
  assert.ok(pdf.toString('ascii',0,5) === '%PDF-' && pdf.length > 1000);
  await page.emulateMedia({media:'screen'});
  const saved = await exportProgress(page);
  assert.deepEqual(saved.plan, [2,1]);
  assert.deepEqual(saved.done, ['1:overview']);
  assert.deepEqual(Object.keys(saved).sort(), ['done','plan','reader','version']);
  await importProgress(page, {...saved, reader:'wrong-edition'});
  await page.locator('#warning').waitFor();
  assert.match(await page.locator('#warning').textContent(), /import failed/i);
  assert.deepEqual(await exportProgress(page), saved);
  await page.locator('article [data-plan="1"]').click();
  assert.equal(await page.locator('article').count(), 1);
  page.once('dialog', dialog => dialog.dismiss());
  await page.locator('[data-reset]').click();
  assert.equal(await page.locator('article').count(), 1);
  page.once('dialog', dialog => dialog.accept());
  await page.locator('[data-reset]').click();
  assert.ok(await page.locator('[data-print]').isDisabled());
  assert.equal(await page.locator('article').count(), 0);
  page.once('dialog', dialog => dialog.accept());
  await importProgress(page,saved);
  await page.locator('article').nth(1).waitFor();
  assert.deepEqual(await exportProgress(page), saved);
});

test('when browser storage is disabled a reader can still work and export a plan', async t => {
  const page = await open(t, '#module/33', {noStorage:true});
  assert.ok(await page.locator('#warning').isVisible());
  await page.locator('[data-phase="33:evidence"]').check();
  await page.locator('[data-plan="33"]').click();
  await plan(page);
  assert.ok(await page.locator('#warning').isVisible());
  const saved = await exportProgress(page);
  assert.deepEqual(saved.plan, [33]);
  assert.deepEqual(saved.done, ['33:evidence']);
  await page.reload();
  assert.equal(await page.locator('article').count(), 0);
});

test('mobile views, filtered gallery, image details and keyboard dismissal', async t => {
  const page = await open(t, '#module/31', {mobile:true});
  await fits(page);
  await page.locator('main .figure').first().tap();
  await page.locator('#popup img').evaluate(img => img.decode());
  assert.ok((await page.locator('#popup img').getAttribute('alt')).length > 10);
  assert.ok(await page.locator('#popup [href*="#fig:"]').isVisible());
  await page.keyboard.press('Escape');
  await page.locator('#popup').waitFor({state:'hidden'});
  await page.locator('nav a[href="#figures"]').tap();
  await page.locator('#find').waitFor();
  await fits(page);
  assert.equal(await page.locator('.gallery .figure').count(), 177);
  await page.locator('#kind').selectOption('mermaid');
  assert.equal(await page.locator('.gallery .figure').count(), 115);
  await page.locator('#find').fill('fig:ageint-curriculum-map');
  assert.equal(await page.locator('.gallery .figure').count(), 1);
  await page.locator('.gallery .figure').tap();
  assert.match(await page.locator('#dialogTitle').textContent(), /curriculum map/i);
  await page.locator('#popup button[data-close]').tap();
  await page.locator('nav a[href="#resources"]').tap();
  await page.locator('#main h1').filter({hasText:'Resources'}).waitFor();
  await fits(page);
  await plan(page);
  await fits(page);
});

test('the skip link keeps the active resource route and moves focus to the content', async t => {
  const page = await open(t, '#resources');
  await page.keyboard.press('Tab');
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => document.activeElement.id === 'main');
  assert.equal(new URL(page.url()).hash, '#resources');
  assert.equal(await page.locator('#main h1').textContent(), 'Resources');
});

test('directory search preserves reader ordinals and includes every studio continuation', async t => {
  const page = await open(t, '#resources');
  assert.equal(await page.locator('#directory a').count(), 330);
  assert.equal(await page.locator('#main .links a[target="_blank"]').count(), 10);
  const tools = await page.locator('#main .links a[href^="#"]').evaluateAll(links => links.map(a => a.hash));
  assert.deepEqual(tools.sort(), ['#evidence', '#recall']);
  await page.keyboard.press('/');
  assert.equal(await page.evaluate(() => document.activeElement.id), 'pageSearch');
  await page.locator('#pageSearch').fill('  practice STUDIO  ');
  assert.equal(await page.locator('#directory a').count(), 54);
  await page.locator('#group').selectOption('Appendix');
  assert.equal(await page.locator('#directory a').count(), 0);
  assert.match(await page.locator('#directory').textContent(), /no pages/i);
  await page.locator('#pageSearch').press('Escape');
  assert.equal(await page.locator('#pageCount').textContent(), '9 of 330 pages');
  await page.locator('#pageSearch').fill('claim ledger workbook');
  assert.equal(await page.locator('#directory a').count(), 1);
  assert.ok(Number(await page.locator('#directory li').getAttribute('value')) > 300);
  assert.match(await page.locator('#directory a').getAttribute('href'), /appendices__source-verification-and-claim-ledger-workbook~/);
});

test('an unknown module hash cannot inject markup or alter the plan', async t => {
  const page = await open(t, '#module/%3Cimg%20src%3Dx%3E');
  assert.equal(await page.locator('main h1').textContent(), 'The Nature of Intelligence');
  assert.equal(await page.locator('img[src=x]').count(), 0);
  assert.equal(await page.locator('#count').textContent(), '0');
  await page.locator('details').nth(1).locator('summary').click();
  assert.ok(await page.locator('details[open] dt').first().isVisible());
  await page.locator('details').nth(2).locator('summary').click();
  assert.ok(await page.locator('details[open] a[href$="#ref-ageint001"]').isVisible());
});

test('recall reveals on demand, requeues a missed card, completes and restarts without writing progress', async t => {
  const page = await open(t, '#recall/1');
  const module = await page.evaluate(() => window.AGEINT_ATLAS.modules[0]);
  const first = module.vocabulary[0];
  const term = page.locator('#recallTerm');
  const progress = page.locator('#recall progress');
  const storage = () => page.evaluate(() => JSON.stringify(localStorage));
  const initial = await storage();
  await term.waitFor();
  assert.equal(await term.textContent(), first.term);
  assert.equal(await progress.getAttribute('max'), String(module.vocabulary.length));
  assert.equal(await page.locator('#recallDefinition').count(), 0);
  assert.equal(await page.locator('#recall [data-recall="again"]').count(), 0);
  await page.keyboard.press('2');
  assert.equal(await term.textContent(), first.term);
  await page.keyboard.press('Space');
  assert.equal(await page.locator('#recallDefinition').textContent(), first.definition);
  await page.keyboard.press('1');
  assert.equal(await term.textContent(), module.vocabulary[1].term);
  assert.equal(await progress.getAttribute('value'), '0');
  for (let i = 1; i <= 3; i++) {
    await page.keyboard.press('Space');
    await page.keyboard.press('2');
  }
  assert.equal(await term.textContent(), first.term);
  assert.equal(await progress.getAttribute('value'), '3');
  assert.match(await page.locator('#recallCard').textContent(), /review/i);
  for (let i = 3; i < module.vocabulary.length; i++) {
    await page.keyboard.press('Space');
    await page.keyboard.press('2');
  }
  await page.locator('#recallComplete').waitFor();
  assert.equal(await progress.getAttribute('value'), String(module.vocabulary.length));
  assert.equal(await storage(), initial);
  await page.getByRole('button', {name:'Practice again'}).click();
  assert.equal(await term.textContent(), first.term);
  assert.equal(await progress.getAttribute('value'), '0');
});

test('recall uses ordered plan modules, opens reader context and keeps sessions local', async t => {
  const page = await open(t, '#module/2');
  await page.locator('[data-plan="2"]').click();
  await page.locator('.pager a[href="#module/1"]').click();
  await page.locator('[data-plan="1"]').click();
  await plan(page);
  await page.locator('main a[href="#recall/plan"]').first().click();
  const [one, two] = await page.evaluate(() => window.AGEINT_ATLAS.modules);
  const term = page.locator('#recallTerm');
  await term.waitFor();
  assert.equal(await term.textContent(), two.vocabulary[0].term);
  assert.equal(await page.locator('#recall progress').getAttribute('max'), String(one.vocabulary.length + two.vocabulary.length));
  assert.ok(await page.locator('#recall a[href="#module/2"]').isVisible());
  assert.equal(await page.locator('#recall a[target="_blank"]').getAttribute('href'), two.href);
  await page.locator('[data-recall="show"]').click();
  await page.locator('[data-recall="known"]').click();
  await page.reload();
  assert.equal(await term.textContent(), two.vocabulary[0].term);
  await plan(page);
  assert.deepEqual((await exportProgress(page)).plan, [2,1]);
  assert.deepEqual((await exportProgress(page)).done, []);
});

test('mobile recall offers an empty-plan exit, all cards and module decks without browser storage', async t => {
  const page = await open(t, '#recall/plan', {mobile:true,noStorage:true});
  await page.locator('#recallEmpty').waitFor();
  assert.equal(await page.locator('#recall progress').count(),0);
  await fits(page);
  await page.locator('#recall a[href="#recall"]').tap();
  const term = page.locator('#recallTerm');
  await term.waitFor();
  assert.equal(await page.locator('#recall progress').getAttribute('max'), '77');
  assert.match(await page.locator('#recall').textContent(), /319 module entries/);
  assert.ok(await page.locator('#recallDeck').evaluate(el => el.closest('label').offsetHeight <= el.offsetHeight + 2));
  await page.locator('#recall summary').tap();
  assert.ok(await page.locator('#recall a[href="#module/44"]').isVisible());
  await fits(page);
  await page.locator('#recallDeck').selectOption('32');
  await page.waitForURL(entry.href + '#recall/32');
  await page.locator('#recall a[href="#module/32"]').waitFor();
  await fits(page);
  await page.locator('[data-recall="show"]').tap();
  await fits(page);
  await page.locator('[data-recall="again"]').tap();
  assert.equal(await page.locator('#recallDefinition').count(), 0);
  await page.locator('#recall a[href="#module/32"]').tap();
  await page.locator('[data-plan="32"]').waitFor();
  await page.keyboard.press('2');
  assert.equal(await page.locator('#recall').count(), 0);
});

test('course recall groups exact definitions, preserves distinct meanings and retains all module contexts', async t => {
  const page = await open(t, '#recall');
  const {expected, actual} = await page.evaluate(() => {
    const expected = window.AGEINT_ATLAS.modules.flatMap(m => m.vocabulary.map(v => [m.id, v.term, v.definition]));
    const actual = [];
    const find = query => document.querySelector('#recall ' + query);
    for (let i = 0; i < 77; i++) {
      find('[data-recall="show"]').click();
      const contexts = document.querySelectorAll('#recallCard a[href^="#module/"]');
      for (const link of contexts) {
        actual.push([Number(link.hash.split('/')[1]), find('#recallTerm').textContent, find('#recallDefinition').textContent]);
      }
      find('[data-recall="known"]').click();
    }
    return {expected, actual};
  });
  assert.equal(expected.length,319);
  assert.deepEqual(actual.sort(),expected.sort());
  assert.ok(await page.locator('#recallComplete').isVisible());
});

require('./evidence.cjs')({test, open, fits, plan, entry, downloadJSON, exportProgress});
