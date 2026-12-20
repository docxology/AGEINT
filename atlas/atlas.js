(() => {
  'use strict';
  const catalog = window.AGEINT_ATLAS;
  if (!catalog || catalog.version !== 1) return;
  const {modules, parts, figures, sources, rubric, routes, provenance} = catalog;
  const {decode, move, matches} = window.AtlasState;
  const $ = selector => document.querySelector(selector);
  const main = $('#main'), popup = $('#popup'), search = $('#search'), part = $('#parts');
  const esc = x => String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
    .replaceAll('"','&quot;').replaceAll("'",'&#39;');
  const num = id => String(id).padStart(2, '0');
  const external = (url, title, cls='') =>
    `<a class="${cls}" href="${esc(url)}" target="_blank" rel="noopener">${esc(title)} ↗</a>`;
  const byId = (items,id) => items.find(item => item.id === id);
  const key = 'ageint-atlas-v1-' + provenance.manifestSha256;
  const empty = () => ({version:1,reader:provenance.manifestSha256,plan:[],done:[]});
  let state = empty(), current = modules[0];
  function warn(message) {
    $('#warning').textContent = message;
    $('#warning').hidden = false;
  }
  const volatile = 'Changes are in memory only. Export a copy in My plan before closing.';
  try {
    const saved = localStorage.getItem(key);
    if (saved) state = decode(saved,catalog);
  } catch {
    warn(volatile);
  }
  function save(message) {
    try { localStorage.setItem(key, JSON.stringify(state)); $('#warning').hidden = true; }
    catch { warn(volatile); }
    $('#live').textContent = message;
    $('#count').textContent = state.plan.length;
  }
  const done = m => m.phases.filter(p => state.done.includes(m.id + ':' + p.id)).length;
  const progress = m => `<span class="meter" aria-label="${done(m)} of ${m.phases.length} phases">
    ${m.phases.map(p => `<i class="${state.done.includes(m.id+':'+p.id) ? 'filled' : ''}"></i>`).join('')}</span>`;
  const total = modules.reduce((n,m) => n + m.phases.length, 0);

  part.innerHTML = '<option value="">All parts</option>' + parts.map(p =>
    `<option value="${p.id}">${esc(p.roman)} · ${esc(p.title)}</option>`).join('');
  function listing() {
    const visible = modules.filter(m => (!part.value || +part.value === m.part) &&
      (!$('#unfinished').checked || done(m) < m.phases.length) && matches(m,search.value));
    $('#overview').innerHTML = `<div class="row"><strong>Course map</strong>
        <span class="small">${state.done.length} / ${total} phases</span></div>
      <div class="map">${parts.map(p => {
        const group = modules.filter(m => m.part === p.id);
        const label = 'Part '+p.roman+' · '+p.title+' · '+group.length+' modules';
        return `<button data-part="${p.id}" title="${esc(label)}" aria-label="${esc(label)}"
          aria-pressed="${+part.value === p.id}">${group.slice().reverse().map(m =>
           `<i class="${m.id===current.id?'here ':''}${done(m)===m.phases.length?'filled':''}"></i>`).join('')}
           <span>${p.id}</span></button>`;
      }).join('')}</div>`;
    $('#found').textContent = visible.length+' of '+modules.length+' modules';
    $('#list').innerHTML = parts.map(p => {
      const group = visible.filter(m => m.part === p.id);
      return group.length ? `<h3>${esc(p.roman)} · ${esc(p.title)}</h3>` + group.map(m =>
        `<a href="#module/${m.id}" ${m===current?'aria-current="page"':''}><span>${num(m.id)}</span>
          <div>${esc(m.title)}${progress(m)}</div></a>`).join('') : '';
    }).join('') || '<p>No matches. Try another term or <button data-clear>clear filters</button>.</p>';
  }

  function figureCard(f) {
    return `<button class="figure" data-figure="${figures.indexOf(f)}">
      <img loading="lazy" alt="" src="${esc(f.src)}"><span>${esc(f.title)}</span></button>`;
  }
  function showFigure(index) {
    const f = figures[index];
    const related = modules.filter(m => m.figures.includes(f.id));
    popup.innerHTML = `<button class="close" data-close aria-label="Close figure" autofocus>✕</button>
      <h2 id="dialogTitle">${esc(f.title)}</h2><div class="preview">
        <a href="${esc(f.src)}" target="_blank" rel="noopener"><img src="${esc(f.src)}" alt="${esc(f.alt)}"></a>
        <div><div class="tiny">${esc(f.context)}</div><p>${esc(f.caption)}</p>
        <strong>Interpretation limit</strong><p>${esc(f.limit)}</p>
        ${external(f.href,'Figure in reader','action')} ${external(f.src,'Full size','action')}
        ${related.map(m => `<p><a href="#module/${m.id}" data-close>${num(m.id)} · ${esc(m.title)}</a></p>`).join('')}
        </div></div>`;
    popup.showModal();
  }
  function gallery() {
    main.innerHTML = `<div class="tiny">Visual index</div><h1>Figure library</h1>
      <div class="controls"><label class="search"><input type="search" id="find" placeholder="Search figures"
        aria-label="Search figures"><kbd>/</kbd></label>
      <select id="kind" aria-label="Figure type"><option value="">All types</option>
        ${[...new Set(figures.map(f => f.kind))].map(k =>
          `<option value="${esc(k)}">${esc(k.replaceAll('_',' '))}</option>`).join('')}</select>
      <span id="results" role="status"></span></div><div class="gallery"></div>`;
    function filter() {
      const show = figures.filter(f => (!$('#kind').value || f.kind === $('#kind').value) &&
        [f.title,f.context,f.alt,f.caption,f.id].join(' ').toLowerCase().includes($('#find').value.trim().toLowerCase()));
      $('#results').textContent = show.length+' of '+figures.length+' figures';
      $('.gallery').innerHTML = show.map(figureCard).join('') || '<p>Try a shorter search or change the type.</p>';
    }
    $('#find').oninput = $('#kind').onchange = filter;
    filter();
  }

  function moduleView(m) {
    const p = byId(parts,m.part);
    const included = state.plan.includes(m.id);
    const related = m.figures.map(id => byId(figures,id));
    main.innerHTML = `<section class="hero">
      <div class="tiny">Module ${num(m.id)} &nbsp; / &nbsp; Part ${esc(p.roman)}</div>
      <h1>${esc(m.title)}</h1>
      ${external(p.href,p.title,'part')}
      <div class="controls">${external(m.href,'Open chapter','primary')}
        <button data-plan="${m.id}" aria-pressed="${included}">${included?'✓ In my plan':'＋ Add to plan'}</button>
      </div>
      </section>
      <div class="columns"><div>
      <section class="card">
      <div class="row"><h2>Reading path</h2><span class="tiny" id="read">${done(m)} / ${m.phases.length}</span></div>
      <p class="small">Check off each phase as you read. Checkmarks track activity. Mastery requires review.</p>
      ${m.phases.map((phase,i) => {
        const id = m.id+':'+phase.id;
        return `<div class="phase"><input type="checkbox" data-phase="${esc(id)}"
          aria-label="Mark ${esc(phase.title)} read" ${state.done.includes(id)?'checked':''}>
          <span>${num(i+1)}</span><div>${phase.pages.map(page =>
            external(page.href,phase.pages.length===1?phase.title:page.title)).join('')}</div></div>`;
      }).join('')}
      </section>
      <div class="module-tools">
        <a href="#evidence/${m.id}">Explore citations <small>${m.anchors.length + m.guideCitations.length}</small></a>
        <a href="#recall/${m.id}">Practice vocabulary <small>${m.vocabulary.length}</small></a>
      </div>
      <details><summary>Learning outcomes <small>${m.outcomes.length}</small></summary>
        <ul>${m.outcomes.map(x=>`<li>${esc(x)}</li>`).join('')}</ul></details>
      <details><summary>Core vocabulary <small>${m.vocabulary.length}</small></summary>
        <dl>${m.vocabulary.map(v=>`<dt>${esc(v.term)}</dt><dd>${esc(v.definition)}</dd>`).join('')}</dl></details>
      <details><summary>Guide references <small>${m.sources.length}</small></summary>
        ${m.sources.map(id => `<p><code>${esc(id)}</code> ${external(byId(sources,id).href,byId(sources,id).title)}</p>`).join('')}</details>
      </div>
      <section class="card"><h2>Linked figures</h2>
        ${related.map(figureCard).join('') || '<p>No figures in this overview.</p>'}
        <a class="more" href="#figures">Explore all ${figures.length} figures →</a>
      </section></div>
      <div class="row pager">${[modules[m.id-2],modules[m.id]].map((other,i) => other ?
        `<a href="#module/${other.id}">${i?'Next →':'← Previous'}<br>${esc(other.title)}</a>` : '<span></span>').join('')}</div>`;
  }

  function planView() {
    main.innerHTML = `<div class="tiny">Local workspace</div><h1>My study plan</h1>
      <p>${state.plan.length} modules in this plan · ${state.done.length} of ${total} phases read across the course</p>
      <div class="controls"><button data-print class="action" ${state.plan.length?'':'disabled'}>Print worksheet</button>
        <button data-export>Export progress</button><button data-import>Import</button>
        <input id="file" type="file" hidden accept=".json"><button data-reset>Reset all</button></div>
      ${state.plan.length ? '<div class="module-tools screen"><a href="#evidence/plan">Compare citations in my plan →</a><a href="#recall/plan">Practice vocabulary →</a></div>' : ''}
      <p class="small screen">Export to keep your plan and checkmarks when switching browsers or folders.
        A plan contains only module numbers, phase IDs and the reader fingerprint.</p>
      ${state.plan.length ? state.plan.map((id,i) => {
        const m = byId(modules,id);
        return `<article class="card"><div class="row"><span class="tiny">${num(i+1)} / Module ${num(id)} · ${done(m)} of ${m.phases.length} read</span>
          <div class="controls"><button aria-label="Move module ${id} up" data-move="${id}" data-by="-1" ${i?'':'disabled'}>↑</button>
          <button aria-label="Move module ${id} down" data-move="${id}" data-by="1" ${i===state.plan.length-1?'disabled':''}>↓</button>
          <button data-plan="${id}">Remove</button></div></div>
          <h2><a href="#module/${m.id}">${esc(m.title)}</a></h2>
          <ul>${m.outcomes.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>
          <div class="worksheet">Which evidence changed your conclusion? Where would you pause for human review?</div></article>`;
      }).join('') : '<p class="card">Choose <b>Add to plan</b> on a <a href="#module/1">module</a> to build a printable assignment.</p>'}
      <section class="card rubric"><h2>Review rubric</h2>
      <p>Use the evidence below for a human review after reading. Keep examples synthetic and defensive.</p>
      <dl>${rubric.map(row=>`<dt>${esc(row.title)}</dt><dd>${esc(row.evidence)}</dd>`).join('')}</dl></section>`;
    $('#file').onchange = async event => {
      const file = event.target.files[0];
      if (!file) return;
      try {
        if (file.size > 65536) throw Error();
        const data = decode(await file.text(),catalog);
        if (confirm('Replace your plan and all reading progress with the imported copy?')) {
          state = data;
          save('Plan imported');
          render();
        }
      } catch { warn('Import failed. Use an unmodified progress file for this reader edition.'); }
      event.target.value = '';
    };
  }
  function resources() {
    main.innerHTML = `<div class="tiny">Reader tools</div><h1>Resources</h1>
      <p>Open a section in the combined reader. Use only public, synthetic, defensive examples.</p>
      <div class="links"><a class="card" href="#recall">Practice vocabulary →</a><a class="card" href="#evidence">Explore citations →</a>${routes.map(r=>external(r.href,r.title,'card')).join('')}</div>
      <section class="card"><h2>Page directory</h2>
      <div class="controls"><label class="search"><input type="search" id="pageSearch"
        aria-label="Search reader pages" placeholder="Search page titles"><kbd>/</kbd></label>
      <select id="group" aria-label="Section group"><option value="">All groups</option>
        ${[...new Set(catalog.pages.map(p => p.group))].map(g => `<option>${esc(g)}</option>`).join('')}</select>
      <span id="pageCount" role="status"></span></div><ol id="directory"></ol></section>
      <section class="card"><h2>About this copy</h2>
      <p>${modules.length} modules · ${figures.length} figures · ${sources.length} guide references · ${provenance.pages} section pages</p>
      <p>The atlas runs offline. The reader may request MathJax for equations. Use the PDF offline for typeset math.</p>
      <p>${external(provenance.manifest,'Reader manifest')} · SHA-256 at index generation</p>
      <code>${esc(provenance.manifestSha256)}</code></section>`;
    function directory() {
      const term = $('#pageSearch').value.trim().toLowerCase(), group = $('#group').value;
      const list = catalog.pages.map((page,i) => ({...page,number:i+1})).filter(page =>
        (!group || page.group === group) && page.title.toLowerCase().includes(term));
      $('#pageCount').textContent = list.length+' of '+catalog.pages.length+' pages';
      $('#directory').innerHTML = list.map(page =>
        `<li value="${page.number}">${external(page.href,page.title)}</li>`).join('') ||
        '<li>No pages found. Try a different title or group.</li>';
    }
    $('#pageSearch').oninput = $('#group').onchange = directory;
    directory();
  }
  function render() {
    if (popup.open) popup.close();
    const hash = location.hash.slice(1);
    const [view, scope='all'] = hash.split('/');
    const tool = {evidence:window.AtlasEvidence,recall:window.AtlasRecall};
    const route = Object.hasOwn(tool,view) ? view :
      ['figures','plan','resources'].includes(hash) ? hash : 'module';
    const requested = modules.find(m => hash === 'module/'+m.id);
    if (route === 'module') {
      current = requested || modules[0];
      $('#study').href = '#module/'+current.id;
      listing();
      moduleView(current);
    } else if (Object.hasOwn(tool,route)) {
      tool[route].mount({main,catalog,scope,plan:state.plan,esc,external});
    } else ({figures:gallery,plan:planView,resources})[route]();
    $('aside').hidden = route !== 'module';
    for (const a of document.querySelectorAll('nav a')) {
      if (a.hash.startsWith('#'+route)) a.setAttribute('aria-current','page');
      else a.removeAttribute('aria-current');
    }
    $('#count').textContent = state.plan.length;
    document.title = main.querySelector('h1').textContent+' · AGEINT';
    if (matchMedia('(min-width: 821px)').matches) $('#list [aria-current]')?.scrollIntoView({block:'nearest'});
  }
  function resetFilters() {
    search.value = part.value = '';
    $('#unfinished').checked = false;
    listing();
  }
  $('.skip').onclick = event => {
    event.preventDefault();
    main.focus();
    main.scrollIntoView();
  };
  document.addEventListener('click', event => {
    const target = event.target.closest('button, a[data-close]');
    if (!target) return;
    const d = target.dataset;
    if ('part' in d) {
      part.value = part.value === d.part ? '' : d.part;
      listing();
      $(`[data-part="${d.part}"]`).focus();
    }
    if ('clear' in d) resetFilters();
    if ('figure' in d) showFigure(+d.figure);
    if ('close' in d) popup.close();
    if ('plan' in d) {
      const id = +d.plan;
      const remove = state.plan.includes(id);
      state.plan = remove ? state.plan.filter(n=>n!==id) : [...state.plan,id];
      save(remove?'Module removed':'Module added');
      render();
      $(`[data-plan="${id}"]`)?.focus({preventScroll:true});
    }
    if ('move' in d) {
      state.plan = move(state.plan,+d.move,+d.by);
      save('Module moved');
      planView();
      $(`[data-move="${d.move}"]:enabled`)?.focus();
    }
    if ('print' in d) window.print();
    if ('import' in d) $('#file').click();
    if ('reset' in d && confirm('Remove your plan and all reading progress from this browser?')) {
      state = empty();
      save('Progress cleared');
      render();
    }
    if ('export' in d) {
      const a = document.createElement('a');
      a.download = 'ageint-progress.json';
      a.href = URL.createObjectURL(new Blob([JSON.stringify(state)], {type:'application/json'}));
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    }
  });
  main.addEventListener('change', event => {
    const id = event.target.dataset.phase;
    if (!id) return;
    state.done = event.target.checked ? [...state.done,id] : state.done.filter(k=>k!==id);
    save(done(current)+' phases read in this module');
    listing();
    $('#read').textContent = done(current)+' / '+current.phases.length;
  });
  search.oninput = part.onchange = $('#unfinished').onchange = listing;
  document.addEventListener('keydown', e => {
    if (popup.open || e.ctrlKey || e.altKey || e.metaKey) return;
    const input = $('aside').hidden ? $('#find, #pageSearch, #sourceSearch') : search;
    if (!input) return;
    if (e.key === '/' && !e.target.matches('input,select')) { e.preventDefault(); input.focus(); }
    if (e.key === 'Escape' && e.target === input) { input.value = ''; input.oninput(); }
  });
  window.addEventListener('hashchange', () => {
    render();
    main.focus({preventScroll:true});
    if (matchMedia('(max-width: 820px)').matches) main.scrollIntoView();
    else window.scrollTo(0,0);
  });
  render();
})();
