import {presentText, presentAddress, openingGroup, vacancyDays, localDay, ontarioCapacityLookup, ONTARIO_ROOM_NOTE} from './model.mjs';

const labels = (flags, names) => Object.entries(names)
  .filter(([key]) => flags[key] === true).map(([,name]) => name).join(' · ');

function listedAges(row) {
  // Manitoba supplies definitions of every age band, even for homes serving only one.
  if (typeof row.age_range === 'string' && row.age_range && !row.age_range.startsWith('Source groups:')) return row.age_range;
  const young = row.ages.infant || row.ages.toddler
    ? {infant:'Infant', toddler:'Toddler'} : {under36:'Under 3'};
  return labels(row.ages, {...young, preschool:'Preschool', school:'School age'});
}

function openingReport(row, today) {
  if (typeof row.vacancy !== 'boolean') return '';
  if (vacancyDays(row, today) === null) return 'No verified report date';
  const date = new Date(row.vacancy_updated+'T00:00:00Z').toLocaleDateString('en-CA',
    {year:'numeric', month:'short', day:'numeric', timeZone:'UTC'});
  const groups = ['under36','preschool','school'].map(key => openingGroup(row,key));
  return [date, row.vacancy ? 'Opening reported' : 'No opening marked', ...groups].filter(Boolean).join(' · ');
}

export function comparisonFacts(row, today = localDay()) {
  const schedule = row.hours && row.hours !== 'Not supplied' ? row.hours :
    labels(row.operating, {weekday:'Weekdays', weekend:'Weekends', overnight:'Overnight', early:'Before 6 am', late:'After 7 pm'});
  const programs = labels(row.programs, {full_day:'Full day', part_day:'Part day', daycare:'Daycare',
    preschool:'Licensed preschool', school:'School age', school_kindergarten:'Kindergarten', school_grades:'School grades'});
  return {
    'Care type': row.type,
    'Ages listed': listedAges(row),
    'Programs': programs,
    'Hours or days': schedule,
    'Licensed capacity': Number.isInteger(row.capacity) && row.capacity >= 0 ? String(row.capacity) : '',
    'Past opening report': openingReport(row, today)
  };
}

function el(tag, text) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
}

export function renderComparison(container, rows, saved, words, cities) {
  const expanded = container.querySelector('#compare-toggle')?.getAttribute('aria-expanded') === 'true';
  const byId = new Map(rows.map(row => [row.id,row]));
  const pair = Array.from(container.querySelectorAll('select'), select => byId.get(select.value));
  container.replaceChildren();
  container.hidden = rows.length < 2;
  if (container.hidden) return;

  // Keep both choices through reordering, or replace just the missing listing.
  for (const i of [0,1]) pair[i] ??= rows.find(row => row !== pair[1-i]);

  const name = row => presentText(row.name, words);
  const address = row => {
    const place = row.location_withheld ? 'Location withheld' : presentAddress(row.address || row.city, cities, words);
    const region = place.split(', ').includes(row.province) ? '' : row.province;
    return [row.address_kind, place, region].filter(Boolean).join(' · ');
  };
  const toggle = el('button','Compare two providers');
  toggle.id = 'compare-toggle';
  toggle.className = 'quiet';
  toggle.type = 'button';
  toggle.setAttribute('aria-controls','compare-pair');
  toggle.setAttribute('aria-expanded',String(expanded));
  const panel = el('div');
  panel.id = 'compare-pair';
  panel.hidden = !expanded;
  toggle.addEventListener('click', () => {
    panel.hidden = !panel.hidden;
    toggle.setAttribute('aria-expanded', String(!panel.hidden));
  });
  const selectors = el('div');
  selectors.className = 'compare-selectors';
  const table = el('table');
  table.setAttribute('aria-label','Saved providers side by side');
  const note = el('p');
  const announcement = el('span');
  announcement.setAttribute('role','status');
  announcement.className = 'compare-announcement';

  const selects = ['First provider','Second provider'].map((label, i) => {
    const field = el('label', label);
    const select = el('select');
    for (const row of rows) select.append(new Option(name(row)+' · '+address(row),row.id));
    select.value = pair[i].id;
    select.addEventListener('change', () => {
      const next = byId.get(select.value);
      // Picking the opposite column swaps both providers without losing a choice.
      if (next === pair[1-i]) {
        pair[1-i] = pair[i];
        selects[1-i].value = pair[i].id;
      }
      pair[i] = next;
      draw();
      announcement.textContent = 'Comparing '+pair.map(name).join(' and ')+'.';
    });
    field.append(select);
    selectors.append(field);
    return select;
  });

  function draw() {
    table.replaceChildren();
    const titles = table.createTHead().insertRow();
    pair.forEach((row, i) => {
      const cell = el('th', name(row));
      cell.id = 'compare-name-'+i;
      cell.scope = 'col';
      cell.append(el('span',address(row)));
      titles.append(cell);
    });
    const facts = pair.map(row => ({...comparisonFacts(row),'My contact status':saved[row.id].status}));
    const lookups = pair.map(ontarioCapacityLookup);
    note.textContent = lookups.some(Boolean)
      ? 'In Ontario’s finder, search by name and check the address. '+ONTARIO_ROOM_NOTE
      : 'Licensed capacity counts authorized places. Confirm current openings, ages, fees and the care location with each provider.';
    for (const key of Object.keys(facts[0])) {
      const capacity = key === 'Licensed capacity';
      if (!facts.some(info => info[key]) && !(capacity && lookups.some(Boolean)) &&
          !['Ages listed','Past opening report'].includes(key)) continue;
      const group = table.createTBody();
      const title = el('th',key);
      title.colSpan = 2;
      title.scope = 'rowgroup';
      title.id = 'compare-field-'+table.tBodies.length;
      group.insertRow().append(title);
      const values = group.insertRow();
      facts.forEach((info, i) => {
        const cell = values.insertCell();
        cell.headers = title.id+' compare-name-'+i;
        if (capacity && lookups[i]) {
          const lookup = el('a','Check Ontario’s finder ↗');
          lookup.href = lookups[i];
          lookup.target = '_blank';
          lookup.rel = 'noopener noreferrer';
          cell.append(lookup);
          return;
        }
        cell.textContent = info[key] || 'Not supplied';
        if (!info[key]) cell.className = 'compare-unknown';
      });
    }
    const links = table.createTFoot().insertRow();
    for (const row of pair) {
      const jump = el('button','Call details');
      jump.className = 'quiet';
      jump.type = 'button';
      jump.setAttribute('aria-label','Call details for '+name(row));
      jump.addEventListener('click', () => {
        const entry = document.getElementById('sheet-'+row.id);
        entry.focus({preventScroll:true});
        entry.scrollIntoView({block:'start'});
      });
      links.insertCell().append(jump);
    }
  }
  draw();
  panel.append(selectors,announcement,table,note);
  container.append(toggle,panel);
}
