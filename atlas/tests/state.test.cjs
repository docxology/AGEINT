const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const vm = require('node:vm');
const window = {};
vm.runInNewContext(readFileSync(__dirname + '/../state.js', 'utf8'), { window });
const {decode, move, matches} = window.AtlasState;
const catalog = {provenance:{manifestSha256:'abc'}, modules:[1,2].map(id => ({
  id, title: 'Risk & review', phases:[{id:'overview'}],
  lens:'audit_trail', vocabulary:[{term:'uncertainty', definition:'Confidence intervals'}],
  sources:['ageint001'], outcomes:['Compare evidence']
}))};
const saved = {version:1, reader:'abc', plan:[2,1], done:['1:overview']};
test('restore checks revision, ordered membership and valid phase IDs', () => {
  const copy = decode(JSON.stringify(saved),catalog);
  assert.equal(JSON.stringify(copy), JSON.stringify(saved));
  for (const change of [{reader:'def'}, {plan:[1,1]}, {plan:['2']}, {plan:[null]}, {plan:[3]},
    {done:['1:overview','1:overview']}, {done:['1:missing']}, {version:true}]) {
    assert.throws(() => decode(JSON.stringify({...saved,...change}),catalog));
  }
  assert.throws(() => decode('null',catalog));
  assert.throws(() => decode('[',catalog));
});
test('reordering respects both edges and never mutates the saved plan', () => {
  assert.deepEqual([...move(saved.plan,1,-1)], [1,2]);
  assert.deepEqual([...move(saved.plan,2,1)], [1,2]);
  assert.deepEqual([...move(saved.plan,1,1)], [2,1]);
  assert.deepEqual([...move(saved.plan,3,1)], [2,1]);
  assert.deepEqual(saved.plan, [2,1]);
});
test('match across fields, including guide keys and vocabulary', () => {
  const module = catalog.modules[0];
  assert.ok(matches(module, '  AuDIT  confidence ageint001 '));
  assert.ok(matches(module, '01'));
  assert.ok(matches(module, ''));
  assert.ok(!matches(module,'risk <b>'));
});

vm.runInNewContext(readFileSync(__dirname + '/../catalog.js', 'utf8'), { window });
const full = window.AGEINT_ATLAS;
vm.runInNewContext(readFileSync(__dirname + '/../citation-index.js', 'utf8'), { window });
const index = window.CitationIndex.create(full);
test('page-level links reconstruct every reference and module pair without duplicate counts', () => {
  const research = index.query({kind:'anchors'});
  assert.equal(research.rows.length,89);
  assert.equal(research.rows.reduce((sum,r)=>sum+r.modules.size,0),399);
  assert.equal(index.query({kind:'guide'}).rows.length,301);
  assert.equal(index.query({kind:'all'}).rows.length,390);
  for (const row of research.rows) {
    assert.equal(row.places.length,new Set(row.places.map(p=>p.page.href)).size);
    for(const p of row.places) assert.ok(p.page.citations.includes(row.source.id));
  }
});
test('all part and phase counts use unique references within the chosen scope', () => {
  const modules = full.modules.filter(m=>[1,32,33].includes(m.id));
  const grid = index.query({kind:'all',scope:modules.map(m=>m.id)}).matrix;
  for(const part of full.parts) for(const phase of full.modules[0].phases) {
    const expected = new Set(modules.filter(m=>m.part===part.id).flatMap(m=>
      m.phases.find(p=>p.id===phase.id).pages.flatMap(page=>page.citations)));
    assert.equal(grid.get(part.id).get(phase.id),expected.size);
  }
  const selection = index.query({kind:'all',scope:[32,33],phase:'practice'});
  assert.ok(selection.rows.length>0);
  const pages = selection.rows.flatMap(row=>row.places.map(p=>p.page.href));
  assert.ok(pages.some(p=>p.includes('practice-studio-03')));
  assert.ok(selection.rows.every(row=>row.places.every(p=>p.phase.id==='practice'&&[32,33].includes(p.module.id))));
  assert.equal(index.query({scope:[]}).rows.length,0);
});
test('search, date, source category and overlap use the same filtered selection', () => {
  const one = full.anchors[0];
  const result = index.query({kind:'research',q:one.title.toUpperCase(),lane:one.lane,tier:one.tier});
  assert.ok(result.rows.some(r=>r.source.id===one.id));
  assert.equal(index.query({kind:'guide',q:one.id}).rows.length,0);
  assert.equal(index.query({kind:'all',q:'<script>'}).rows.length,0);
  assert.equal(index.query({kind:'all',scope:[1],shared:true}).rows.length,0);
  assert.ok(index.query({shared:true}).rows.every(r=>r.modules.size>=2));
  const trace = index.selection(result);
  assert.equal(trace.readerSha256,full.provenance.manifestSha256);
  assert.deepEqual(JSON.parse(JSON.stringify(trace.rows[0].links[0])).moduleId,result.rows[0].places[0].module.id);
  assert.ok(!('q' in trace));
});
