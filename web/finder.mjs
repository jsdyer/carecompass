// Finder controls delegate to the same change handlers as a manual selection.
// Never put free text, private shortlist state or imported place names in a URL.
const $ = id => document.getElementById(id);
function action(text, run) {
  const button = document.createElement('button');
  button.type = 'button';
  button.textContent = text;
  button.addEventListener('click',run);
  return button;
}

export function setupFinder({showSheet, jumpToResults}) {
  const browse = $('browse-regions'), regions = $('regions'), samples = $('examples');
  const finder = $('finder'), query = $('query'), suggestions = $('place-options');
  const main = document.querySelector('main');
  const controls = document.querySelector('.finder-return');
  const choose = (id, value) => {
    $(id).value = value;
    $(id).dispatchEvent(new Event('change'));
  };
  const edit = () => {
    query.focus({preventScroll:true});
    finder.scrollIntoView({block:'start'});
  };
  function showRegions(open) {
    regions.hidden = !open;
    browse.setAttribute('aria-expanded',String(open));
    browse.querySelector('span').textContent = open ? 'Close list' : 'Browse regions';
  }
  browse.addEventListener('click',()=>{
    showRegions(regions.hidden);
    if (!regions.hidden) {
      regions.querySelector('button')?.focus({preventScroll:true});
      regions.scrollIntoView({block:'start'});
    }
  });
  regions.addEventListener('keydown',event=>{
    if (event.key === 'Escape') {
      showRegions(false);
      browse.focus();
    }
  });
  finder.addEventListener('keydown',event=>{
    if (event.isComposing || !suggestions.childElementCount) return;
    if (suggestions.hidden) {
      if (event.key !== 'ArrowDown' || event.target !== query) return;
      suggestions.hidden=false;
    }
    const buttons = Array.from(suggestions.querySelectorAll('button'));
    const index = buttons.indexOf(event.target);
    if (event.target !== query && index === -1) return;
    if (event.key === 'Escape') {
      event.preventDefault();
      suggestions.hidden = true;
      query.focus();
    } else if (['ArrowDown','ArrowUp'].includes(event.key)) {
      event.preventDefault();
      const offset = event.key === 'ArrowDown' ? 1 : -1;
      (buttons[index + offset] || query).focus();
    }
  });
  $('edit-search').addEventListener('click',edit);
  $('open-list').addEventListener('click',()=>showSheet());
  // Keep the return actions near long result lists without covering the keyboard or a form.
  let onResults = false;
  function returnActions() {
    controls.hidden = !onResults || $('results').getBoundingClientRect().bottom < 0 ||
      $('status').getBoundingClientRect().bottom > 0;
  }
  window.addEventListener('scroll',returnActions,{passive:true});
  window.addEventListener('resize',returnActions);
  function setPlaces(names, coverage, places, shortcuts, published, byCommunity) {
    const list = regions.querySelector('div');
    list.replaceChildren();
    for (const [code, label] of names.slice().sort((a,b)=>a[1].localeCompare(b[1],'en-CA'))) {
      const region = action(label,()=>{
        choose('province',code);
        $('browse-province').click();
      });
      const count = document.createElement('span');
      count.textContent = coverage.get(code).total.toLocaleString('en-CA');
      region.append(count);
      list.append(region);
    }
    samples.replaceChildren();
    if (!published) return;
    for (const key of shortcuts) {
      const place = places.find(option=>option.key===key);
      const town = Array.from($('community').options).find(option=>option.value===key);
      if (!place || !town) continue;
      const button = action(town.textContent+', '+place.province,()=>{
        choose('community',key);
        jumpToResults();
      });
      const count = document.createElement('small');
      count.textContent = byCommunity.get(key).length.toLocaleString('en-CA');
      button.setAttribute('aria-label',button.textContent+' · '+count.textContent+' listings');
      button.append(count);
      samples.append(button);
    }
    if (samples.childElementCount) {
      const intro=document.createElement('span');
      intro.textContent='Listings by community';
      samples.prepend(intro);
    }
  }
  function update({active,province,community,q,savedCount,usingShortlist,serviceParams,empty,conflict}) {
    const blank = !active && !province;
    main.classList.toggle('awaiting-search',blank);
    browse.hidden = !blank;
    browse.disabled = false;
    showRegions(false);
    samples.hidden = !blank || !samples.childElementCount;
    $('reset').hidden = blank;
    $('saved-only').closest('label').hidden = !savedCount && !usingShortlist && blank;
    const activePlace = [community && $('community').selectedOptions[0]?.textContent, province,
      $('age').value && $('age').selectedOptions[0]?.textContent].filter(Boolean);
    $('place-choice').textContent = activePlace.join(' · ');
    $('query').placeholder = community ? 'Provider, street or postal code' : 'Halifax or V3A 4G4';
    $('open-list').hidden = !savedCount;
    $('open-list').querySelector('span').textContent = (savedCount>1 ? 'Compare' : 'Shortlist')+' · '+savedCount;
    onResults = active && !empty;
    requestAnimationFrame(returnActions);
    const extra = serviceParams.filter(id=>id!=='age' && $(id).value);
    $('extra-count').hidden = !extra.length;
    $('extra-count').textContent = extra.length;
    const applied = $('applied-filters');
    applied.replaceChildren();
    for (const id of extra) {
      const text = $(id).selectedOptions[0].textContent.split(' · ')[0];
      const remove = action(text+' ×',()=>{
        choose(id,'');
        $('filter-panel').querySelector('summary').focus();
      });
      remove.setAttribute('aria-label','Remove filter · '+text);
      applied.append(remove);
    }
    applied.hidden = !applied.childElementCount;
    const recovery = $('recovery');
    recovery.replaceChildren();
    if (q && (community || province)) {
      const everywhere = action('Search all regions',()=>{
        $('community').value = '';
        choose('province','');
        jumpToResults();
      });
      if (empty || conflict) recovery.append(everywhere);
      else {
        applied.append(everywhere);
        applied.hidden=false;
      }
    }
    if (active && empty) {
      if (usingShortlist) recovery.append(action('Include unsaved providers',()=>{
        $('saved-only').checked=false;
        $('saved-only').dispatchEvent(new Event('change'));
        edit();
      }));
      if (serviceParams.some(id=>$(id).value)) recovery.append(action('Clear service and age filters',()=>{
        for (const id of serviceParams) $(id).value='';
        choose('age','');
        edit();
      }));
      recovery.append(action('Edit search',edit));
    }
    recovery.hidden = !recovery.childElementCount;
  }
  return {setPlaces,update};
}
