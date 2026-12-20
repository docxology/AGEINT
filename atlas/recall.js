(() => {
  'use strict';

  // The same term can carry different definitions in different modules.
  function mount({main, catalog, scope, plan, esc, external}) {
    const modules = catalog.modules;
    const selected = scope === 'all' ? modules : scope === 'plan'
      ? plan.map(id => modules.find(m => m.id === id)).filter(Boolean)
      : modules.filter(m => String(m.id) === scope);
    const grouped = new Map();
    let entries = 0;
    for (const module of selected) {
      for (const item of module.vocabulary) {
        const key = JSON.stringify([item.term,item.definition]);
        if (!grouped.has(key)) grouped.set(key, {item, contexts:[]});
        grouped.get(key).contexts.push(module);
        entries++;
      }
    }
    const cards = [...grouped.values()];
    const total = cards.length;
    const number = m => String(m.id).padStart(2,'0');
    const label = m => 'Module ' + number(m) + ' · ' + m.title;
    const context = m => `<div class="recall-context small">
      <a href="#module/${m.id}">${esc(label(m))}</a>${external(m.href,'Open chapter')}</div>`;

    main.innerHTML = `<section id="recall" aria-labelledby="recallTitle">
      <div class="recall-heading">
        <div><div class="tiny">Vocabulary</div><h1 id="recallTitle">Recall practice</h1></div>
        <label>Deck<select id="recallDeck">
          <option value="all">All modules</option>
          <option value="plan">My plan</option>
          ${modules.map(m => `<option value="${m.id}">${esc(label(m))}</option>`).join('')}
        </select></label>
      </div>
      <div id="recallBody"></div>
    </section>`;
    const root = main.querySelector('#recall');
    const deck = root.querySelector('select');
    deck.value = scope;
    deck.onchange = () => { location.hash = deck.value === 'all' ? '#recall' : '#recall/'+deck.value; };
    const body = root.querySelector('#recallBody');

    if (!total) {
      body.innerHTML = `<div class="card" id="recallEmpty">
        <h2>${scope === 'plan' ? 'Your plan is empty' : 'No cards in this deck'}</h2>
        <p>Add a module to your plan or practice with the full course.</p>
        <div class="controls"><a href="#module/1">Browse modules</a><a href="#recall">Practice all modules</a></div>
      </div>`;
      return;
    }

    body.innerHTML = `${entries > total ? `<p class="small">${total} cards from ${entries} module entries. Matching terms and definitions share a card.</p>` : ''}
      <div class="row small" role="status" aria-atomic="true">
        <span id="recallProgress"></span><span id="recallReviews"></span>
      </div>
      <progress aria-label="Cards marked recalled" max="${total}" value="0"></progress>
      <div id="recallCard"></div>
      <p class="small recall-note">Changing decks or leaving this page ends the session.
        Your study plan and reading progress stay unchanged.</p>`;

    const box = root.querySelector('#recallCard');
    const progress = root.querySelector('progress');
    let queue = cards.slice();
    const review = new Set();
    let attempts = 0;

    function draw(revealed = false, focus = true) {
      const done = total - queue.length;
      progress.value = done;
      root.querySelector('#recallProgress').textContent = done + ' of ' + total + ' recalled';
      root.querySelector('#recallReviews').textContent = review.size + ' to review';
      if (!queue.length) {
        box.innerHTML = `<div class="recall-face">
          <div class="tiny">Session summary</div>
          <h2 id="recallComplete" tabindex="-1">Practice complete</h2>
          <p>You marked all ${total} cards recalled in ${attempts} attempts.</p>
          <div class="controls"><button class="recall-primary" data-recall="restart">Practice again</button>
            <a href="${scope === 'plan' ? '#plan' : scope === 'all' ? '#resources' : '#module/'+selected[0].id}">
            ${scope === 'plan' ? 'My plan' : scope === 'all' ? 'Resources' : 'Back to module'}</a></div></div>`;
        box.querySelector('h2').focus();
        return;
      }
      const card = queue[0];
      const {contexts:[module, ...others], item} = card;
      box.innerHTML = `<div class="recall-face">
        <div class="tiny">${review.has(card) ? 'Review' : 'Recall'} · Module ${number(module)}</div>
        <h2 id="recallTerm" tabindex="-1">${esc(item.term)}</h2>
        ${revealed ? `<p id="recallDefinition" tabindex="-1">${esc(item.definition)}</p>
          <div class="controls">
            <button data-recall="again" aria-keyshortcuts="1">Review again <kbd aria-hidden="true">1</kbd></button>
            <button class="recall-primary" data-recall="known" aria-keyshortcuts="2">Recalled <kbd aria-hidden="true">2</kbd></button>
          </div>` : `<p class="small">Define this term in your own words.</p>
          <div class="controls"><button class="recall-primary" data-recall="show" aria-keyshortcuts="Space">
            Show definition <kbd aria-hidden="true">Space</kbd></button></div>`}
        </div>
        ${context(module)}
        ${others.length ? `<details><summary>Also in ${others.length} other module${others.length === 1 ? '' : 's'}</summary>
          ${others.map(context).join('')}</details>` : ''}`;
      if (focus) box.querySelector(revealed ? '#recallDefinition' : '#recallTerm').focus();
    }

    box.onclick = event => {
      const action = event.target.closest('button')?.dataset.recall;
      if (!action) return;
      if (action === 'show') return draw(true);
      if (action === 'restart') {
        queue = cards.slice();
        attempts = 0;
        review.clear();
      } else {
        attempts++;
        const card = queue.shift();
        if (action === 'again') {
          review.add(card);
          // A short gap keeps missed terms in reach even for the full course.
          queue.splice(3, 0, card);
        } else review.delete(card);
      }
      draw();
    };
    draw(false, false);
  }

  // Look up the current card on demand. No session state survives a route change.
  document.addEventListener('keydown', event => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.isComposing ||
        event.defaultPrevented || event.target.closest('input,select,textarea,a,summary,[contenteditable]')) return;
    const box = document.querySelector('#recallCard');
    if (!box) return;
    if (event.target.closest('button') && !box.contains(event.target)) return;
    const action = {' ':'show', '1':'again', '2':'known'}[event.key];
    if (!action) return;
    const button = box.querySelector(`[data-recall="${action}"]`);
    if (!button) return;
    event.preventDefault();
    if (!event.repeat) button.click();
  });

  window.AtlasRecall = {mount};
})();
