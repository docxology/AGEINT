// Invert the verified, page-level citations once. No storage or DOM dependencies.
window.CitationIndex = (() => {
  const distinct = (values) => [...new Set(values)];
  function create(catalog) {
    const {parts,modules,sources,anchors,provenance} = catalog;
    const phases = modules[0].phases.map(({id,title})=>({id,title}));
    const references = [...anchors,...sources.map(s=>({...s,kind:'guide'}))];
    const byKey = new Map(references.map(source=>[source.id,{
      source, places:[],
      tokens:[source.title,source.id,source.year,source.tier,source.lane,source.pack]
        .join(' ').replaceAll('_',' ').toLowerCase()
    }]));
    for (const module of modules) for(const phase of module.phases) for(const page of phase.pages) {
      for(const id of distinct(page.citations)) byKey.get(id).places.push({module,phase,page});
    }
    const values = key => distinct(anchors.map(a=>a[key]).filter(Boolean)).sort();
    function query({kind='anchors',scope=null,part=0,phase='',q='',lane='',tier='',shared=false}={}) {
      const terms = q.toLowerCase().replaceAll('_',' ').trim().split(/\s+/);
      const ids = scope===null ? null : new Set(scope);
      const matrix = new Map(parts.map(p=>[p.id, new Map(phases.map(f=>[f.id,0]))]));
      const rows = [];
      for(const {source,places,tokens} of byKey.values()) {
        if(kind==='anchors' ? source.kind==='guide' : kind!=='all' && source.kind!==kind) continue;
        if(lane && lane!==source.lane || tier && tier!==source.tier || !terms.every(t=>tokens.includes(t))) continue;
        const hits = places.filter(p=>!ids || ids.has(p.module.id));
        if(!hits.length || shared && new Set(hits.map(p=>p.module.id)).size<2) continue;
        // A cell counts a reference once even if multiple modules cite it there.
        const seen = new Set();
        for (const {module:m,phase:f} of hits) {
          const key = m.part+':'+f.id;
          if (seen.has(key)) continue;
          seen.add(key);
          const column = matrix.get(m.part);
          column.set(f.id,column.get(f.id)+1);
        }
        const selected = hits.filter(p=>(!part || p.module.part===part) && (!phase || p.phase.id===phase));
        if(selected.length) rows.push({source, places:selected, modules:new Set(selected.map(p=>p.module.id))});
      }
      return {rows,matrix};
    }
    function selection(result) {
      return {
        version:1, readerSha256:provenance.manifestSha256,
        rows:result.rows.map(({source,places})=>({
          source, links:places.map(({module,phase,page})=>({
            partId:module.part, moduleId:module.id, phase:phase.id, page:page.href
          }))
        }))
      };
    }
    return {phases, lanes:values('lane'), tiers:values('tier'), query, selection};
  }
  return {create};
})();
