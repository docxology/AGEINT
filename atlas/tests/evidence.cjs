// Registered by browser.cjs to share its offline Chromium lifecycle and download checks.
const assert = require('node:assert/strict');

const matchingIds = page => page.locator('#references button').evaluateAll(nodes => nodes.map(n => n.dataset.ref));
const citedKeys = (modules, phase) => new Set(modules.flatMap(m => m.phases
  .filter(f => !phase || f.id === phase)
  .flatMap(f => f.pages.flatMap(p => p.citations))));

module.exports = function evidenceTests({test, open, fits, plan, entry, downloadJSON, exportProgress}) {
  test('evidence matrix counts unique sources in every cell and supports keyboard selection and unpinning', async t => {
    const page = await open(t);
    await page.locator('nav [href="#evidence"]').click();
    const cells = page.locator('#matrix button');
    await cells.first().waitFor();
    const modules = await page.evaluate(() => window.AGEINT_ATLAS.modules);
    const grid = await cells.evaluateAll(buttons => buttons.map(b => ({
      part: Number(b.dataset.col), phase:b.dataset.row, count:Number(b.textContent), label:b.getAttribute('aria-label')
    })));
    assert.equal(grid.length, 80);
    assert.equal(new Set(grid.map(c => c.part + '/' + c.phase)).size, 80);
    for (const cell of grid) {
      const keys = citedKeys(modules.filter(m => m.part === cell.part), cell.phase);
      assert.equal(cell.count, keys.size, cell.label);
      assert.ok(cell.label.includes(keys.size + ' sources'));
    }
    assert.equal(await page.locator('#sourceCount').textContent(), '390 sources · 51 modules · 258 pages');
    await cells.first().focus();
    await page.keyboard.press('ArrowRight');
    await page.keyboard.press('ArrowDown');
    await page.keyboard.press('Enter');
    const pinned = page.locator('#matrix [aria-pressed="true"]');
    assert.equal(await pinned.getAttribute('data-col'), '2');
    assert.equal(await pinned.getAttribute('data-row'), 'practice');
    assert.ok(await pinned.evaluate(b => b === document.activeElement));
    const expected = citedKeys(modules.filter(m => m.part === 2), 'practice');
    assert.deepEqual(new Set(await matchingIds(page)), expected);
    await page.locator('#unpin').click();
    assert.equal(await pinned.count(), 0);
    assert.equal(await page.evaluate(() => document.activeElement.id), 'matrix');
    assert.deepEqual(new Set(await matchingIds(page)), citedKeys(modules));
  });

  test('evidence filters trace an authored record, reset empty results and keep guide metadata separate', async t => {
    const page = await open(t, '#evidence');
    const anchors = await page.evaluate(() => window.AGEINT_ATLAS.anchors);
    const source = anchors.find(a => a.pack);
    const kind = page.locator('#kind');
    await kind.selectOption('anchors');
    assert.equal((await matchingIds(page)).length, 89);
    await kind.selectOption('quality');
    assert.deepEqual(new Set(await matchingIds(page)), new Set(anchors.filter(a => a.kind==='quality').map(a => a.id)));
    await kind.selectOption('research');
    await page.locator('#lane').selectOption(source.lane);
    await page.locator('#tier').selectOption(source.tier);
    const subset = anchors.filter(a => a.kind==='research' && a.lane===source.lane && a.tier===source.tier);
    assert.deepEqual(new Set(await matchingIds(page)), new Set(subset.map(a => a.id)));
    await page.locator('#sort').selectOption('year');
    const years = (await matchingIds(page)).map(id => subset.find(s => s.id===id).year);
    assert.deepEqual(years, [...years].sort().reverse());
    await page.locator('#main').focus();
    await page.keyboard.press('/');
    const search = page.locator('#sourceSearch');
    assert.ok(await search.evaluate(input => document.activeElement === input));
    await search.fill(source.id.toUpperCase() + ' ' + source.year);
    assert.deepEqual(await matchingIds(page), [source.id]);
    assert.equal(await page.locator('#source h2').textContent(), source.title);
    assert.equal(await page.locator('#source a.action').getAttribute('href'), source.href);
    assert.ok((await page.locator('#source dd').allTextContents()).includes(source.checkedAsOf));
    assert.ok((await page.locator('#source dt').allTextContents()).includes('Source pack'));
    await search.fill('<script>missing-key-2401</script>');
    assert.equal((await matchingIds(page)).length, 0);
    assert.ok(await page.locator('#download').isDisabled());
    assert.equal(await page.locator('#source a').count(), 0);
    await search.press('Escape');
    assert.equal((await matchingIds(page)).length, subset.length);
    await kind.selectOption('guide');
    for (const field of ['#tier', '#lane']) {
      assert.ok(await page.locator(field).isDisabled());
      assert.equal(await page.locator(field).inputValue(), '');
    }
    assert.equal((await matchingIds(page)).length,301);
    assert.equal(await page.locator('#source dl').count(), 0);
    await page.locator('#clear').click();
    assert.equal((await matchingIds(page)).length,390);
    assert.ok(await page.locator('#tier').isEnabled());
  });

  test('evidence export includes exactly the cited records and locations in a selected split studio', async t => {
    const page = await open(t, '#module/32');
    await page.locator('main [href="#evidence/32"]').click();
    await page.locator('#matrix [data-row="practice"]').click();
    assert.ok(await page.locator('#shared').isDisabled());
    assert.equal(await page.locator('#matrix button').count(), 5);
    const {modules, anchors, sources, provenance} = await page.evaluate(() => window.AGEINT_ATLAS);
    const module = modules.find(m => m.id===32);
    const studio = module.phases.find(f => f.id==='practice');
    const ids = await matchingIds(page);
    assert.deepEqual(new Set(ids), citedKeys([module], studio.id));
    const payload = await downloadJSON(page, '#download', 'ageint-citations.json');
    const records = [...anchors, ...sources.map(s => ({...s, kind:'guide'}))];
    const rows = ids.map(id => ({
      source:records.find(s=>s.id===id),
      links:studio.pages.filter(p=>p.citations.includes(id)).map(p=>({
        partId:module.part, moduleId:module.id, phase:studio.id, page:p.href
      }))
    }));
    assert.deepEqual(payload, {version:1, readerSha256:provenance.manifestSha256, rows});
    assert.equal(new Set(payload.rows.flatMap(r=>r.links.map(l=>l.page))).size,3);
    assert.ok(!JSON.stringify(payload).includes('://'));
    const recurring = rows.find(r => r.links.length===3);
    assert.ok(recurring, 'A source should recur across all three studio fragments');
    await page.locator('[data-ref="' + recurring.source.id + '"]').click();
    const links = await page.locator('#source .locations a[target="_blank"]').evaluateAll(nodes=>nodes.map(n=>n.getAttribute('href')));
    assert.deepEqual(links,recurring.links.map(link=>link.page));
  });

  test('evidence plan overlap is computed only across selected modules and excludes unrelated citation links', async t => {
    const page = await open(t, '#evidence/plan');
    assert.equal(await page.locator('#matrix button').count(), 0);
    assert.ok(await page.locator('#shared').isDisabled());
    assert.ok(await page.locator('#download').isDisabled());
    await page.locator('#matrix a[href="#module/1"]').click();
    await page.locator('[data-plan="1"]').click();
    await page.locator('#list [href="#module/44"]').click();
    await page.locator('[data-plan="44"]').click();
    await plan(page);
    await page.locator('main a[href="#evidence/plan"]').click();
    await page.locator('#shared').check();
    const members = await page.evaluate(() => window.AGEINT_ATLAS.modules.filter(m => [1,44].includes(m.id)));
    const [left,right] = members.map(m => citedKeys([m]));
    const shared = new Set([...left].filter(id => right.has(id)));
    assert.ok(shared.size && shared.size < left.size && shared.size < right.size);
    assert.deepEqual(new Set(await matchingIds(page)), shared);
    assert.equal(await page.locator('#matrix button').count(), 10);
    const data = await downloadJSON(page,'#download','ageint-citations.json');
    assert.deepEqual(new Set(data.rows.map(r => r.source.id)), shared);
    for (const row of data.rows) {
      assert.deepEqual(new Set(row.links.map(l => l.moduleId)), new Set([1,44]));
    }
    await page.locator('#matrix [data-col="1"][data-row="overview"]').click();
    const hits = [...citedKeys([members[0]],'overview')].filter(id => shared.has(id));
    assert.deepEqual(new Set(await matchingIds(page)), new Set(hits));
    await page.locator('#clear').click();
    assert.equal(await page.locator('#scope').inputValue(), 'plan');
    assert.ok(!await page.locator('#shared').isChecked());
    assert.deepEqual(new Set(await matchingIds(page)), new Set([...left,...right]));
    await plan(page);
    assert.deepEqual((await exportProgress(page)).plan, [1,44]);
  });

  test('mobile evidence opens the last column, follows references and narrows to one module without storage', async t => {
    const page = await open(t, '#evidence', {mobile:true,noStorage:true});
    await fits(page);
    const last = page.locator('#matrix button').last();
    const count = Number(await last.textContent());
    assert.ok(count > 0);
    await last.tap();
    assert.equal(await last.getAttribute('aria-pressed'), 'true');
    assert.equal((await matchingIds(page)).length, count);
    assert.ok(await page.locator('#matrix').evaluate(node => node.scrollLeft > 0));
    await fits(page);
    const reference = page.locator('#references button').last();
    const id = await reference.getAttribute('data-ref');
    await reference.tap();
    assert.equal(await page.locator('#source > code').textContent(), id);
    assert.equal(await page.evaluate(() => document.activeElement.id), 'source');
    assert.ok((await page.locator('#source .locations a[target="_blank"]').count())>0);
    await fits(page);
    await page.locator('#scope').selectOption('32');
    await page.waitForURL(entry.href + '#evidence/32');
    await page.locator('#matrix [data-col="11"][data-row="practice"]').waitFor();
    assert.equal(await page.locator('#matrix button').count(),5);
    assert.ok(await page.locator('#shared').isDisabled());
    await fits(page);
    await page.locator('#source a[href="#module/32"]').tap();
    await page.locator('[data-plan="32"]').waitFor();
  });
};
