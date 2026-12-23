/* Opportunity Radar front end.
 *
 * Two rules shape this file:
 *  1. Every string that came from a job posting is written with textContent,
 *     never innerHTML. Descriptions are untrusted text and are never executed,
 *     and instructions found inside one are never acted on.
 *  2. Saved / applied / hidden / pasted roles live in localStorage only. They
 *     are never sent anywhere.
 */
'use strict';

const PAGE = 40;
const STORE = 'radar.v1';
const STALE_HOURS = 36;

const state = {
  roles: [], companies: [], status: null, tab: 'software',
  shown: PAGE, shownCheck: PAGE, shownDir: PAGE,
  local: { saved: [], applied: [], hidden: [], pasted: [] },
};

/* ---------- storage ---------- */
function loadLocal() {
  try {
    const raw = JSON.parse(localStorage.getItem(STORE) || '{}');
    for (const k of ['saved', 'applied', 'hidden', 'pasted']) {
      if (Array.isArray(raw[k])) state.local[k] = raw[k];
    }
  } catch (e) { /* corrupt or blocked storage: start clean */ }
}
function saveLocal() {
  try { localStorage.setItem(STORE, JSON.stringify(state.local)); }
  catch (e) { alert('This browser would not save your list (private mode?).'); }
}
const inList = (k, id) => state.local[k].includes(id);
function toggle(k, id) {
  const i = state.local[k].indexOf(id);
  if (i < 0) state.local[k].push(id); else state.local[k].splice(i, 1);
  saveLocal();
}

/* ---------- helpers ---------- */
const $ = (s) => document.querySelector(s);
const daysSince = (iso) => {
  if (!iso) return null;
  const t = Date.parse(iso + (iso.length === 10 ? 'T00:00:00' : ''));
  if (isNaN(t)) return null;
  return Math.floor((Date.now() - t) / 86400000);
};
const isNew = (r) => { const d = daysSince(r.date_first_seen); return d !== null && d <= 1; };

/* Only ever link out to a real web address. */
function safeUrl(u) {
  try {
    const url = new URL(u, location.href);
    return (url.protocol === 'https:' || url.protocol === 'http:') ? url.href : '';
  } catch (e) { return ''; }
}

function whenToApply(r) {
  if (r.deadline) return { text: 'Apply by ' + r.deadline, due: true };
  const d = daysSince(r.date_posted);
  if (d === null) return { text: 'No deadline listed.', due: false };
  const ago = d <= 0 ? 'today' : d === 1 ? '1 day ago' : d + ' days ago';
  return { text: 'No deadline listed, posted ' + ago + ', apply soon.', due: d > 60 };
}

const PLACES = {
  remote: (r) => r.remote,
  cville: (r) => /charlottesville/i.test(r.locations.join(' ')),
  nova: (r) => /\b(virginia|,\s*va\b|washington|dc\b|arlington|alexandria|mclean|reston|tysons)/i
    .test(r.locations.join(' ')),
  nyc: (r) => /\b(new york|nyc|manhattan|brooklyn|,\s*ny\b)/i.test(r.locations.join(' ')),
};

/* ---------- filtering ---------- */
function visible(bucket) {
  const q = $('#q').value.trim().toLowerCase();
  const term = $('#term').value;
  const place = $('#place').value;
  const elig = $('#elig').value;
  const view = $('#view').value;

  return state.roles.filter((r) => {
    if (r.closed) return false;
    if (!(r.tabs || [r.category]).includes(state.tab)) return false;

    const isCheck = r.eligibility === 'check_first';
    if (bucket === 'check' ? !isCheck : isCheck) return false;

    if (view === 'saved' && !inList('saved', r.id)) return false;
    if (view === 'applied' && !inList('applied', r.id)) return false;
    if (view === 'hidden') { if (!inList('hidden', r.id)) return false; }
    else if (inList('hidden', r.id)) return false;

    if (elig && r.eligibility !== elig) return false;
    if (term && r.term !== term) return false;
    if (place && !PLACES[place](r)) return false;
    if (q) {
      const hay = (r.title + ' ' + r.company + ' ' + r.locations.join(' ') + ' ' +
                   r.term + ' ' + (r.summary || '')).toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

function sortRoles(rows) {
  const mode = $('#sort').value;
  const rank = (r) => (r.eligibility === 'freshman_program' ? 0 : 1);
  const cmp = {
    fit: (a, b) => b.fit - a.fit,
    new: (a, b) => (b.date_first_seen || '').localeCompare(a.date_first_seen || ''),
    deadline: (a, b) => {
      if (!a.deadline && !b.deadline) return b.fit - a.fit;
      if (!a.deadline) return 1;
      if (!b.deadline) return -1;
      return a.deadline.localeCompare(b.deadline);
    },
  }[mode];
  /* Freshman programmes sit at the top of the main list whatever the sort. */
  return rows.sort((a, b) => rank(a) - rank(b) || cmp(a, b) || a.title.localeCompare(b.title));
}

/* ---------- rendering ---------- */
function card(r) {
  const node = $('#cardTpl').content.firstElementChild.cloneNode(true);
  if (r.eligibility === 'freshman_program') node.classList.add('is-freshman');

  const title = node.querySelector('.title');
  title.textContent = r.title;
  if (isNew(r)) {
    const tag = document.createElement('span');
    tag.className = 'new'; tag.textContent = 'New';
    title.appendChild(tag);
  }
  node.querySelector('.company').textContent = r.company;

  const bits = [r.locations.length ? r.locations.slice(0, 3).join(' · ') : 'Location not listed'];
  if (r.locations.length > 3) bits[0] += ' +' + (r.locations.length - 3);
  if (r.remote) bits.push('Remote');
  if (r.term) bits.push(r.term);
  if (r.pay) bits.push(r.pay);
  node.querySelector('.meta').textContent = bits.join('  ·  ');

  const el = node.querySelector('.elig');
  el.textContent = r.eligibility_text;
  el.classList.add(r.eligibility);

  const badges = node.querySelector('.badges');
  (r.badges || []).forEach((b) => {
    const s = document.createElement('span');
    s.className = 'badge'; s.textContent = b;
    badges.appendChild(s);
  });
  if (!badges.children.length) badges.remove();

  const ev = node.querySelector('.evidence');
  if (r.eligibility_evidence) {
    ev.textContent = '“' + r.eligibility_evidence + '”';
    const why = document.createElement('span');
    why.className = 'why'; why.textContent = r.eligibility_reason || '';
    ev.appendChild(why);
  } else if (r.eligibility_reason) {
    ev.textContent = r.eligibility_reason;
    ev.style.fontStyle = 'normal';
  } else { ev.remove(); }

  const sum = node.querySelector('.summary');
  if (r.summary) sum.textContent = r.summary; else sum.remove();

  const w = whenToApply(r);
  const when = node.querySelector('.apply-when');
  when.textContent = w.text;
  if (w.due) when.classList.add('due');

  node.querySelector('.fit').textContent = 'Fit ' + r.fit + '/100';
  const ul = node.querySelector('.fitreasons');
  (r.fit_reasons || []).forEach((x) => {
    const li = document.createElement('li'); li.textContent = x; ul.appendChild(li);
  });
  if (!ul.children.length) node.querySelector('.fitwrap').remove();

  const apply = node.querySelector('.apply');
  const href = safeUrl(r.url);
  if (href) { apply.href = href; }
  else { apply.replaceWith(Object.assign(document.createElement('span'),
    { className: 'note', textContent: 'No link on file' })); }

  const wire = (sel, key, onText, offText) => {
    const b = node.querySelector(sel);
    const paint = () => {
      const on = inList(key, r.id);
      b.textContent = on ? onText : offText;
      b.classList.toggle('on', on);
    };
    b.addEventListener('click', () => { toggle(key, r.id); paint(); if (key === 'hidden') render(); });
    paint();
  };
  wire('.save', 'saved', 'Saved', 'Save');
  wire('.applied', 'applied', 'Applied ✓', 'Applied');
  wire('.hide', 'hidden', 'Unhide', 'Hide');

  const seen = [];
  if (r.date_first_seen) seen.push('First seen ' + r.date_first_seen);
  if (r.source) seen.push('via ' + r.source.split(':')[0].replace('_', ' '));
  if (!r.description_fetched) seen.push('description could not be read');
  node.querySelector('.seen').textContent = seen.join(' · ');
  return node;
}

const ROUTE_LABEL = { apply: 'Apply', email: 'Email them', intro: 'Contact form or intro' };

/* Under 120 words, one specific fact about them, one line about your work, one
 * small ask. Brackets mark what you must personalise -- nothing here is sent
 * anywhere, and nothing about you is stored on the public site. */
function emailStarter(c) {
  // For a startup the one-liner is their own public description of the work,
  // so quoting it reads as interest. A fund's figures come from a regulatory
  // filing, and reciting those back reads as a database lookup -- so the
  // starter asks for something you actually read instead.
  const fact = c.kind === 'startup' && c.what
    ? `what you are building \u2014 ${c.what.replace(/\s+$/, '').replace(/\.$/, '')}`
    : '[one specific thing from their site, a letter or a talk \u2014 name it]';
  const ask = c.kind === 'startup'
    ? 'how your team handles [the specific problem you are curious about]'
    : 'how you think about [the part of the process you want to understand]';
  return [
    `Subject: First-year student \u2014 quick question about ${c.name}`,
    '',
    'Hi [name],',
    '',
    `I have been reading about ${c.name} and ${fact}.`,
    '',
    '[One sentence on the project of yours that connects to it, and what you built.]',
    '',
    `I am a first-year student at [your university]. Could I ask you 15 minutes about ${ask}? `
      + 'If a call is awkward, I would happily take on a small, well-defined piece of work instead.',
    '',
    'Thanks for reading,',
    '[Your name] \u2014 [your email]',
  ].join('\n');
}

function dirCard(c) {
  const node = $('#dirTpl').content.firstElementChild.cloneNode(true);
  node.querySelector('.title').textContent = c.name;

  const sub = [];
  if (c.city) sub.push(c.city);
  if (c.team_size) sub.push(c.team_size + ' people');
  if (c.aum) sub.push(c.aum + ' managed');
  node.querySelector('.company').textContent = sub.join('  \u00b7  ');

  const r = node.querySelector('.route');
  r.textContent = ROUTE_LABEL[c.route] || 'Contact form or intro';
  r.classList.add('route-' + (c.route || 'intro'));

  const meta = node.querySelector('.meta');
  const bits = [];
  if (c.stage) bits.push(c.stage);
  (c.tags || []).slice(0, 3).forEach((t) => bits.push(t));
  if (bits.length) meta.textContent = bits.join('  \u00b7  '); else meta.remove();

  const what = node.querySelector('.summary');
  if (c.what) what.textContent = c.what; else what.remove();

  const why = node.querySelector('.why');
  if (c.why_fit) why.textContent = c.why_fit; else why.remove();

  node.querySelector('.routewhy').textContent = c.route_reason || '';

  const open = node.querySelector('.apply');
  const href = safeUrl(c.careers_url || c.website);
  if (href) {
    open.href = href;
    open.textContent = c.route === 'apply' ? 'See the open role' : 'Their site';
  } else {
    open.remove();
  }

  const starter = node.querySelector('.starter');
  if (c.route === 'apply') {
    starter.remove();
  } else {
    starter.addEventListener('click', async () => {
      const text = emailStarter(c);
      try { await navigator.clipboard.writeText(text); starter.textContent = 'Copied'; }
      catch (e) { window.prompt('Copy this:', text); }
      setTimeout(() => { starter.textContent = 'Copy email starter'; }, 1800);
    });
  }

  const wire = (sel, key, onText, offText) => {
    const b = node.querySelector(sel);
    const paint = () => {
      const on = inList(key, c.id);
      b.textContent = on ? onText : offText;
      b.classList.toggle('on', on);
    };
    b.addEventListener('click', () => { toggle(key, c.id); paint(); if (key === 'hidden') render(); });
    paint();
  };
  wire('.save', 'saved', 'Saved', 'Save');
  wire('.hide', 'hidden', 'Unhide', 'Hide');

  const seen = [];
  if (c.contact_email) seen.push('Published address: ' + c.contact_email);
  if (c.source) seen.push('via ' + c.source);
  node.querySelector('.seen').textContent = seen.join('  \u00b7  ');
  return node;
}

const ROUTE_ORDER = { apply: 0, email: 1, intro: 2 };

function visibleCompanies(kind) {
  const q = $('#q').value.trim().toLowerCase();
  const view = $('#view').value;
  return state.companies.filter((c) => {
    if (c.kind !== kind) return false;
    if (view === 'saved' && !inList('saved', c.id)) return false;
    if (view === 'hidden') { if (!inList('hidden', c.id)) return false; }
    else if (inList('hidden', c.id)) return false;
    if (view === 'applied' || view === 'pasted') return false;
    if (q) {
      const hay = (c.name + ' ' + c.city + ' ' + c.what + ' ' + (c.tags || []).join(' ')).toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  }).sort((a, b) => (ROUTE_ORDER[a.route] ?? 3) - (ROUTE_ORDER[b.route] ?? 3)
    || (b.team_size || 0) - (a.team_size || 0)
    || a.name.localeCompare(b.name));
}

function renderDirectory() {
  const wrap = $('#dirwrap');
  const kind = state.tab === 'startups' ? 'startup' : 'fund';
  if (state.tab !== 'startups' && state.tab !== 'funds') { wrap.hidden = true; return; }
  wrap.hidden = false;

  const rows = visibleCompanies(kind);
  $('#dirtitle').textContent = kind === 'startup'
    ? 'Robotics startups to approach'
    : 'Small funds to contact';

  const counts = rows.reduce((a, c) => { a[c.route] = (a[c.route] || 0) + 1; return a; }, {});
  const note = kind === 'startup'
    ? `${rows.length} companies. ${counts.apply || 0} have a role already on this site, `
      + `${counts.email || 0} publish an address on their own site, `
      + `${counts.intro || 0} need a contact form or an introduction.`
    : `${rows.length} firms from the SEC's public Form ADV filings. Form ADV does not `
      + 'record strategy, so each is marked unconfirmed until you check their own site.';
  $('#dirnote').textContent = rows.length ? note : '';

  const list = $('#dirlist');
  list.textContent = '';
  if (!rows.length) {
    const p = document.createElement('p');
    p.className = 'empty';
    p.textContent = kind === 'fund'
      ? 'No small funds yet. The SEC source needs a contact address configured before '
        + 'it will make a request; nothing is shown rather than filling this with guesses.'
      : 'No companies match this search.';
    list.appendChild(p);
    $('#moreDir').hidden = true;
    return;
  }
  rows.slice(0, state.shownDir).forEach((c) => list.appendChild(dirCard(c)));
  $('#moreDir').hidden = rows.length <= state.shownDir;
  $('#moreDir').textContent = 'Show more (' + (rows.length - state.shownDir) + ' left)';
}

/* A role the user typed in themselves. Same card shape, no eligibility claim. */
function pastedToRole(p, i) {
  return {
    id: 'pasted-' + i, title: p.title, company: p.company, url: p.url || '',
    locations: [], term: '', pay: '', deadline: p.deadline || '',
    date_posted: p.added, date_first_seen: p.added, source: 'pasted by me',
    tabs: ['software', 'robotics', 'funds', 'startups'], category: 'software',
    remote: false, closed: false, fit: 0, fit_reasons: [], badges: [],
    eligibility: 'check_first', eligibility_text: 'Check first',
    eligibility_evidence: '', eligibility_reason: p.notes || 'Added by you.',
    summary: '', description_fetched: false,
  };
}

function fill(el, rows, limit) {
  el.textContent = '';
  rows.slice(0, limit).forEach((r) => el.appendChild(card(r)));
  return rows.length;
}

function render() {
  if ($('#view').value === 'pasted') {
    $('#dirwrap').hidden = true;
    const rows = state.local.pasted.map(pastedToRole);
    fill($('#list'), rows, 999);
    $('#count').textContent = rows.length + ' role' + (rows.length === 1 ? '' : 's') +
      ' you pasted. Saved in this browser only.';
    if (!rows.length) $('#list').innerHTML = '<p class="empty">Nothing pasted yet.</p>';
    $('#checkwrap').hidden = true;
    return;
  }
  $('#checkwrap').hidden = false;

  // The startups tab is a directory only -- there are no postings behind it.
  if (state.tab === 'startups') {
    document.querySelector('.controls').classList.add('dir-only');
    $('#list').textContent = '';
    $('#count').textContent = '';
    $('#checkwrap').hidden = true;
    renderDirectory();
    return;
  }

  document.querySelector('.controls').classList.remove('dir-only');
  const main = sortRoles(visible('main'));
  const check = sortRoles(visible('check'));

  const total = fill($('#list'), main, state.shown);
  if (!total) {
    $('#list').textContent = '';
    const p = document.createElement('p');
    p.className = 'empty';
    p.textContent = 'No roles match here. There are ' + check.length +
      ' more in “Check first” below.';
    $('#list').appendChild(p);
  } else if (total > state.shown) {
    const b = document.createElement('button');
    b.className = 'ghost wide';
    b.textContent = 'Show more (' + (total - state.shown) + ' left)';
    b.addEventListener('click', () => { state.shown += PAGE; render(); });
    $('#list').appendChild(b);
  }

  const fresh = main.filter((r) => r.eligibility === 'freshman_program').length;
  const open = main.length - fresh;
  const newToday = main.filter(isNew).length;
  $('#count').textContent =
    `${fresh} freshman program${fresh === 1 ? '' : 's'} · ${open} open to you · ` +
    `${newToday} new today · ${check.length} to check first`;

  renderDirectory();
  fill($('#checklist'), check, state.shownCheck);
  $('#checkcount').textContent = check.length + ' roles to check first';
  $('#moreCheck').hidden = check.length <= state.shownCheck;
  $('#moreCheck').textContent = 'Show more (' + (check.length - state.shownCheck) + ' left)';
}

/* ---------- header, alerts, elsewhere panel ---------- */
function renderStatus() {
  const s = state.status;
  const box = $('#alerts');
  if (!s) { $('#updated').textContent = 'Data did not load.'; return; }

  const when = new Date(s.generated_at);
  const hours = (Date.now() - when.getTime()) / 3600000;
  $('#updated').textContent = 'Last updated ' + when.toLocaleString() +
    ' · ' + (s.counts ? s.counts.shown : state.roles.length) + ' roles on file';

  const alerts = [];
  if (hours > STALE_HOURS) {
    alerts.push('This data is ' + Math.round(hours) + ' hours old. The daily run has not ' +
      'finished since then, so new roles are missing and closed ones may still be listed.');
  }
  const failed = (s.failed_sources || []);
  if (failed.length) {
    alerts.push(failed.length + ' source' + (failed.length === 1 ? '' : 's') +
      ' failed on the last run (' + failed.slice(0, 4).join(', ') +
      (failed.length > 4 ? ', …' : '') + '). Whatever they returned before is kept, so ' +
      'anything only they supply may be missing or out of date.');
  }
  alerts.forEach((t) => {
    const d = document.createElement('div');
    d.className = 'alert'; d.textContent = t;
    box.appendChild(d);
  });
}

/* Pre-filled searches on the sites this project does not read. */
const ELSEWHERE = {
  'Software / CS': 'software engineering intern 2027',
  'Robotics & mechatronics': 'robotics mechatronics intern 2027',
  'Hedge funds': 'hedge fund investment intern 2027',
  'Quant': 'quantitative trading research intern 2027',
};
function renderElsewhere() {
  const box = $('#elsewhere');
  for (const [label, q] of Object.entries(ELSEWHERE)) {
    const h = document.createElement('h4'); h.textContent = label;
    const p = document.createElement('p'); p.style.margin = '0';
    const links = [
      ['LinkedIn', 'https://www.linkedin.com/jobs/search/?f_TPR=r604800&keywords=' + encodeURIComponent(q)],
      ['Indeed', 'https://www.indeed.com/jobs?fromage=7&q=' + encodeURIComponent(q)],
      ['Handshake', 'https://app.joinhandshake.com/stu/postings?query=' + encodeURIComponent(q)],
    ];
    links.forEach(([name, href]) => {
      const a = document.createElement('a');
      a.href = href; a.target = '_blank'; a.rel = 'noopener noreferrer';
      a.textContent = name;
      p.appendChild(a);
    });
    box.appendChild(h); box.appendChild(p);
  }
}

/* ---------- wiring ---------- */
function termOptions() {
  const terms = [...new Set(state.roles.map((r) => r.term).filter(Boolean))].sort();
  terms.forEach((t) => {
    const o = document.createElement('option');
    o.value = t; o.textContent = t;
    $('#term').appendChild(o);
  });
}

function wireControls() {
  ['#q', '#sort', '#term', '#place', '#elig', '#view'].forEach((sel) => {
    $(sel).addEventListener('input', () => {
      state.shown = PAGE; state.shownCheck = PAGE; state.shownDir = PAGE; render();
    });
  });
  $('#clear').addEventListener('click', () => {
    $('#q').value = ''; ['#term', '#place', '#elig'].forEach((s) => ($(s).value = ''));
    $('#view').value = 'all'; $('#sort').value = 'fit';
    state.shown = PAGE; state.shownCheck = PAGE; render();
  });
  $('#moreCheck').addEventListener('click', () => { state.shownCheck += PAGE; render(); });

  document.querySelectorAll('.tab').forEach((t) => {
    t.addEventListener('click', () => {
      document.querySelectorAll('.tab').forEach((x) => x.setAttribute('aria-selected', 'false'));
      t.setAttribute('aria-selected', 'true');
      state.tab = t.dataset.tab;
      state.shown = PAGE; state.shownCheck = PAGE; state.shownDir = PAGE;
      render();
    });
  });
  $('#moreDir').addEventListener('click', () => { state.shownDir += PAGE; render(); });

  $('#pasteForm').addEventListener('submit', (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    state.local.pasted.push({
      title: (f.get('title') || '').trim(), company: (f.get('company') || '').trim(),
      url: (f.get('url') || '').trim(), deadline: f.get('deadline') || '',
      notes: (f.get('notes') || '').trim(), added: new Date().toISOString().slice(0, 10),
    });
    saveLocal(); e.target.reset(); $('#view').value = 'pasted'; render();
  });

  $('#export').addEventListener('click', () => {
    const blob = new Blob([JSON.stringify(state.local, null, 1)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'opportunity-radar-list.json';
    a.click(); URL.revokeObjectURL(a.href);
  });

  $('#import').addEventListener('change', async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    try {
      const data = JSON.parse(await file.text());
      for (const k of ['saved', 'applied', 'hidden']) {
        if (Array.isArray(data[k])) state.local[k] = [...new Set([...state.local[k], ...data[k].filter((x) => typeof x === 'string')])];
      }
      if (Array.isArray(data.pasted)) {
        data.pasted.filter((p) => p && typeof p.title === 'string').forEach((p) => {
          state.local.pasted.push({
            title: String(p.title), company: String(p.company || ''),
            url: String(p.url || ''), deadline: String(p.deadline || ''),
            notes: String(p.notes || ''), added: String(p.added || '').slice(0, 10),
          });
        });
      }
      saveLocal(); render();
    } catch (err) { alert('That file is not an Opportunity Radar export.'); }
    e.target.value = '';
  });
}

async function main() {
  loadLocal();
  wireControls();
  renderElsewhere();
  try {
    const [roles, status, companies] = await Promise.all([
      fetch('data/roles.json', { cache: 'no-cache' }).then((r) => r.json()),
      fetch('data/status.json', { cache: 'no-cache' }).then((r) => r.json()).catch(() => null),
      fetch('data/companies.json', { cache: 'no-cache' }).then((r) => r.json())
        .catch(() => ({ companies: [] })),
    ]);
    state.roles = roles.roles || [];
    state.companies = companies.companies || [];
    state.status = status || { generated_at: roles.generated_at };
  } catch (e) {
    $('#updated').textContent = 'Could not load the role data.';
    $('#list').innerHTML = '<p class="empty">The data files did not load. If this is the live ' +
      'site, the daily run may have failed.</p>';
    return;
  }
  termOptions();
  renderStatus();
  render();
}
main();
