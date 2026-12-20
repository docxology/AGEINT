// Plain scripts keep file:// use possible without a server or a package manager.
window.AtlasState = (() => {
  function decode(text, catalog) {
    const data = JSON.parse(text);
    const ids = new Set(catalog.modules.map(m => m.id));
    const phases = new Set(catalog.modules.flatMap(m => m.phases.map(p => m.id + ':' + p.id)));
    const valid = (list, keys) => Array.isArray(list) && list.length <= keys.size &&
      new Set(list).size === list.length && list.every(k => keys.has(k));
    if (data?.version !== 1 || data.reader !== catalog.provenance.manifestSha256 ||
        !valid(data.plan, ids) || !valid(data.done, phases)) {
      throw Error('Choose a plan exported from this edition of the reader.');
    }
    const {version, reader, plan, done} = data;
    return {version, reader, plan, done};
  }

  function move(list, value, by) {
    const next = list.slice(), i = next.indexOf(value), j = i + by;
    if (i >= 0 && j >= 0 && j < next.length) [next[i], next[j]] = [next[j], next[i]];
    return next;
  }

  function matches(m, query) {
    const haystack = [String(m.id).padStart(2,'0'), m.title, m.lens, m.profile, ...m.outcomes,
      ...m.sources, ...m.vocabulary.flatMap(v => [v.term, v.definition])].join(' ')
      .replaceAll('_',' ').toLowerCase();
    return query.trim().toLowerCase().split(/\s+/).every(word => haystack.includes(word));
  }
  return {decode, move, matches};
})();
