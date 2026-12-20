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
