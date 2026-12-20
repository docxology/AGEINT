// The reader shell passes a validated catalog and the current local plan.
window.AtlasEvidence = (() => {
  const labels = {quality:'Source quality',research:'Research',guide:'Guide'};
  const human = s => s.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase())
    .replace(/\b(ai|ics|ot|us|ic|osint|geoint|sat)\b/gi,c=>c.toUpperCase());
  const num = n => String(n).padStart(2,'0');
  function mount({catalog,main,plan,scope,esc,external}) {
    const {parts,modules} = catalog, index = window.CitationIndex.create(catalog);
    const options = list=>list.map(s=>`<option value="${esc(s)}">${esc(human(s))}</option>`).join('');
    main.innerHTML = `<div class="evidence">
      <div class="row evidence-title"><div><div class="tiny">Reading across modules</div>
        <h1>Evidence explorer</h1></div>
        <label><span class="sr">Scope</span><select id="scope">
          <option value="all">Entire course</option><option value="plan">My plan (${plan.length})</option>
          ${modules.map(m=>`<option value="${m.id}">${num(m.id)} · ${esc(m.title)}</option>`).join('')}
        </select></label></div>
      <div class="filters">
        <label class="search"><input id="sourceSearch" type="search" placeholder="Source title, key or year" aria-label="Search citations"><kbd>/</kbd></label>
        <select id="kind" aria-label="Source category">
          <option value="all">All cited sources</option><option value="anchors">Research and quality</option>
          <option value="research">Research only</option><option value="quality">Source quality only</option>
          <option value="guide">Guide only</option>
        </select>
        <select id="lane" aria-label="Source lane"><option value="">All source lanes</option>${options(index.lanes)}</select>
        <select id="tier" aria-label="Source tier"><option value="">All tiers</option>${options(index.tiers)}</select>
        <button id="clear">Reset filters</button>
      </div>
      <section class="card map-panel">
        <div class="row"><h2>Sources by phase</h2>
          <label class="small"><input type="checkbox" id="shared"> Cited in multiple modules in scope</label></div>
        <p class="small">Select a cell to trace the citation keys in a part and phase. Counts show distinct keys. Separate keys may refer to the same work.</p>
        <div id="matrix" tabindex="0" role="region" aria-label="Citation matrix"></div>
        <div class="row matrix-foot"><button id="unpin" hidden></button>
          <span id="matrixHint"></span>
          <div class="scale" aria-hidden="true">0 <i class="c0"></i><i class="c1"></i><i class="c2"></i><i class="c3"></i><i class="c4"></i><i class="c5"></i> <span id="peak"></span></div>
        </div>
      </section>
      <div class="row result-bar"><div role="status" id="sourceCount"></div>
        <button id="download">Export selection ↓</button></div>
      <div class="evidence-columns"><section class="card matches" aria-label="Matching references">
        <div class="row"><h2>References</h2>
        <select id="sort" aria-label="Order references"><option value="breadth">Most modules</option>
          <option value="name">Title</option><option value="year">Newest year</option></select></div>
        <div id="references"></div></section>
        <section class="card" id="source" tabindex="-1" aria-label="Selected source"></section></div>
      <p class="small">The map covers module pages. Other sections and the bibliography can contain additional sources.
        Dates and categories come from authored research records. They describe the edition and do not indicate a live recheck.</p>
      </div>`;
    const $ = id=>main.querySelector('#'+id);
    const module = modules.find(m=>String(m.id)===scope);
    $('scope').value = module ? scope : scope==='plan'?'plan':'all';
    const ids = module ? [module.id] : scope==='plan'?plan:null;
    const partsShown = parts.filter(p=>ids===null || modules.some(m=>m.part===p.id && ids.includes(m.id)));
    $('shared').disabled = ids!==null && ids.length<2;
    let part=0,phase='',selected='',result;

    function matrix() {
      const peak=Math.max(0,...partsShown.flatMap(p=>[...result.matrix.get(p.id).values()]));
      const heading=partsShown.map(p=>`<th scope="col" title="${esc(p.title)}">${p.roman}</th>`).join('');
      const rows=index.phases.map(f=>`<tr><th scope="row">${esc(f.title)}</th>${partsShown.map(p=>{
        const n=result.matrix.get(p.id).get(f.id);
        const label=`Part ${p.roman} · ${p.title} · ${f.title} · ${n} sources`;
        const level=n ? Math.ceil(Math.sqrt(n/peak)*5) : 0;
        return `<td><button class="c${level}" aria-pressed="${part===p.id && phase===f.id}"
          aria-label="${esc(label)}" title="${esc(label)}" data-col="${p.id}" data-row="${f.id}">${n}</button></td>`;
      }).join('')}</tr>`).join('');
      const scroll=$('matrix').scrollLeft;
      $('matrix').innerHTML=partsShown.length ? `<table><thead><tr><th scope="col">Part</th>${heading}</tr></thead><tbody>${rows}</tbody></table>` :
        '<p>Add a <a href="#module/1">module</a> to your plan to see its citations.</p>';
      $('matrix').scrollLeft=scroll;
      $('peak').textContent=peak;
      $('unpin').hidden=!part;
      if(part) $('unpin').textContent='Part '+parts.find(p=>p.id===part).roman+' · '+index.phases.find(f=>f.id===phase).title+'  ×';
      $('matrixHint').textContent=module?module.title:part?parts.find(p=>p.id===part).title:'';
    }

    function details() {
      const row=result.rows.find(r=>r.source.id===selected);
      if (!row) {
        $('source').innerHTML='<h2>No matching references</h2><p>Try a different part, change scope or reset the filters.</p>';
        return;
      }
      const s=row.source;
      const sameTitle=[...catalog.sources,...catalog.anchors].filter(r=>r.id!==s.id && r.title===s.title);
      const related=sameTitle.length ?
        `<p class="small">Other bibliography keys with this exact title · ${sameTitle.map(r=>external(r.href,r.id)).join(', ')}</p>` : '';
      const info = s.kind==='guide' ? '<p class="small">Numbered guide citation. The research metadata fields do not apply.</p>' :
        `<dl>${[['Lane',s.lane],['Tier',s.tier],['Source pack',s.pack],['Record checked',s.checkedAsOf],['Review cadence',s.cadence]]
          .filter(([,v])=>v).map(([k,v])=>`<dt>${k}</dt><dd>${esc(human(v))}</dd>`).join('')}</dl>`;
      const groups=[...row.modules].map(id=>{
        const pages=row.places.filter(p=>p.module.id===id);
        const m=pages[0].module;
        return `<div class="locations"><a href="#module/${m.id}">${num(m.id)} · ${esc(m.title)}</a>
          <div>${pages.map(({phase,page})=>external(page.href,phase.pages.length===1?phase.title:page.title)).join('')}</div></div>`;
      });
      $('source').innerHTML=`<div class="tiny">${labels[s.kind]} ${s.year?' · '+esc(s.year):''}</div>
        <h2>${esc(s.title)}</h2><code>${esc(s.id)}</code>${info}
        ${external(s.href,'Read bibliography entry','action')}${related}
        <h3>Cited on ${row.places.length} ${row.places.length===1?'page':'pages'} in this selection</h3>
        ${groups.join('')}`;
    }

    function list() {
      const compare = (a,b) => a.source.title.localeCompare(b.source.title,'en');
      const mode = $('sort').value;
      result.rows.sort((a,b)=>mode==='name'?compare(a,b):
        (mode==='breadth'?b.modules.size-a.modules.size:(+b.source.year||0)-(+a.source.year||0)) || compare(a,b));
      if(!result.rows.some(r=>r.source.id===selected)) selected=result.rows[0]?.source.id||'';
      $('references').innerHTML=result.rows.map(({source:s,modules:seen})=>
        `<button data-ref="${esc(s.id)}" aria-pressed="${selected===s.id}"><span>${esc(s.title)}</span>
          <small>${labels[s.kind]} · ${seen.size} ${seen.size===1?'module':'modules'}${s.year?' · '+esc(s.year):''}</small></button>`).join('');
      const active=$('references').querySelector('[aria-pressed="true"]');
      if(active) {
        const panel=$('references');
        const offset=active.getBoundingClientRect().top-panel.getBoundingClientRect().top;
        if(offset<0 || offset+active.offsetHeight>panel.clientHeight) panel.scrollTop+=offset-6;
      }
      const locations=result.rows.flatMap(row=>row.places);
      const n=new Set(locations.map(p=>p.module.id)).size;
      const pageCount=new Set(locations.map(p=>p.page.href)).size;
      const plural=(count,title)=>count+' '+title+(count===1?'':'s');
      $('sourceCount').textContent=[plural(result.rows.length,'source'),plural(n,'module'),plural(pageCount,'page')].join(' · ');
      $('download').disabled=!result.rows.length;
      details();
    }
    function update() {
      const guide=$('kind').value==='guide';
      $('tier').disabled=$('lane').disabled=guide;
      if(guide) $('tier').value=$('lane').value='';
      result=index.query({kind:$('kind').value,q:$('sourceSearch').value,lane:$('lane').value,tier:$('tier').value,
        scope:ids,shared:$('shared').checked,part,phase});
      matrix();
      list();
    }

    $('scope').onchange=()=>{ location.hash='evidence/'+$('scope').value; };
    $('sourceSearch').oninput=update;
    for(const id of ['kind','lane','tier','shared']) $(id).onchange=update;
    $('sort').onchange=list;
    $('matrix').onclick=e=>{
      const cell=e.target.closest('button[data-col]');
      if(!cell)return;
      const col=+cell.dataset.col, row=cell.dataset.row;
      if(part===col && phase===row) {part=0; phase='';}
      else {part=col; phase=row;}
      update();
      $('matrix').querySelector(`[data-col="${col}"][data-row="${row}"]`).focus({preventScroll:true});
    };
    $('matrix').onkeydown=e=>{
      if(!e.target.closest('td'))return;
      const delta={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];
      if(!delta)return;
      const td=e.target.closest('td'), table=td.closest('table');
      const next=table.rows[td.parentElement.rowIndex+delta[1]]?.cells[td.cellIndex+delta[0]]?.querySelector('button');
      if(next){e.preventDefault();next.focus();}
    };
    $('unpin').onclick=()=>{part=0;phase='';update();$('matrix').focus();};
    $('clear').onclick=()=>{
      part=0;phase='';selected='';
      for(const key of ['sourceSearch','tier','lane']) $(key).value='';
      $('kind').value='all';$('shared').checked=false;
      update();
    };
    $('references').onclick=e=>{
      const ref=e.target.closest('button[data-ref]');
      if(!ref)return;
      selected=ref.dataset.ref;
      for(const b of $('references').children)b.setAttribute('aria-pressed',b===ref);
      details();
      if(matchMedia('(max-width: 820px)').matches) $('source').focus();
    };
    $('download').onclick=()=>{
      const a=document.createElement('a');
      a.download='ageint-citations.json';
      const text=JSON.stringify(index.selection(result),null,2);
      a.href=URL.createObjectURL(new Blob([text],{type:'application/json'}));
      a.click();
      setTimeout(()=>URL.revokeObjectURL(a.href),1000);
    };
    update();
  }
  return {mount};
})();
