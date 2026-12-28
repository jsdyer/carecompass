// Search the guide's own published HTML. No query leaves the page.
// The complete alphabetical list and its links stay usable without scripts.
(() => {
  const box = document.querySelector('.guide-search');
  if (!box) return;
  const local = document.getElementById('providers');
  const rows = [...document.querySelectorAll(local ? '#providers .provider-list li' : 'main section .place-list li')];
  if (!rows.length) return;
  const query = document.getElementById('guide-query');
  const result = document.getElementById('guide-matches');
  const status = document.getElementById('guide-hits');
  const more = document.getElementById('guide-more');
  const fold = s => s.normalize('NFD').replace(/\p{M}/gu,'').toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu,' ').trim();
  const index = rows.map(row => fold(row.firstElementChild.textContent));
  let matches = [], shown = 0;
  function append() {
    for (const row of matches.slice(shown, shown + 5)) {
      result.append(row.cloneNode(true));
      shown++;
    }
    more.hidden = shown >= matches.length;
  }
  function search() {
    const terms = fold(query.value).split(' ').filter(Boolean);
    matches = terms.length ? rows.filter((row, i) => terms.every(word => index[i].includes(word))) : [];
    shown = 0;
    result.replaceChildren();
    status.textContent = !terms.length ? '' : matches.length
      ? matches.length.toLocaleString('en-CA') + (matches.length === 1 ? ' match' : ' matches') + ' in this guide'
      : 'No matches here. Try a shorter name or the full directory.';
    append();
  }
  query.addEventListener('input', search);
  more.addEventListener('click', append);
  box.hidden = false;
  search();
})();
