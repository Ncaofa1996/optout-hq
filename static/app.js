/* OptOutHQ front end: plain JS, no build step. */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

const STATE = {
  view: 'dashboard',
  overview: null,
  filters: { q: '', status: '', type: '', group: '', page: 1 },
  dir: { q: '', type: '', page: 1 },
  history: { page: 1 },
  siteNotes: {},        // notes on the first 15 sites that are typed but not saved
  folds: new Set(),     // what is unfolded there
  lookSite: null,       // the site you chose to answer again
  report: { text: '', read: null, untick: new Set(), pick: {}, sure: false },      // an Optery report you are looking through
  scan: null,
  optery: null,
  people: [],
  active: null,
  newPerson: false,
  pollTimer: null,
  openGroup: null,      // the group of steps that is unfolded; null means the first one
  openMore: false,
  opened: new Set(),    // what you opened since the page loaded, so the next button can be "I sent it"
};

const place = p => [p.city, p.region].filter(Boolean).join(', ');

function esc(value) {
  return String(value == null ? '' : value)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function fmtDate(ts) {
  if (!ts) return '--';
  const d = new Date(ts * 1000);
  return d.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
}

function timeAgo(ts) {
  if (!ts) return '';
  const s = Math.max(1, Math.floor(Date.now() / 1000 - ts));
  if (s < 60) return s + 's ago';
  if (s < 3600) return Math.floor(s / 60) + 'm ago';
  if (s < 86400) return Math.floor(s / 3600) + 'h ago';
  return Math.floor(s / 86400) + 'd ago';
}

function pill(status, label) {
  return `<span class="pill ${esc(status)}">${esc(label || status)}</span>`;
}

function toast(message, isError) {
  const node = $('#toast');
  node.textContent = message;
  node.className = 'toast' + (isError ? ' error' : '');
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => node.classList.add('hidden'), 4200);
}

async function api(path, options) {
  const res = await fetch(path, options ? {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-OptOut-Token': $('meta[name="optout-token"]').content,
    },
    body: JSON.stringify(options),
  } : {});
  let data = null;
  try { data = await res.json(); } catch (e) { data = {}; }
  if (!res.ok) throw new Error(data.error || ('Request failed (' + res.status + ')'));
  return data;
}

/* ---------- profile modal ---------- */

async function openProfile(mode) {
  const places = await api('/api/places');
  const isNew = mode === 'new';
  const profile = isNew ? {} : ((STATE.overview && STATE.overview.profile) || {});
  const options = `<option value="auto" ${profile.place ? '' : 'selected'}>Work it out from my state (recommended)</option>`
    + places.map(p => `<option value="${esc(p.value)}" ${p.value === profile.place ? 'selected' : ''}>${esc(p.label)}</option>`).join('');
  $('#modal').innerHTML = `
    <div class="modal">
      <div class="spread" style="margin-bottom:6px">
        <h2 style="margin:0;font-size:20px">${isNew ? 'Add a person' : (profile.name ? 'Edit profile' : 'Set up your profile')}</h2>
        <button class="btn ghost" data-act="close-modal">Close</button>
      </div>
      <p class="muted" style="margin-top:0">The engine keeps your answers on this computer. No street address, no birthday, no ID.</p>
      <div class="form-grid">
        <label class="field full">Full legal name<input id="p-name" value="${esc(profile.name || '')}" placeholder="Jane Doe"></label>
        <label class="field">Email (brokers reply here)<input id="p-email" type="email" value="${esc(profile.email || '')}" placeholder="you@example.com"></label>
        <label class="field">Other emails brokers may hold (optional)<input id="p-email2" value="${esc(profile.email2 || '')}" placeholder="old@example.com"></label>
        <label class="field">City (the scan needs it)<input id="p-city" value="${esc(profile.city || '')}" placeholder="Cleveland"></label>
        <label class="field">State / region<input id="p-region" value="${esc(profile.region || '')}" placeholder="Ohio"></label>
        <label class="field full">Country or territory<input id="p-country" value="${esc(profile.country || 'United States')}"></label>
        <label class="field full">Where you live (decides which privacy law the letters cite)
          <select id="p-place">${options}</select>
          <small class="muted">Some states, such as Ohio, have no privacy law to cite. Letters there rely on the broker's own privacy policy.</small>
        </label>
      </div>
      <div class="row" style="margin-top:18px;justify-content:flex-end">
        <button class="btn" data-act="close-modal">Cancel</button>
        <button class="btn primary" data-act="save-profile" data-new="${isNew ? '1' : ''}">${isNew ? 'Create person' : 'Save profile'}</button>
      </div>
    </div>`;
  STATE.newPerson = isNew;
  $('#modal').classList.remove('hidden');
}

async function askForCity() {
  await openProfile();
  $('#p-city').focus();
}

function closeModal() { $('#modal').classList.add('hidden'); $('#modal').innerHTML = ''; }

async function saveProfile() {
  const body = {
    name: $('#p-name').value.trim(), email: $('#p-email').value.trim(),
    email2: $('#p-email2').value.trim(), city: $('#p-city').value.trim(),
    region: $('#p-region').value.trim(), country: $('#p-country').value.trim(),
    place: $('#p-place').value,
  };
  const isNew = STATE.newPerson;
  if (isNew) await saveSiteNotes();
  const data = await api(isNew ? '/api/person' : '/api/profile', body);
  closeModal();
  if (isNew) { STATE.siteNotes = {}; startOver(); }
  STATE.newPerson = false;
  await reload();                    // first, so that the message counts the new list
  const sites = `Broker list ready: ${STATE.overview.kpis.sites} sites.`;
  if (isNew) {
    toast(`Added ${data.profile.name}. ${sites}`);
  } else {
    toast(`Profile saved. ${sites}`);
  }
  return data;
}

/* What was on screen belongs to the person before. */
function startOver() {
  STATE.lookSite = null;
  STATE.report = { text: '', read: null, untick: new Set(), pick: {}, sure: false };
  STATE.opened.clear();
}

/* ---------- nav ---------- */

function renderWho(o) {
  const p = o.profile;
  const people = STATE.people || [];
  const active = STATE.active;
  const opts = people.map(x => `<option value="${esc(x.slug)}" ${x.slug === active ? 'selected' : ''}>${esc(x.name)}</option>`).join('');
  const switcher = people.length > 1 ? `<select id="who-switch" title="Switch person" aria-label="Switch person">${opts}</select>` : '';
  let who;
  if (!p) {
    who = `<button class="btn small" data-act="open-profile">Set up profile</button>`;
  } else if (switcher) {             // the menu shows the name already
    who = `<button class="btn small" data-act="open-profile">Edit</button>`;
  } else {
    const initials = p.name.split(/\s+/).map(w => w[0]).slice(0, 2).join('').toUpperCase();
    who = `<span class="avatar">${esc(initials)}</span><span>${esc(p.name)}<br><small>${esc(place(p))}</small></span>
    <button class="btn small" data-act="open-profile">Edit</button>`;
  }
  $('#who').innerHTML = `<button class="btn small" data-act="new-person">+ Person</button>${switcher}${who}`;
}

function setActiveNav() {
  $$('#nav a').forEach(a => a.classList.toggle('active', a.dataset.view === STATE.view));
}

/* ---------- dashboard ---------- */

function pipelineHtml(pipe) {
  const max = Math.max(1, ...pipe.map(p => p.count));
  return pipe.map(p => `
    <div class="pipe-row">
      <span>${esc(p.label)}</span>
      <div class="pipe-track"><div class="pipe-fill ${esc(p.key)}" style="width:${(100 * p.count / max).toFixed(1)}%"></div></div>
      <span class="right"><b>${p.count}</b></span>
    </div>`).join('');
}

function chartHtml(activity) {
  const max = Math.max(1, ...activity.map(a => a.count));
  const bars = activity.map(a => `<div class="bar ${a.count ? 'has' : ''}" title="${a.count} event(s)" style="height:${Math.max(2, 90 * a.count / max)}%"></div>`).join('');
  return `<div class="chart">${bars}</div>
    <div class="chart-axis"><span>${activity.length} days ago</span><span>today</span></div>`;
}

function typesHtml(types) {
  return types.map(t => `
    <div class="pipe-row" style="--name:170px;--end:74px">
      <span>${esc(t.label)}</span>
      <div class="pipe-track"><div class="pipe-fill" style="width:${(100 * t.total / Math.max(1, ...types.map(x => x.total))).toFixed(1)}%;background:#22a06b"></div></div>
      <span class="right muted">${t.resolved}/${t.total}</span>
    </div>`).join('');
}

function scanHtml() {
  const scan = STATE.scan || {};
  if (!scan.running) return '';
  const done = scan.total ? Math.round(100 * scan.done / scan.total) : 0;
  return `<div class="card scan-card" style="margin-bottom:18px">
    <b>Scanning${scan.person ? ' for ' + esc(scan.person) : ''}</b>
    <span class="muted">${esc(scan.current || '')}</span>
    <div class="progress"><div style="width:${done}%"></div></div>
    <span class="muted nowrap">${scan.done}/${scan.total}</span>
  </div>`;
}

function resultHtml(status, count, label, hint, tone, group) {
  return `<button class="card kpi ${tone ? 'tone-' + tone : ''}" data-act="show-list" data-status="${esc(status)}" data-group="${esc(group || '')}" ${count ? '' : 'disabled'}>
    <span class="n">${count}</span><span class="l">${esc(label)}</span><span class="hint">${esc(hint)}</span></button>`;
}

/* 1. What needs my attention? The steps come from steps.py, in order. One group is open at a
   time, so one filled button is in view. */
function attentionHtml(o) {
  const groups = o.attention;
  if (!groups.length) return `<div class="card empty"><b>Nothing needs you right now</b>What comes next is below.</div>`;
  const open = groups.some(g => g.key === STATE.openGroup) ? STATE.openGroup : groups[0].key;
  return `<div class="next">${groups.map(g => {
    const many = !!g.act;                                  // one button does the whole group
    return `<details class="card step" name="next" data-group="${esc(g.key)}" ${g.key === open ? 'open' : ''}>
      <summary><span class="step-title">${esc(g.title)}</span><span class="count" aria-label="${brokers(g.count)}">${g.count}</span></summary>
      <p class="muted">${esc(g.why)}</p>
      ${many ? `<button class="btn primary" data-act="${esc(g.act)}">${esc(g.button)}</button>` : ''}
      <ul class="steps">${g.items.map((i, n) => `
        <li><div><b>${esc(i.name)}</b> ${pill(i.status, i.status_label)}<p class="muted">${esc(i.say)}</p></div>
          ${openButton(i, many ? 'Details' : i.button, many ? 'ghost' : (n === 0 ? 'primary' : ''))}</li>`).join('')}</ul>
      ${g.count > g.items.length ? listButton('', g.key, `See all ${g.count}`) : ''}
    </details>`;
  }).join('')}</div>`;
}

/* 2. What was completed? */
function doneHtml(o) {
  const k = o.kpis;
  return `<p class="muted part-note">You asked ${k.requested} of ${k.sites} sites. These results mean different things, so they are never added together.</p>
  <div class="grid kpis">
    ${resultHtml('', k.requested, 'Requests sent', 'by you', '', 'asked')}
    ${resultHtml('verified', k.verified, 'Verified gone', 'you looked afterwards', 'good')}
    ${resultHtml('claimed', k.claimed, 'Broker says removed', 'their word only', 'info')}
    ${resultHtml('no_record', k.no_record, 'No record', 'they say they hold nothing', '')}
    ${resultHtml('opted_out', k.opted_out, 'Opt-out only', 'deletion not confirmed', 'warn')}
  </div>
  <div class="card">
    <h3>Finished lately</h3>
    ${o.done.length ? historyHtml(o.done) : '<p class="muted">Nothing yet. Letters you send and listings you check appear here.</p>'}
    <a class="btn ghost" href="#/history">See the full history</a>
  </div>`;
}

/* Before any request: which sites have a listing at all? It leaves the dashboard when every site has an answer. */
function lookupCardHtml(o) {
  const w = o.upcoming.work.find(x => x.key === 'lookup');
  return w ? `<div class="card lookup-card"><div><b>${esc(w.title)}</b><p class="muted">${esc(w.why)}</p></div>
    <button class="btn ${o.attention.length ? '' : 'primary'}" data-act="${esc(w.act)}">${esc(w.button)}</button></div>` : '';
}

/* 3. What is next? */
function upcomingHtml(o) {
  const looking = o.upcoming.work.some(w => w.key === 'lookup');
  const u = { ...o.upcoming, work: o.upcoming.work.filter(w => w.key !== 'lookup') };
  const quiet = !o.attention.length && !looking;           // then the first new task is the main button
  return `<div class="grid two" style="align-items:start">
    <div class="card">
      <h3>Replies you are waiting for</h3>
      ${u.items.length ? `<p class="muted">It is their turn. If a date passes, the broker moves up to "What needs my attention?".</p>
      <ul class="steps">${u.items.map(i => `<li><div><b>${esc(i.name)}</b><p class="muted">${i.due_at ? 'Due ' + esc(fmtDate(i.due_at)) : 'No date set'}</p></div>${openButton(i, 'Details', 'ghost')}</li>`).join('')}</ul>
      ${u.count > u.items.length ? listButton('', 'waiting', `See all ${u.count}`) : ''}` : '<p class="muted">None. You have no requests out.</p>'}
    </div>
    <div class="card">
      <h3>New work, when you are ready</h3>
      ${u.work.length ? `<ul class="steps">${u.work.map((w, n) => `<li><div><b>${esc(w.title)}</b><p class="muted">${esc(w.why)}</p></div>
        ${w.act ? `<button class="btn ${quiet && n === 0 ? 'primary' : ''}" data-act="${esc(w.act)}">${esc(w.button)}</button>` : ''}</li>`).join('')}</ul>`
      : '<p class="muted">Every people-search company on your list has been handled.</p>'}
      <div class="row"><a class="btn ghost" href="#/removals">Choose letters yourself</a><a class="btn ghost" href="#/exposure">All brokers</a></div>
    </div>
  </div>`;
}

const brokers = n => `${n} broker${n === 1 ? '' : 's'}`;
const openButton = (row, text, tone) => `<button class="btn ${tone}" data-act="open-broker" data-key="${esc(row.key)}" aria-label="${esc(text + ': ' + row.name)}">${esc(text)}</button>`;
const listButton = (status, group, text) => `<button class="btn ghost" data-act="show-list" data-status="${esc(status)}" data-group="${esc(group)}">${esc(text)}</button>`;

/* The three answers in one line each, before any scrolling. */
function answersHtml(o) {
  const need = o.attention.reduce((sum, g) => sum + g.count, 0);
  const k = o.kpis;
  const u = o.upcoming;
  const next = u.items.length && u.items[0].due_at ? `Next reply due ${fmtDate(u.items[0].due_at)}`
    : (u.work.length ? u.work[0].title : 'Nothing planned');
  const answer = (id, question, text) => `<button data-act="jump" data-to="${id}"><span>${question}</span><b>${esc(text)}</b></button>`;
  return `<div class="answers card">
    ${answer('attention', 'What needs my attention?', need ? brokers(need) : 'Nothing')}
    ${answer('done', 'What was completed?', `${k.requested} sent, ${k.verified} verified gone`)}
    ${answer('upcoming', 'What is next?', next)}
  </div>`;
}

function historyHtml(events) {
  return `<ul class="feed">${events.map(e => `
    <li><span class="dot ${esc(e.kind)}"></span><time title="${esc(new Date(e.ts * 1000).toLocaleString())}">${esc(fmtDate(e.ts))}</time>
      <span class="grow">${esc(e.message)}</span>
      ${e.broker ? `<button class="btn small" data-act="open-broker" data-key="${esc(e.broker)}" aria-label="Open the broker for: ${esc(e.message)}">Open</button>` : ''}</li>`).join('')}</ul>`;
}

/* Every page is one click away. A very long list gets a menu instead of a wall of numbers. */
function pagesHtml(act, page, total, size) {
  const pages = Math.max(1, Math.ceil(total / size));
  if (pages === 1) return '';
  const all = Array.from({ length: pages }, (_, n) => n + 1);
  return `<nav class="pages" aria-label="Pages">${pages > 30
    ? `<label class="field">Page<select data-pages="${act}">${all.map(n => `<option ${n === page ? 'selected' : ''}>${n}</option>`).join('')}</select></label>`
    : all.map(n => `<button class="btn small" data-act="${act}" data-page="${n}" ${n === page ? 'aria-current="page"' : ''}>${n}</button>`).join('')}</nav>`;
}

/* Look yourself up. One site at a time: open it, come back, say what you saw, and the next one is there. */
async function viewLookup() {
  const d = await api('/api/lookup');
  const site = d.sites.find(s => s.site === STATE.lookSite) || d.sites.find(s => s.state === 'todo');
  const answers = { listed: ['exposed', 'Listed'], clear: ['clear', 'Not listed'], unsure: ['review', "Couldn't tell"] };
  const mark = s => s.answer ? pill(...answers[s.answer]) : '';
  const again = s => `<li><div><b>${esc(s.name)}</b> ${mark(s)}<p class="muted">${esc([s.state === 'settled' ? s.why : '', s.at ? 'You looked on ' + fmtDate(s.at) : ''].filter(Boolean).join(' '))}</p></div>
    <button class="btn" data-act="look-site" data-site="${esc(s.site)}" aria-label="${s.answer ? 'Change the answer for' : 'Look at'} ${esc(s.name)}">${s.answer ? 'Change' : 'Look anyway'}</button></li>`;
  const card = s => {
    const opened = STATE.opened.has('look:' + s.site);
    const choice = (answer, text) => `<button class="choice" data-act="look-answer" data-site="${esc(s.site)}" data-answer="${answer}" aria-pressed="${s.answer === answer}" ${opened ? '' : 'disabled'}>${text}</button>`;
    return `<section class="card site next-site" id="look-card" aria-labelledby="look-name">
      <div class="site-head"><h2 id="look-name">${esc(s.name)}</h2>${mark(s)}</div>
      <p class="muted">Run by ${esc(s.company)}</p>
      ${s.hint ? `<p>${esc(s.hint)}</p>` : ''}
      <a class="btn open-site ${opened ? '' : 'primary'}" target="_blank" rel="noopener noreferrer" href="${esc(s.url)}" data-opened="${esc('look:' + s.site)}">Search for yourself on ${esc(s.name)}</a>
      <p class="muted small">If the site asks whether you are human, answer it there. If the page is broken, choose "Couldn't tell".</p>
      <div class="choices three" role="group" aria-label="Are you listed on ${esc(s.name)}?">
        ${choice('listed', "I'm listed")}${choice('clear', 'Not listed')}${choice('unsure', "Couldn't tell")}</div>
      <div class="row">${opened ? '' : `<button class="btn ghost" data-act="look-seen" data-site="${esc(s.site)}">I already looked</button>`}
        ${STATE.lookSite ? '<button class="btn ghost" data-act="look-site" data-site="">Back to the next site</button>' : ''}</div>
    </section>`;
  };
  const unsure = d.sites.filter(s => s.state === 'unsure');
  const done = d.sites.filter(s => ['listed', 'clear', 'settled'].includes(s.state));
  const fold = (id, title, body) => `<details class="fold" data-fold="look:${id}" ${STATE.folds.has('look:' + id) ? 'open' : ''}><summary>${title}</summary>${body}</details>`;
  const removal = d.listed ? `<button class="btn ${site ? '' : 'primary'}" data-act="show-list" data-status="" data-group="listed">See your removal list (${d.listed})</button>` : '';
  return `<div class="page-head"><h1>Look yourself up</h1><p>Find out where you are listed before you ask anyone to remove you. Nothing is sent from here.</p></div>
  ${d.city ? '' : `<div class="banner"><div><b>Add your city first</b><p>Without it, most search pages find nothing, which can look like good news.</p><button class="btn" data-act="add-city">Add your city</button></div></div>`}
  <div class="card site-progress"><div class="spread"><b>${d.total - d.left} of ${d.total} sites answered</b><span class="muted small">${brokers(d.listed)} on your removal list</span></div>
    <div class="progress" role="progressbar" aria-label="Sites answered" aria-valuemin="0" aria-valuemax="${d.total}" aria-valuenow="${d.total - d.left}"><div style="width:${100 * (d.total - d.left) / Math.max(1, d.total)}%"></div></div></div>
  ${site ? card(site) : `<div class="card"><b>Every site has an answer</b><p class="muted">${d.listed ? 'Next, ask the companies that list you to remove you.' : 'You have no listings waiting for a request.'} Sites add people again, so look again from time to time.</p></div>`}
  ${removal ? `<div class="row look-next">${removal}</div>` : ''}
  <div class="card look-more">
    ${fold('report', 'Add results from an Optery report', reportHtml())}
    ${unsure.length ? fold('unsure', `Couldn't tell (${unsure.length})`, `<ul class="steps">${unsure.map(again).join('')}</ul>`) : ''}
    ${done.length ? fold('done', `Answered (${done.length})`, `<ul class="steps">${done.map(again).join('')}</ul>`) : ''}
  </div>`;
}

/* An Optery report: choose the file, see which companies it names, then add the ones you ticked. */
function reportHtml() {
  const { text, read, pick, sure } = STATE.report;
  const p = STATE.overview.profile;
  if (!read) {
    return `<p>Results will be added for <b>${esc(p.name)}</b>, the person selected now.</p>
      <p class="muted">Choose the Exposure Report you downloaded from Optery. It is read on this computer and not kept.</p>
      <label class="field">Exposure Report (PDF)<input type="file" id="report-file" accept="application/pdf,.pdf"></label>
      <details class="fold" data-fold="look:paste" ${STATE.folds.has('look:paste') ? 'open' : ''}><summary>Paste the text instead</summary>
        <label class="field">Text of the report<textarea id="report-text" rows="5">${esc(text)}</textarea></label></details>
      <button class="btn" data-act="report-read">Read the report</button>`;
  }
  const add = read.found.filter(f => f.can_add);
  const rest = read.found.filter(f => !f.can_add);
  const count = add.filter(f => !STATE.report.untick.has(f.key)).length + Object.keys(pick).length;
  const any = add.length || read.ambiguous.some(a => a.could_be.some(o => o.can_add));
  return `<p>${read.date ? `Report of ${esc(fmtDate(new Date(read.date + 'T12:00').getTime() / 1000))}. ` : ''}${add.length ? `It names ${add.length === 1 ? 'one company' : add.length + ' companies'} you can add to your removal list.` : 'It names no company that can be added.'} Nothing is saved yet.</p>
    ${add.length ? `<ul class="ticks">${add.map(f => `<li><label><input type="checkbox" class="report-box" value="${esc(f.key)}" ${STATE.report.untick.has(f.key) ? '' : 'checked'}><span><b>${esc(f.sites.join(', '))}</b><span class="muted">${esc(f.name)}</span></span></label></li>`).join('')}</ul>` : ''}
    ${read.ambiguous.length ? `<h3>Which company is it?</h3><p class="muted">These names fit more than one company. The picture in the report shows which one it is. If you are not sure, leave it out.</p>
      <ul class="ticks">${read.ambiguous.map((a, n) => `<li><label class="field" for="pick-${n}">${esc(a.line)}<select id="pick-${n}" class="report-pick" data-line="${esc(a.line)}"><option value="">Leave it out</option>${a.could_be.map(o =>
        `<option value="${esc(o.key)}" ${pick[a.line] === o.key ? 'selected' : ''} ${o.can_add ? '' : 'disabled'}>${esc(o.name)}${o.can_add ? '' : ` (${esc(o.status_label.toLowerCase())})`}</option>`).join('')}</select></label></li>`).join('')}</ul>` : ''}
    ${rest.length ? `<p class="muted">Already handled: ${rest.map(f => `${esc(f.sites.join(', '))} (${esc(f.status_label.toLowerCase())})`).join(', ')}.</p>` : ''}
    ${read.others.length ? `<p class="muted">Named, but not on your broker list, so deal with these on their own sites: ${read.others.map(esc).join(', ')}.</p>` : ''}
    ${read.unknown.length ? `<details class="fold" data-fold="look:unknown" ${STATE.folds.has('look:unknown') ? 'open' : ''}><summary>Lines the app did not recognise (${read.unknown.length})</summary><p class="muted">Some may be sites. Deal with those yourself: ${read.unknown.map(esc).join(', ')}.</p></details>` : ''}
    ${any ? `<div class="${read.names_you ? 'whose' : 'warn whose danger'}">${read.names_you ? '' : `<p><b>This report does not name ${esc(p.name)}.</b> It may belong to somebody else. If it does, switch to that person first.</p>`}
      <label><input type="checkbox" id="report-sure" ${sure ? 'checked' : ''}><span>${read.names_you ? `This report is about <b>${esc(p.name)}</b>.` : `I checked: this report is about <b>${esc(p.name)}</b>, even though it does not name them.`}</span></label></div>` : ''}
    <div class="row">${any ? `<button class="btn primary" id="report-add" data-act="report-add" ${count && sure ? '' : 'disabled'}>Add ${count} for ${esc(p.name)}</button>` : ''}
      <button class="btn ghost" data-act="report-clear">Choose another report</button></div>`;
}

/* The first 15 sites. The person opens each page, in their own browser.
   A card shows what is needed to decide: what the site asks for, and any warning. The rest unfolds. */
async function viewFirst() {
  const d = await api('/api/first');
  const next = d.sites.find(s => s.due) || d.sites.find(s => s.late);
  const day = text => fmtDate(new Date(text + 'T12:00').getTime() / 1000);
  const more = (s, part, title, body, open) => {
    const id = s.id + ':' + part;
    return `<details class="fold" data-fold="${esc(id)}" ${STATE.folds.has(id) || open ? 'open' : ''}><summary>${title}</summary>${body}</details>`;
  };
  const card = s => {
    const mark = 'site:' + s.id;
    const isNext = next && s.id === next.id;
    const note = STATE.siteNotes[s.id] === undefined ? s.note : STATE.siteNotes[s.id];     // what you typed survives a redraw
    const asked = ['submitted', 'unclear', 'confirmed'].includes(s.result);
    const choice = (result, text) => `<button class="choice" data-act="site-result" data-site="${esc(s.id)}" data-name="${esc(s.name)}" data-result="${result}" ${asked && result === 'submitted' ? `data-again="${esc(fmtDate(s.submitted_at))}"` : ''} aria-pressed="${s.result === result}">${text}</button>`;
    const dates = [asked ? 'Submitted ' + fmtDate(s.submitted_at) : '', s.result && s.result !== 'submitted' ? 'Checked ' + fmtDate(s.at) : ''].filter(Boolean).join(' \u00b7 ');
    return `<li class="card site ${isNext ? 'next-site' : ''}" id="site-${esc(s.id)}">
      <div class="site-head"><h2>${s.number}. ${esc(s.name)}${isNext ? ' <span class="next-tag">Next</span>' : ''}</h2>
        ${s.result ? `<span class="pill ${{ works: 'new', submitted: 'draft', unclear: 'draft', confirmed: 'claimed' }[s.result] || 'refused'}">${esc(s.label)}</span>` : '<span class="muted small">Not checked by you</span>'}</div>
      ${dates ? `<p class="muted small">${esc(dates)}</p>` : ''}
      <p><b>They ask for:</b> ${esc(s.asks)}</p>
      ${s.left_out ? `<p class="warn"><b>${esc(d.region)} was not in their list of states.</b> Never choose a state you do not live in.</p>` : ''}
      ${s.late ? `<div class="warn"><b>No news for more than ${d.reply_days} days. That does not mean your request failed.</b> Check before you send another one.
        ${more(s, 'late', 'What should I do?', '<p>Look in your inbox and spam folder. If you find nothing, search for your listing, or ask the site\'s support about your request. Do not send another request until you have checked: it gives them your details again.</p>')}</div>` : ''}
      ${s.result && s.due ? `<p class="warn">Your check is more than ${d.stale_days} days old. Look again.</p>` : ''}
      ${s.result === 'confirmed' ? `<p class="warn">This is their word. Search for your listing${s.brokers.length ? ', and record what you see on the broker under "More about this site"' : ''}.</p>` : ''}
      <a class="btn open-site ${isNext && !s.late && !STATE.opened.has(mark) ? 'primary' : ''}" target="_blank" rel="noopener noreferrer" href="${esc(s.url)}" data-opened="${esc(mark)}">Open the ${esc(s.name)} page</a>
      ${more(s, 'record', s.result ? 'Change the result or note' : 'Record what happened', `
        <div class="choices" role="group" aria-label="What happened at ${esc(s.name)}?">
          ${choice('works', 'Page and form are accessible')}${choice('submitted', 'I submitted my request')}
          ${asked ? choice('unclear', 'Not clear if they received it') + choice('confirmed', 'They confirmed it') : ''}
          ${choice('refuses', 'My state is not accepted')}${choice('broken', 'Page or form is unavailable')}
        </div>
        <label class="field">Note (optional)
          <textarea rows="2" maxlength="${d.note_limit}" data-note="${esc(s.id)}" aria-describedby="note-${esc(s.id)}" placeholder="For example: they asked for more identification">${esc(note)}</textarea></label>
        <div class="note-line muted small" id="note-${esc(s.id)}"><span class="note-state" role="status">Saves by itself</span><span class="note-count">${note.length} / ${d.note_limit}</span></div>
        <div class="row">${s.result && next && !isNext ? `<button class="btn" data-act="go-site" data-site="${esc(next.id)}">Next: ${esc(next.name)}</button>` : ''}
        ${s.result ? `<button class="btn ghost" data-act="site-result" data-site="${esc(s.id)}" data-result="">Clear the result</button>` : ''}</div>`)}
      ${more(s, 'more', 'More about this site', `
        <p>${esc(s.expect)}</p>
        ${s.covers ? `<p class="muted">Also: ${esc(s.covers)}</p>` : ''}
        ${s.brokers.length ? `<div class="section-title">On your broker list</div>
        <div class="row">${s.brokers.map(b => `<button class="btn small" data-act="open-broker" data-key="${esc(b.key)}">${esc(b.name)} ${pill(b.status, b.status_label)}</button>`).join('')}</div>` : ''}
        <div class="section-title">Project test, ${esc(day(s.test.date))}, nothing entered</div>
        <p class="muted small">${esc(s.test.reached)} ${esc(s.test.saw)}<br>Tested: ${esc(s.test.url)}<br><a href="${esc(s.test.record)}" target="_blank" rel="noopener noreferrer">See the full test record</a></p>
        ${s.test.old ? `<p class="warn">This test is more than ${d.stale_days} days old, so the page may have changed.</p>` : ''}`)}
    </li>`;
  };
  const all = d.checked === d.total;
  const waiting = d.waiting + d.unclear;
  const milestone = all ? '' : d.checked * 2 > d.total ? 'More than half checked' : d.checked >= 5 ? 'First 5 checked' : '';
  return `<div class="page-head"><h1>First 15 sites</h1>
    <p>${d.checked ? 'Open each page yourself, then record what happened.' : 'Strangers are most likely to find you on these. Start with number 1: open its page, follow the steps there, then record what happened here.'} The app never fills in or submits anything.</p></div>
  <div class="card site-progress"><div class="spread"><b>${d.checked} of ${d.total} checked</b>${milestone ? `<span class="muted small">${milestone}</span>` : ''}</div>
    <div class="progress" role="progressbar" aria-label="Sites checked" aria-valuemin="0" aria-valuemax="${d.total}" aria-valuenow="${d.checked}"><div style="width:${100 * d.checked / d.total}%"></div></div>
    <span class="muted small">${waiting} waiting${d.late ? `, ${d.late} without news` : ''}, ${d.confirmed} confirmed by the site</span></div>
  ${all ? `<div class="banner info"><div><b>All 15 checked for now</b>
    <p>${waiting ? `${waiting} request${waiting === 1 ? ' is' : 's are'} still waiting for an answer. ` : ''}Each check comes back after ${d.stale_days} days, because these pages change.</p>
    <a class="btn" href="#/dashboard">Back to the dashboard</a></div></div>` : ''}
  <ol class="sites">${d.sites.map(card).join('')}</ol>
  <p class="muted small">None of these results means that your listing is gone. A request you submit on one of these pages is counted here, not under "Requests sent".</p>`;
}

/* Notes save by themselves, shortly after you stop typing or when you leave the field. */
const noteTimers = {};
async function saveSiteNote(site) {
  clearTimeout(noteTimers[site]);
  delete noteTimers[site];
  const note = STATE.siteNotes[site];
  if (note === undefined) return;
  const show = text => { const line = $(`#note-${site} .note-state`); if (line) line.textContent = text; };
  show('Saving\u2026');
  try {
    await api('/api/first', { site, note, person: STATE.active });
    if (STATE.siteNotes[site] === note) { delete STATE.siteNotes[site]; show('Saved'); }     // unless you typed on meanwhile
  } catch (problem) {
    show('Not saved. ' + problem.message);
  }
}
const saveSiteNotes = () => Promise.all(Object.keys(STATE.siteNotes).map(saveSiteNote));

async function viewHistory() {
  const data = await api('/api/history?page=' + STATE.history.page);
  return `<div class="page-head"><h1>Full history</h1><p>${data.total} entries, newest first.</p></div>
  <div class="card">${data.events.length ? historyHtml(data.events) : '<div class="empty"><b>No history yet</b></div>'}</div>
  ${pagesHtml('history-page', data.page, data.total, data.size)}`;
}

function viewDashboard() {
  const o = STATE.overview;
  const op = STATE.optery;
  if (!o.profile) {
    return `<div class="card" style="text-align:center;padding:48px 24px">
      <h1 style="margin:0 0 6px">Remove yourself from data brokers</h1>
      <p class="muted" style="max-width:520px;margin:0 auto 18px">OptOutHQ drives a local deletion engine over more than a thousand brokers and keeps score of every request. Start by telling it who you are.</p>
      <button class="btn primary" data-act="open-profile">Set up your profile</button>
    </div>`;
  }
  const k = o.kpis;
  const pct = Math.min(100, 100 * k.requested / Math.max(1, k.sites));
  return `
  <div class="page-head spread">
    <div>
      <h1>Dashboard</h1>
      <p>${esc([o.profile.name, place(o.profile)].filter(Boolean).join(' \u00b7 '))}</p>
    </div>
    <form class="row find" role="search"><input id="find" type="search" aria-label="Find a broker" placeholder="Find a broker"><button class="btn">Find</button></form>
  </div>

  ${answersHtml(o)}
  ${lookupCardHtml(o)}
  <div id="scan-now">${scanHtml()}</div>

  <section aria-labelledby="attention"><h2 class="part" id="attention" tabindex="-1">What needs my attention?</h2>${attentionHtml(o)}</section>
  <section aria-labelledby="done"><h2 class="part" id="done" tabindex="-1">What was completed?</h2>${doneHtml(o)}</section>
  <section aria-labelledby="upcoming"><h2 class="part" id="upcoming" tabindex="-1">What is next?</h2>${upcomingHtml(o)}</section>

  <details class="more" id="more" ${STATE.openMore ? 'open' : ''}>
  <summary>All numbers</summary>
  <div class="grid two" style="align-items:start">
    <div class="card">
      <div class="spread" style="margin-bottom:4px">
        <h3 style="margin:0;font-size:15px">Removal pipeline</h3>
        <span class="muted">${k.requested} of ${k.sites} sites asked</span>
      </div>
      <div class="pipe-track" style="margin:12px 0 18px"><div class="pipe-fill verified" style="width:${pct.toFixed(1)}%"></div></div>
      ${pipelineHtml(o.pipeline)}
      <p class="muted" style="font-size:12px;margin:14px 0 0">A sent letter is not a deletion, and "Broker says removed" is only their claim. Look at the listing, then mark it to verify.</p>
    </div>

    <div class="card">
      <div class="spread" style="margin-bottom:12px">
        <h3 style="margin:0;font-size:15px">Activity, last 30 days</h3>
        <span class="muted">${o.events.length ? 'latest ' + esc(timeAgo(o.events[0].ts)) : ''}</span>
      </div>
      ${chartHtml(o.activity)}
      <a class="btn ghost" href="#/history">See the full history</a>
    </div>
  </div>

  <div class="card" style="margin-top:18px">
    <h3 style="margin:0 0 10px;font-size:15px">Coverage by category</h3>
    ${typesHtml(o.types)}
  </div>

  ${op ? `
  <div class="card" style="margin-top:18px">
    <div class="spread" style="margin-bottom:10px">
      <h3 style="margin:0;font-size:15px">Optery history (imported from your reports)</h3>
      <button class="btn small primary" data-act="apply-optery">Import into tracking (${op.matched_exposed + op.matched_removed} matches)</button>
    </div>
    <div class="grid kpis" style="margin-bottom:14px">
      <div class="card kpi" style="box-shadow:none"><div class="n">${op.progress_update.total_covered}</div><div class="l">Brokers covered ${esc(op.progress_update.date)}</div></div>
      <div class="card kpi tone-good" style="box-shadow:none"><div class="n">${op.progress_update.removed}</div><div class="l">Removed</div><div class="hint">${op.progress_update.not_found} not found</div></div>
      <div class="card kpi tone-info" style="box-shadow:none"><div class="n">${op.progress_update.pending + op.progress_update.in_progress}</div><div class="l">Pending / in progress</div><div class="hint">${op.progress_update.pending} + ${op.progress_update.in_progress}</div></div>
      <div class="card kpi tone-danger" style="box-shadow:none"><div class="n">${op.exposure_report.matched_profiles}</div><div class="l">Still exposed ${esc(op.exposure_report.date)}</div></div>
    </div>
    <p class="muted" style="font-size:12px;margin:0 0 8px">Removal report ${esc(op.removal_report.date)}: ${op.removal_report.brokers_removed_or_not_found} removed or not found, ${op.removal_report.screenshot_pairs} screenshot pairs.
      Exposure report ${esc(op.exposure_report.date)} (${esc(op.exposure_report.plan)}): ${op.matched_exposed} of ${op.exposure_report.items.length} exposed profiles matched a broker in this list.</p>
    <div class="row" style="gap:6px">${op.exposed_items.map(i => `<span class="pill ${i.broker ? 'exposed' : ''}" title="${esc(i.tier)}${i.broker ? '' : i.could_be && i.could_be.length ? ` (fits several companies, so it was not matched: ${esc(i.could_be.join(', '))})` : ' (not in this list)'}">${esc(i.name)}</span>`).join('')}</div>
  </div>` : ''}
  </details>`;
}

/* ---------- exposure report ---------- */

async function viewExposure() {
  const f = STATE.filters;
  const query = new URLSearchParams({ q: f.q, status: f.status, type: f.type, group: f.group, page: f.page, size: 50 });
  const data = await api('/api/brokers?' + query.toString());
  const o = STATE.overview;
  const proofs = await api('/api/proofs');
  const pairCards = (proofs.pairs || []).map(p => `
    <div class="card" style="margin-bottom:12px">
      <div class="spread" style="margin-bottom:8px">
        <div><b>${esc(p.name)}</b> <span class="muted" style="font-weight:400;font-size:12px">&middot; ${p.days} day${p.days === 1 ? '' : 's'} apart</span></div>
        <div class="muted" style="font-size:12px">${esc(fmtDate(p.before.ts))} &rarr; ${esc(fmtDate(p.after.ts))}</div>
      </div>
      <div class="pair-grid">
        <figure><img class="shot" src="/shots/${esc(p.before.photo)}" alt="before"><figcaption>Before${p.before.note ? ' &middot; ' + esc(p.before.note) : ''}</figcaption></figure>
        <figure><img class="shot" src="/shots/${esc(p.after.photo)}" alt="after"><figcaption>After${p.after.note ? ' &middot; ' + esc(p.after.note) : ''}</figcaption></figure>
      </div>
    </div>`).join('');
  const statuses = ['', 'review', 'exposed', 'still_listed', 'clear', 'draft', 'form_ready', 'in_progress', 'claimed', 'opted_out', 'verified', 'no_record', 'reappeared', 'refused', 'bounced', 'id_wall', 'skipped', 'new'];
  const types = (o.types || []).map(t => t.type);
  const rows = data.rows.map(r => `
    <tr class="clickable" data-key="${esc(r.key)}">
      <td class="name-cell"><b>${esc(r.name)}</b><small>${esc(r.website || '').split(';')[0].replace(/^https?:\/\//, '')}</small></td>
      <td data-label="Category">${esc(r.type)}</td>
      <td data-label="Status">${pill(r.status, r.status_label)}</td>
      <td class="muted" data-label="Method">${esc((r.ways || []).join(', '))}</td>
      <td class="muted nowrap" data-label="Sent">${r.sent_at ? esc(fmtDate(r.sent_at)) : ''}</td>
      <td class="right"><button class="btn small" data-act="open-broker" data-key="${esc(r.key)}" aria-label="Open ${esc(r.name)}">Open</button></td>
    </tr>`).join('');
  return `
  <div class="page-head spread">
    <div>
      <h1>Exposure Report</h1>
      <p>Everything the engine knows about each broker on your list: exposure verdict, request state and proof.</p>
    </div>
    <div class="row">
      <button class="btn" data-act="run-scan">Run exposure scan</button>
    </div>
  </div>
  <div class="card" style="margin-bottom:16px">
    <div class="spread" style="margin-bottom:${pairCards ? 12 : 0}px">
      <div>
        <h3 style="margin:0 0 4px;font-size:15px">Proof pairs <span class="muted" style="font-weight:400">(${(proofs.pairs || []).length})</span></h3>
        <p class="muted" style="margin:0;font-size:12px">Screenshots of the same site before and after removal. Capture an "after" shot from a broker's drawer once they say it is gone.</p>
      </div>
    </div>
    ${pairCards || '<div class="muted" style="font-size:13px">No pairs yet. Run an exposure scan to capture the "before" shots, then capture "after" shots on the sites that clear.</div>'}
  </div>
  <div class="card" style="margin-bottom:16px">
    <div class="row">
      <input id="f-q" placeholder="Search brokers" value="${esc(f.q)}" style="flex:1;min-width:200px">
      <select id="f-status">${statuses.map(s => `<option value="${s}" ${s === f.status ? 'selected' : ''}>${s ? s.replace(/_/g, ' ') : 'Any status'}</option>`).join('')}</select>
      <select id="f-type">${[''].concat(types).map(t => `<option value="${esc(t)}" ${t === f.type ? 'selected' : ''}>${t ? esc(t) : 'Any category'}</option>`).join('')}</select>
      <button class="btn" data-act="apply-filters">Filter</button>
      <span class="muted">${data.total} sites</span>
      ${f.group ? `<button class="btn small" data-act="apply-filters">Showing: ${esc((o.attention.find(g => g.key === f.group) || {}).title || { waiting: 'Replies you are waiting for', asked: 'Requests sent' }[f.group] || 'one step')}. Show all</button>` : ''}
    </div>
  </div>
  <div class="card" style="padding:0">
    <div class="table-wrap">
      <table class="list">
        <thead><tr><th>Broker</th><th>Category</th><th>Status</th><th>Method</th><th>Sent</th><th></th></tr></thead>
        <tbody>${rows || `<tr><td colspan="6"><div class="empty"><b>No brokers match</b>Try clearing the filters.</div></td></tr>`}</tbody>
      </table>
    </div>
  </div>
  ${pagesHtml('page', f.page, data.total, data.size)}`;
}

/* ---------- removals ---------- */

async function viewRemovals() {
  const o = STATE.overview;
  const params = new URLSearchParams({ status: 'draft', size: 100, with_body: '1' });
  const formsParams = new URLSearchParams({ status: 'form_ready', size: 100, with_body: '1' });
  const [drafts, forms] = await Promise.all([api('/api/brokers?' + params), api('/api/brokers?' + formsParams)]);
  const types = (o.types || []).map(t => t.type);
  const consent = o.consent;

  const draftCard = (r, isForm) => {
    const to = r.email || '';
    const subject = r.subject || '';
    const body = r.body || '';
    const gmail = 'https://mail.google.com/mail/?view=cm&fs=1&to=' + encodeURIComponent(to)
      + '&su=' + encodeURIComponent(subject) + '&body=' + encodeURIComponent(body);
    const mailto = 'mailto:' + encodeURIComponent(to) + '?subject=' + encodeURIComponent(subject)
      + '&body=' + encodeURIComponent(body);
    return `
    <div class="draft-card">
      <div class="spread">
        <div>
          <h3>${esc(r.name)}</h3>
          <div class="meta">${esc(r.type)} &middot; ${esc(r.ref)} &middot; ${isForm ? 'form sheet' : 'email letter'} &middot; ${esc((r.ways || []).join(', '))}</div>
        </div>
        <div class="row">
          <a class="btn small" target="_blank" rel="noopener noreferrer" href="${esc(r.privacy_url || '#')}">Open broker page</a>
          ${to && !isForm ? `<a class="btn small primary" target="_blank" rel="noopener noreferrer" href="${esc(gmail)}">Open in Gmail</a>
          <a class="btn small" href="${esc(mailto)}">Mail app</a>` : ''}
          <button class="btn small" data-act="copy" data-key="${esc(r.key)}">Copy letter</button>
          <button class="btn small" data-act="mark-sent" data-ref="${esc(r.ref)}" data-name="${esc(r.name)}" data-form="${isForm ? 1 : ''}">${isForm ? 'I submitted it' : 'I sent it'}</button>
        </div>
      </div>
      ${r.subject ? `<div class="muted" style="font-size:12px;margin-bottom:6px"><b>Subject:</b> ${esc(r.subject)}</div>` : ''}
      ${to ? `<div class="muted" style="font-size:12px;margin-bottom:6px"><b>To:</b> ${esc(to)}</div>` : ''}
      <pre>${esc(body)}</pre>
      ${isForm ? '' : `<label class="row" style="margin-top:10px;font-size:13px"><input type="checkbox" class="sent-box" value="${esc(r.ref)}" data-name="${esc(r.name)}"> I sent this</label>`}
    </div>`;
  };

  const overdue = await api('/api/brokers?size=100&status=in_progress');
  const overdueRows = overdue.rows.filter(r => r.overdue);
  const follow = await api('/api/followups');
  const followCards = (follow.items || []).map(f => {
    const gmail = 'https://mail.google.com/mail/?view=cm&fs=1&to=' + encodeURIComponent(f.to || '')
      + '&su=' + encodeURIComponent(f.subject || '') + '&body=' + encodeURIComponent(f.body || '');
    return `
    <div class="draft-card">
      <div class="spread">
        <div>
          <h3>${esc(f.broker)}</h3>
          <div class="meta">${esc(f.label.replace(/_/g, ' '))} &middot; ${esc(f.ref)} &middot; to ${esc(f.to)}</div>
        </div>
        <div class="row">
          <a class="btn small primary" target="_blank" rel="noopener noreferrer" href="${esc(gmail)}">Open in Gmail</a>
          <button class="btn small" data-act="mark-sent" data-ref="${esc(f.name)}" data-name="${esc(f.broker)}">I sent it</button>
        </div>
      </div>
      ${f.subject ? `<div class="muted" style="font-size:12px;margin-bottom:6px"><b>Subject:</b> ${esc(f.subject)}</div>` : ''}
      <pre>${esc(f.body || '')}</pre>
    </div>`;
  }).join('');

  return `
  <div class="page-head">
    <h1>Removals</h1>
    <p>Draft deletion requests with the local engine, then send them from your own mailbox and mark them sent here.</p>
  </div>

  ${!consent ? `
  <div class="banner">
    <div>
      <b>Before your first letter or form</b>
      <p>Some of these companies may not have you yet. A letter or a form gives them your name and email address, and a form may ask for more, so they can find and delete your record. Nothing is shared until you send the letter or submit the form yourself.</p>
      <button class="btn primary" data-act="accept-consent">I understand, let me prepare requests</button>
    </div>
  </div>` : ''}

  <div class="grid two">
    <div class="card">
      <h3 style="margin:0 0 4px;font-size:15px">Draft email letters</h3>
      <p class="muted" style="margin:0 0 12px;font-size:13px">Brokers that take a privacy request by email. The engine writes the legal letter, filled in with your profile.</p>
      <div class="row">
        <label class="field">How many<input id="r-limit" type="number" min="1" max="100" value="10" style="width:90px"></label>
        <label class="field">Category<select id="r-type"><option value="">All</option>${types.map(t => `<option value="${esc(t)}">${esc(t)}</option>`).join('')}</select></label>
        <label class="field">Name contains<input id="r-match" placeholder="optional"></label>
        <button class="btn primary" data-act="draft-letters" ${consent ? '' : 'disabled'} style="align-self:flex-end">Draft letters</button>
      </div>
    </div>
    <div class="card">
      <h3 style="margin:0 0 4px;font-size:15px">Write form sheets</h3>
      <p class="muted" style="margin:0 0 12px;font-size:13px">Brokers with no email address. You get the form page, your details ready to paste, and the exact steps. You press submit.</p>
      <div class="row">
        <label class="field">How many<input id="r-flimit" type="number" min="1" max="50" value="5" style="width:90px"></label>
        <label class="field">Category<select id="r-ftype"><option value="">All</option>${types.map(t => `<option value="${esc(t)}">${esc(t)}</option>`).join('')}</select></label>
        <button class="btn primary" data-act="draft-forms" ${consent ? '' : 'disabled'} style="align-self:flex-end">Write form sheets</button>
      </div>
    </div>
  </div>

  ${overdueRows.length ? `
  <div class="banner danger" style="margin-top:18px">
    <div>
      <b>${overdueRows.length} request${overdueRows.length === 1 ? '' : 's'} past their reply deadline</b>
      <p>${overdueRows.slice(0, 5).map(r => esc(r.name)).join(', ')}${overdueRows.length > 5 ? ' and more' : ''}. Check for a reply, then chase from the engine's inbox tools.</p>
      <button class="btn" data-act="chase">Draft reminder letters</button>
    </div>
  </div>` : ''}

  <div style="margin-top:22px">
    <h2 style="font-size:16px;margin:0 0 10px">Email letters waiting to go <span class="muted" style="font-weight:400">(${drafts.total})</span></h2>
    ${drafts.rows.length ? drafts.rows.map(r => draftCard(r, false)).join('')
      : `<div class="card empty"><b>No letters waiting</b>Draft some above, or you have sent them all.</div>`}
    ${drafts.rows.length ? `<p class="muted" style="font-size:13px">Sent several? Tick "I sent this" on each one first.</p>
    <button class="btn" id="mark-chosen" data-act="mark-sent-chosen" disabled>Mark 0 ticked letters as sent</button>` : ''}
  </div>

  <div style="margin-top:22px">
    <h2 style="font-size:16px;margin:0 0 10px">Form sheets waiting <span class="muted" style="font-weight:400">(${forms.total})</span></h2>
    ${forms.rows.length ? forms.rows.map(r => draftCard(r, true)).join('')
      : `<div class="card empty"><b>No form sheets waiting</b>Brokers with only a web form will show up here.</div>`}
  </div>

  <div style="margin-top:22px">
    <h2 style="font-size:16px;margin:0 0 10px">Follow-ups waiting to send <span class="muted" style="font-weight:400">(${(follow.items || []).length})</span></h2>
    ${followCards || `<div class="card empty"><b>No follow-ups queued</b>When a broker misses its reply deadline, use "Draft reminder letters" to write the chase.</div>`}
  </div>`;
}

/* ---------- broker directory ---------- */

async function viewBrokers() {
  const d = STATE.dir;
  const query = new URLSearchParams({ q: d.q, type: d.type, page: d.page, size: 50 });
  const data = await api('/api/brokers?' + query.toString());
  const cov = await api('/api/coverage');
  const types = (STATE.overview.types || []).map(t => t.type);
  const rows = data.rows.map(r => `
    <tr class="clickable" data-key="${esc(r.key)}">
      <td class="name-cell"><b>${esc(r.name)}</b><small>${esc(r.key)}</small></td>
      <td data-label="Category">${esc(r.type)}</td>
      <td class="muted" data-label="How">${esc((r.ways || []).join(', '))}</td>
      <td data-label="Email">${r.email ? `<span class="muted">${esc(r.email)}</span>` : '<span class="muted">form only</span>'}</td>
      <td data-label="Status">${pill(r.status, r.status_label)}</td>
      <td class="right"><button class="btn small" data-act="open-broker" data-key="${esc(r.key)}" aria-label="Open ${esc(r.name)}">Open</button></td>
    </tr>`).join('');
  return `
  <div class="page-head">
    <h1>Broker Directory</h1>
    <p>The list the engine ships with, filtered to your region. ${data.total} brokers match.</p>
  </div>
  <div class="card" style="margin-bottom:16px">
    <div class="row">
      <input id="d-q" placeholder="Search by name, key or website" value="${esc(d.q)}" style="flex:1;min-width:220px">
      <select id="d-type">${[''].concat(types).map(t => `<option value="${esc(t)}" ${t === d.type ? 'selected' : ''}>${t ? esc(t) : 'Any category'}</option>`).join('')}</select>
      <button class="btn" data-act="apply-dir">Search</button>
    </div>
  </div>
  <div class="card" style="padding:0">
    <div class="table-wrap"><table class="list">
      <thead><tr><th>Broker</th><th>Category</th><th>How to opt out</th><th>Email</th><th>Status</th><th></th></tr></thead>
      <tbody>${rows || '<tr><td colspan="6"><div class="empty"><b>Nothing matches</b>Try another word.</div></td></tr>'}</tbody>
    </table></div>
  </div>
  ${pagesHtml('dir-page', d.page, data.total, data.size)}

  ${cov && cov.available ? `
  <div class="card" style="margin-top:24px">
    <div class="spread" style="margin-bottom:10px">
      <h3 style="margin:0;font-size:15px">How this list compares with EasyOptOuts</h3>
      <span class="muted" style="font-size:12px">${esc(cov.source)}</span>
    </div>
    <div class="grid kpis" style="margin-bottom:14px">
      <div class="card kpi" style="box-shadow:none"><div class="n">${cov.easyoptouts_total}</div><div class="l">Sites EasyOptOuts lists</div></div>
      <div class="card kpi tone-good" style="box-shadow:none"><div class="n">${cov.covered_count}</div><div class="l">Also in your list</div><div class="hint">${cov.overlap_pct}% overlap</div></div>
      <div class="card kpi tone-warn" style="box-shadow:none"><div class="n">${cov.missing_count}</div><div class="l">Only on their list</div></div>
      <div class="card kpi tone-info" style="box-shadow:none"><div class="n">${cov.our_extra_domains}</div><div class="l">Extra domains in yours</div></div>
    </div>
    <details>
      <summary style="cursor:pointer;font-weight:600;font-size:13px">Sites EasyOptOuts lists that your list does not cover (${cov.missing_count})</summary>
      <p class="muted" style="font-size:12px;margin:8px 0 6px">Mostly state court-records and arrest-record sites. The engine's registry does not include them, so the app cannot write to them automatically. To cover one, use the engine's own <b>add</b> command or open the site from its privacy page.</p>
      <div class="row" style="gap:6px">${cov.missing.map(m => `<span class="pill">${esc(m)}</span>`).join('')}</div>
    </details>
  </div>` : ''}

  ${cov && cov.optery && cov.optery.available ? `
  <div class="card" style="margin-top:16px">
    <div class="spread" style="margin-bottom:10px">
      <h3 style="margin:0;font-size:15px">How this list compares with Optery's public directory</h3>
      <span class="muted" style="font-size:12px">${esc(cov.optery.source)}</span>
    </div>
    <div class="grid kpis" style="margin-bottom:12px">
      <div class="card kpi" style="box-shadow:none"><div class="n">${cov.optery.total}</div><div class="l">Profiles Optery lists</div></div>
      <div class="card kpi tone-good" style="box-shadow:none"><div class="n">${cov.optery.matched_count}</div><div class="l">Also in your list</div><div class="hint">${cov.optery.overlap_pct}% overlap</div></div>
      <div class="card kpi tone-warn" style="box-shadow:none"><div class="n">${cov.optery.only_theirs_count}</div><div class="l">Only in theirs</div></div>
      <div class="card kpi tone-info" style="box-shadow:none"><div class="n">${cov.optery.ours_extra}</div><div class="l">Extra in yours</div></div>
    </div>
    <p class="muted" style="font-size:12px;margin:0 0 8px">Matched by company name, so it is approximate. Of the matched ones, Optery files them under:
      ${Object.entries(cov.optery.by_tier).map(([tier, n]) => esc(tier) + ' ' + n).join(' &middot; ')}.</p>
    <details>
      <summary style="cursor:pointer;font-weight:600;font-size:13px">In Optery's directory but not in your list (${cov.optery.only_theirs_count})</summary>
      <div class="row" style="gap:6px;margin-top:8px;max-height:220px;overflow:auto">
        ${cov.optery.only_theirs.map(x => `<a class="pill" href="${esc(x.href || '#')}" target="_blank" rel="noopener noreferrer" title="${esc(x.type || '')}">${esc(x.name)}</a>`).join('')}
      </div>
    </details>
  </div>` : ''}

  ${cov && cov.deleteme && cov.deleteme.available ? `
  <div class="card" style="margin-top:16px">
    <div class="spread" style="margin-bottom:10px">
      <h3 style="margin:0;font-size:15px">How this list compares with DeleteMe</h3>
      <span class="muted" style="font-size:12px">${esc(cov.deleteme.source)}</span>
    </div>
    <div class="grid kpis" style="margin-bottom:12px">
      <div class="card kpi" style="box-shadow:none"><div class="n">${cov.deleteme.total}</div><div class="l">Domains DeleteMe lists</div></div>
      <div class="card kpi tone-good" style="box-shadow:none"><div class="n">${cov.deleteme.covered_count}</div><div class="l">Also in your list</div><div class="hint">${cov.deleteme.overlap_pct}% overlap</div></div>
      <div class="card kpi tone-warn" style="box-shadow:none"><div class="n">${cov.deleteme.missing_count}</div><div class="l">Only on their list</div></div>
      <div class="card kpi tone-info" style="box-shadow:none"><div class="n">${cov.deleteme.our_extra_domains}</div><div class="l">Extra domains in yours</div></div>
    </div>
    <p class="muted" style="font-size:12px;margin:0 0 8px">Incogni is not compared line by line: ${esc(cov.deleteme.incogni.note)}.</p>
    <details>
      <summary style="cursor:pointer;font-weight:600;font-size:13px">Domains DeleteMe lists that your list does not cover (${cov.deleteme.missing_count})</summary>
      <div class="row" style="gap:6px;margin-top:8px;max-height:220px;overflow:auto">
        ${cov.deleteme.missing.map(m => `<span class="pill">${esc(m)}</span>`).join('')}
      </div>
    </details>
  </div>` : ''}

  ${cov && cov.gaps && cov.gaps.available ? `
  <div class="card" style="margin-top:16px">
    <div class="spread" style="margin-bottom:8px">
      <h3 style="margin:0;font-size:15px">Coverage gaps: Optery's open directory</h3>
      <span class="muted" style="font-size:12px">${esc(cov.gaps.source)}</span>
    </div>
    <p class="muted" style="font-size:12px;margin:0 0 10px">Optery's open list has ${cov.gaps.listed} brokers; ${cov.gaps.matched} are already in your list and ${cov.gaps.candidate_count} are not, ${cov.gaps.with_email} of them with a privacy email a request can go to. Adding one saves it to your list as <b>me-xxxx</b>, then draft for it like any other broker.</p>
    ${(cov.gaps.dishonorable_in_list || []).length ? `<p class="muted" style="font-size:12px;margin:0 0 10px"><b>DDB</b> marks Optery's "dishonorable" brokers - those it says ignore requests or obstruct them. ${cov.gaps.dishonorable_in_list.length} of your brokers are on that list: ${cov.gaps.dishonorable_in_list.map(n => esc(n)).join(', ')}. Expect a fight there; keep proof and escalate.</p>` : ''}
    <details>
      <summary style="cursor:pointer;font-weight:600;font-size:13px">Review candidates (${cov.gaps.candidate_count})</summary>
      <div class="table-wrap" style="margin-top:10px;max-height:420px;overflow:auto">
        <table class="list">
          <thead><tr><th>Broker</th><th>Type</th><th>Privacy email</th><th>Tier</th><th></th></tr></thead>
          <tbody>
            ${cov.gaps.candidates.map(c => `<tr>
              <td class="name-cell"><b>${esc(c.name)}</b>${c.dishonorable ? ' <span class="pill refused" title="Optery lists this broker as dishonorable: expects obstruction">DDB</span>' : ''}<small>${esc(c.domain || '')}</small></td>
              <td class="muted">${esc(c.type || '')}</td>
              <td class="muted">${esc(c.email || '-')}${c.opt_out_url ? ` <a href="${esc(c.opt_out_url)}" target="_blank" rel="noopener noreferrer">form</a>` : ''}</td>
              <td class="muted">${esc(c.tier || '')}</td>
              <td class="right">${c.email ? `<button class="btn small" data-act="add-gap" data-name="${esc(c.name)}" data-email="${esc(c.email)}" data-website="${esc(c.website || '')}">Add</button>` : '<span class="muted">no email</span>'}</td>
            </tr>`).join('')}
          </tbody>
        </table>
      </div>
    </details>
  </div>` : ''}`;
}

/* ---------- broker drawer ---------- */

function mailLinks(to, subject, body) {
  const parts = '&su=' + encodeURIComponent(subject) + '&body=' + encodeURIComponent(body);
  return {
    gmail: 'https://mail.google.com/mail/?view=cm&fs=1&to=' + encodeURIComponent(to) + parts,
    app: 'mailto:' + encodeURIComponent(to) + '?subject=' + encodeURIComponent(subject) + '&body=' + encodeURIComponent(body),
  };
}

/* The one main button for this broker. After you open the letter, form or page, the button after it takes over. */
function stepHtml(r) {
  const s = r.step;
  const mark = r.key + ':' + s.act + ':' + (s.letter ? s.letter.name : r.ref || '');
  const done = STATE.opened.has(mark);
  const link = (url, text) => `<a class="btn ${done ? '' : 'primary'}" target="_blank" rel="noopener noreferrer" href="${esc(url)}" data-opened="${esc(mark)}">${esc(text)}</a>`;
  const letter = s.letter || { to: r.email, subject: r.subject, body: r.body, name: r.ref };
  const sent = text => `<button class="btn ${done || (s.act === 'form' && !s.url) ? 'primary' : ''}" data-act="mark-sent" data-ref="${esc(letter.name)}" data-name="${esc(r.name)}" data-form="${s.act === 'form' ? 1 : ''}">${text}</button>`;
  let buttons = '';
  let after = '';
  if (s.act === 'compose') {
    const mail = mailLinks(letter.to || '', letter.subject || '', letter.body || '');
    buttons = `${link(mail.gmail, 'Open in Gmail')}${sent('I sent it')}
      <a class="btn ghost" href="${esc(mail.app)}" data-opened="${esc(mark)}">Mail app</a><button class="btn ghost" data-act="copy-letter">Copy</button>`;
    after = `<p class="muted" style="margin:12px 0 4px"><b>To:</b> ${esc(letter.to)}<br><b>Subject:</b> ${esc(letter.subject)}</p><pre>${esc(letter.body)}</pre>`;
  } else if (s.act === 'form') {
    buttons = `${s.url ? link(s.url, 'Open their form') : ''}${sent('I submitted it')}<button class="btn ghost" data-act="copy-letter">Copy my answers</button>`;
    after = `<p class="muted" style="margin:12px 0 8px">Opening the form does not submit it. The app records it only when you say that you did.</p><pre>${esc(letter.body)}</pre>`;
  } else if (s.act === 'look') {
    buttons = s.url ? link(s.url, s.button) : '';
    after = `<p style="margin:14px 0 8px"><b>What did you see?</b></p>${verdictHtml(r)}`;
  } else if (s.act === 'page') buttons = link(s.url, s.button);
  else if (s.act === 'start' || s.act === 'chase') buttons = `<button class="btn primary" data-act="${s.act}" data-key="${esc(r.key)}">${esc(s.button)}</button>`;
  else if (s.act === 'consent') buttons = `<a class="btn primary" href="#/removals">${esc(s.button)}</a>`;
  else if (s.act === 'reply') buttons = `<button class="btn primary" data-act="go-reply">Paste their reply</button>`;
  return `<section class="step-card ${s.group ? '' : 'calm'}" aria-label="Next step">
    <div class="section-title">${s.group ? 'Next step' : (s.act ? 'If you want to' : 'Nothing to do')}</div>
    <p>${esc(s.say)}</p>
    ${buttons ? `<div class="row">${buttons}</div>` : ''}${after}</section>`;
}

function verdictHtml(r) {
  const button = (verdict, text, tone) => `<button class="btn small ${tone}" data-act="verdict" data-key="${esc(r.key)}" data-verdict="${verdict}">${text}</button>`;
  return `<div class="row">${button('found', 'Found listing', 'danger')}${button('clear', 'Not found', '')}${button('reappeared', 'Reappeared', 'danger')}</div>`;
}

async function openBroker(key) {
  STATE.drawerKey = key;
  const r = await api('/api/broker?key=' + encodeURIComponent(key));
  const snaps = (r.snapshots || []).map(s => `
    <div style="margin-top:10px">
      <div class="muted" style="font-size:12px">${esc(s.kind)} &middot; ${esc(fmtDate(s.ts))}${s.note ? ' &middot; ' + esc(s.note) : ''}</div>
      <a href="/shots/${esc(s.path.split('/').pop())}" target="_blank" rel="noopener noreferrer">
        <img class="shot" src="/shots/${esc(s.path.split('/').pop())}" alt="screenshot for ${esc(r.name)}">
      </a>
    </div>`).join('');
  const logs = (r.log || []).slice().reverse().map(l => `<li><span class="grow">${esc(l)}</span></li>`).join('');
  $('#drawer').innerHTML = `
    <div class="drawer" role="dialog" aria-modal="true" aria-labelledby="drawer-name">
      <div class="drawer-head">
        <div>
          <h2 id="drawer-name" tabindex="-1">${esc(r.name)}</h2>
          <div class="sub">${esc(r.type)} &middot; ${esc(r.key)}</div>
        </div>
        <button class="btn ghost" data-act="close-drawer">Close</button>
      </div>
      <div class="row" style="margin-bottom:8px">${pill(r.status, r.status_label)}
        <span class="muted">${esc(r.words || '')}</span></div>
      ${r.warning ? `<p class="warn">${esc(r.warning)}</p>` : ''}
      ${stepHtml(r)}

      <section class="level" aria-labelledby="level-2">
      <h3 id="level-2">Record what happened</h3>
      ${r.step.act !== 'look' ? `
      <div class="section-title">Looked yourself? What did you see?</div>
      ${verdictHtml(r)}` : ''}
      ${r.sent_at ? `
      <div class="section-title">Did they reply?</div>
      ${STATE.lastReply && STATE.lastReply.ref === r.ref ? `
      <div class="banner"><div>
        <b>Read as: ${esc(STATE.lastReply.kind)}</b>
        <p>${esc(STATE.lastReply.meaning)}</p>
        ${STATE.lastReply.answer ? `<p>The engine drafted an answer ("${esc((STATE.lastReply.answer.subject || '').slice(0, 90))}"). It is in <b>Follow-ups waiting to send</b>.</p>` : ''}
      </div></div>` : ''}
      <textarea id="reply-text" rows="4" style="width:100%" aria-label="Their reply" placeholder="Paste what the broker wrote. The engine reads it: tells you what it means, updates the request, drafts any answer. Nothing is sent from here."></textarea>
      <div class="row" style="margin-top:8px">
        <button class="btn small" data-act="read-reply" data-ref="${esc(r.ref)}">Read reply</button>
      </div>` : ''}

      ${r.ref && ['in_progress', 'refused'].indexOf(r.status) >= 0 ? `
      <div class="section-title">What did the broker say?</div>
      <div class="row">
        <button class="btn small" data-act="outcome" data-ref="${esc(r.ref)}" data-outcome="done">Deleted (confirmed)</button>
        <button class="btn small" data-act="outcome" data-ref="${esc(r.ref)}" data-outcome="no_record">They hold nothing</button>
        <button class="btn small danger" data-act="outcome" data-ref="${esc(r.ref)}" data-outcome="refused">Refused</button>
      </div>` : ''}
      ${r.step.act === 'look' && !r.sent_at ? '<p class="muted">Nothing else to record yet.</p>' : ''}
      </section>

      <section class="level" aria-labelledby="level-3">
      <h3 id="level-3">Details and proof</h3>
      <dl class="kv">
        <dt>Website</dt><dd>${r.website ? esc(r.website.split(';')[0]) : '--'}</dd>
        <dt>Privacy page</dt><dd>${r.privacy_url ? `<a href="${esc(r.privacy_url)}" target="_blank" rel="noopener noreferrer">${esc(r.privacy_url)}</a>` : '--'}</dd>
        <dt>Email</dt><dd>${r.email ? esc(r.email) : '<span class="muted">none, web form only</span>'}</dd>
        <dt>How to opt out</dt><dd>${esc((r.ways || []).join(', '))}</dd>
        <dt>Request</dt><dd>${r.ref ? esc(r.ref) : '--'}${r.sent_at ? ' &middot; sent ' + esc(fmtDate(r.sent_at)) : ''}${r.due_at ? ' &middot; reply due ' + esc(fmtDate(r.due_at)) : ''}</dd>
        <dt>Verdict</dt><dd>${r.verdict ? esc(r.verdict) + ` <span class="muted">(${{ optery: 'from an Optery report', assistant: 'recorded by an assistant, not checked by you' }[r.verdict_by] || 'set by you'}, ${esc(fmtDate(r.verdict_at))})</span>` : '<span class="muted">not checked by you</span>'}</dd>
        ${r.suggestion ? `<dt>Scan hint</dt><dd>${esc(r.suggestion_why)} <span class="muted">(${esc(fmtDate(r.suggestion_at))}, not a result)</span></dd>` : ''}
      </dl>
      ${r.search_url && r.step.act !== 'look' ? `<p><a href="${esc(r.search_url)}" target="_blank" rel="noopener noreferrer">Open search results</a> <span class="muted">Best effort: brokers change these links.</span></p>` : ''}

      ${r.body && ['compose', 'form'].indexOf(r.step.act) < 0 ? `
      <div class="section-title">The letter for ${esc(r.name)}</div>
      <p class="muted" style="margin:0 0 4px"><b>Subject:</b> ${esc(r.subject || '')}</p><pre class="letter">${esc(r.body)}</pre>` : ''}

      <div class="section-title">Pictures</div>
      <div class="row">
        <button class="btn small ghost" data-act="after-shot" data-key="${esc(r.key)}" data-kind="before">Take a "before" picture</button>
        <button class="btn small ghost" data-act="after-shot" data-key="${esc(r.key)}" data-kind="after">Take an "after" picture</button>
        <button class="btn small ghost" data-act="shot" data-key="${esc(r.key)}">Take a picture</button>
      </div>
      ${snaps || '<div class="muted" style="font-size:13px">No pictures yet. Take one to prove what the site showed.</div>'}

      <div class="section-title">Request history</div>
      ${logs ? `<ul class="feed">${logs}</ul>` : '<div class="muted" style="font-size:13px">No requests recorded for this broker.</div>'}

      <div class="section-title">Note</div>
      <textarea id="b-note" rows="2" style="width:100%" aria-label="Note" placeholder="Anything worth remembering">${esc(r.note || '')}</textarea>
      <div class="row" style="margin-top:8px">
        <button class="btn small ghost" data-act="save-note" data-key="${esc(r.key)}">Save note</button>
        <button class="btn small ghost" data-act="skip" data-text="${esc(r.name)}">Skip this broker</button>
      </div>
      </section>
    </div>`;
  STATE.letter = r.step.letter || r;
  $('#drawer').classList.remove('hidden');
  document.body.classList.add('locked');            // the page behind does not scroll
  $('main').inert = $('.topbar').inert = true;      // the keyboard stays in the panel
  $('#drawer-name').focus();
}

function closeDrawer() {
  if ($('#drawer').classList.contains('hidden')) return;
  $('#drawer').classList.add('hidden');
  $('#drawer').innerHTML = '';
  document.body.classList.remove('locked');
  $('main').inert = $('.topbar').inert = false;
  const from = $$('#view [data-act="open-broker"]').find(b => b.dataset.key === STATE.drawerKey);
  STATE.drawerKey = null;
  if (from) from.focus();
}

/* ---------- routing / reload ---------- */

async function reload() {
  STATE.overview = await api('/api/overview');
  STATE.scan = await api('/api/scan');
  STATE.optery = await api('/api/optery');
  const peopleData = await api('/api/people');
  STATE.people = peopleData.people || [];
  STATE.active = peopleData.active;
  renderWho(STATE.overview);
  if (STATE.scan && STATE.scan.running && !STATE.pollTimer) {
    STATE.pollTimer = setInterval(async () => {
      STATE.scan = await api('/api/scan');
      if (!STATE.scan.running) {
        clearInterval(STATE.pollTimer); STATE.pollTimer = null;
        toast(`Scan finished: ${STATE.scan.done} site(s) need your review, ${STATE.scan.blocked} blocked.`);
        await reload();
      } else if ($('#scan-now')) {
        $('#scan-now').innerHTML = scanHtml();      // not the whole page: you may be reading or typing
      }
    }, 1500);
  }
  await render();
}

async function render() {
  setActiveNav();
  const view = $('#view');
  if (STATE.view === 'dashboard') view.innerHTML = viewDashboard();
  else if (STATE.view === 'exposure') view.innerHTML = await viewExposure();
  else if (STATE.view === 'removals') view.innerHTML = await viewRemovals();
  else if (STATE.view === 'brokers') view.innerHTML = await viewBrokers();
  else if (STATE.view === 'first') view.innerHTML = await viewFirst();
  else if (STATE.view === 'lookup') view.innerHTML = await viewLookup();
  else if (STATE.view === 'history') view.innerHTML = await viewHistory();
}

function route() {
  const hash = (location.hash || '#/dashboard').replace('#/', '');
  STATE.view = ['dashboard', 'exposure', 'removals', 'brokers', 'history', 'first', 'lookup'].indexOf(hash) >= 0 ? hash : 'dashboard';
  STATE.filters.page = 1;
  STATE.dir.page = 1;
  STATE.history.page = 1;
  closeDrawer();
  render();
}

/* ---------- actions ---------- */

/* The button says how many will be added and for whom. It waits for your word that the report is theirs. */
function showCount() {
  const count = $$('.report-box:checked').length + Object.keys(STATE.report.pick).length;
  $('#report-add').disabled = !count || !STATE.report.sure;
  $('#report-add').textContent = `Add ${count} for ${STATE.overview.profile.name}`;
}

function showLookCard() {
  const next = $('#look-card .open-site') || $('.look-next .btn');
  scrollTo(0, 0);
  if (next) next.focus({ preventScroll: true });
}

async function act(name, node, ev) {
  const label = node.textContent;
  try {
    if (name === 'open-profile') return openProfile();
    if (name === 'add-city') return askForCity();
    if (name === 'new-person') return openProfile('new');
    if (name === 'person-switch') {
      await saveSiteNotes();             // they belong to the person before
      await api('/api/person/switch', { slug: node.value });
      STATE.siteNotes = {};
      startOver();
      toast('Switched person.');
      return reload();
    }
    if (name === 'close-modal') return closeModal();
    if (name === 'save-profile') return saveProfile();
    if (name === 'close-drawer') return closeDrawer();
    if (name === 'open-broker') return openBroker(node.dataset.key);
    if (name === 'jump') {
      const part = $('#' + node.dataset.to);
      part.scrollIntoView();
      return part.focus({ preventScroll: true });
    }
    if (name === 'first-sites') { location.hash = '#/first'; return; }
    if (name === 'look-up') { location.hash = '#/lookup'; return; }
    if (name === 'look-site') {
      STATE.lookSite = node.dataset.site || null;
      await render();
      return showLookCard();
    }
    if (name === 'look-seen') {
      STATE.opened.add('look:' + node.dataset.site);
      await render();
      return $('#look-card .choice').focus();
    }
    if (name === 'look-answer') {
      const { site, answer } = node.dataset;
      $$('#look-card .choice').forEach(b => { b.disabled = true; });          // a second tap must not answer the next site
      try {
        await api('/api/lookup', { site, answer, person: STATE.active });
      } catch (problem) {
        $$('#look-card .choice').forEach(b => { b.disabled = false; });
        throw problem;
      }
      STATE.lookSite = null;
      STATE.opened.delete('look:' + site);
      toast({ listed: 'Added to your removal list.', clear: 'Saved: not listed.', unsure: 'Kept for later.' }[answer]);
      await reload();
      return showLookCard();
    }
    if (name === 'report-read') {
      const file = $('#report-file').files[0];
      const text = $('#report-text').value;
      if (!file && !text.trim()) return toast('Choose the report first.', true);
      if (file && file.size > 60e6) return toast('That file is too large.', true);
      node.disabled = true;
      node.textContent = 'Reading\u2026';
      const packed = file ? await new Promise((ok, no) => {
        const reader = new FileReader();
        reader.onload = () => ok(reader.result.split(',')[1] || '');
        reader.onerror = () => no(new Error('The file could not be opened.'));
        reader.readAsDataURL(file);
      }) : '';
      STATE.report.read = await api('/api/optery/read', { file: packed, text: file ? '' : text, person: STATE.active });
      return render();
    }
    if (name === 'report-clear') { STATE.report = { text: '', read: null, untick: new Set(), pick: {}, sure: false }; return render(); }
    if (name === 'report-add') {
      const res = await api('/api/optery/add', { report: STATE.report.read.report, keys: $$('.report-box:checked').map(b => b.value), choices: STATE.report.pick,
        confirmed: STATE.report.sure, name_missing_ok: !STATE.report.read.names_you && STATE.report.sure, person: STATE.active });
      STATE.report = { text: '', read: null, untick: new Set(), pick: {}, sure: false };
      STATE.folds.delete('look:report');
      toast(`Added ${brokers(res.added)} to your removal list.`);
      await reload();
      return showLookCard();
    }
    if (name === 'site-result') {
      const { site, result, again } = node.dataset;
      if (again && !confirm(`You already recorded a request to ${node.dataset.name} on ${again}.\n\nDid you check for a reply, and then really submit another one? A second request gives them your details again. Choose OK only if you did both.`)) return;
      if (result === 'submitted' && !again && !confirm(`Did you submit a request to ${node.dataset.name} yourself, on their website?\n\nOpening the page or filling in the form does not count. Choose OK only if you pressed submit.`)) return;
      await api('/api/first', { site, result, confirmed: result === 'submitted', again: !!again, note: $(`[data-note="${site}"]`).value, person: STATE.active });
      clearTimeout(noteTimers[site]);
      delete STATE.siteNotes[site];
      toast(result ? 'Saved with today\'s date.' : 'Your check was cleared. Your note stays.');
      await reload();
      const same = $(`#site-${site} [data-result="${result}"]`);
      if (same) same.focus();
      return;
    }
    if (name === 'go-site') {
      const card = $(`#site-${node.dataset.site}`);
      card.scrollIntoView({ block: 'center' });
      return $('.open-site', card).focus({ preventScroll: true });
    }
    if (name === 'history-page') { STATE.history.page = +node.dataset.page; await render(); return scrollTo(0, 0); }
    if (name === 'show-list') {
      STATE.filters = { q: '', status: node.dataset.status, type: '', group: node.dataset.group, page: 1 };
      location.hash = '#/exposure';
      return;
    }
    if (name === 'batch') {
      if (!STATE.overview.consent) { location.hash = '#/removals'; return; }
      const res = await api('/api/letters', { limit: 5, kind: 'people-search' });
      STATE.openGroup = null;
      toast(res.count ? `Wrote ${res.count} letter(s). Read and send each one.` : 'No new letters to write.');
      return reload();
    }
    if (name === 'start') {
      await api('/api/start', { key: node.dataset.key });
      toast('Written. Read it, then send it yourself.');
      await reload();
      return openBroker(node.dataset.key);
    }
    if (name === 'go-reply') return $('#reply-text').focus();
    if (name === 'accept-consent') {
      await api('/api/consent', {});
      toast('Drafting enabled.');
      return reload();
    }
    if (name === 'draft-letters') {
      const body = { limit: +$('#r-limit').value, kind: $('#r-type').value, match: $('#r-match').value };
      const res = await api('/api/letters', body);
      toast(res.count ? `Drafted ${res.count} letter(s).` : 'No new letters to write for that filter.');
      return reload();
    }
    if (name === 'draft-forms') {
      const body = { limit: +$('#r-flimit').value, kind: $('#r-ftype').value };
      const res = await api('/api/forms', body);
      toast(res.count ? `Wrote ${res.count} form sheet(s).` : 'No form-only brokers waiting for that filter.');
      return reload();
    }
    if (name === 'mark-sent') {
      const form = node.dataset.form === '1';
      if (!confirm(form
        ? `Did you submit the form for ${node.dataset.name} yourself, on their website?\n\nOpening the form or preparing your answers does not count. Choose OK only if you pressed submit there. It starts their reply deadline.`
        : `Did you send this to ${node.dataset.name} yourself?\n\nOpening the letter in Gmail does not count. Choose OK only if you pressed send. It starts their reply deadline.`)) return;
      await api('/api/sent', { refs: [node.dataset.ref], confirmed: 1 });
      toast(form ? 'Recorded as submitted. Their reply deadline starts now.' : 'Recorded as sent. Their reply deadline starts now.');
      closeDrawer();
      return reload();
    }
    if (name === 'mark-sent-chosen') {
      const boxes = $$('.sent-box:checked');
      const names = boxes.map(b => b.dataset.name);
      const shown = names.slice(0, 12).join('\n') + (names.length > 12 ? `\nand ${names.length - 12} more` : '');
      if (!boxes.length || !confirm(`Mark ${boxes.length} letter${boxes.length === 1 ? '' : 's'} as sent?\n\n${shown}\n\nOnly do this for letters you really sent. It starts their reply deadlines.`)) return;
      await api('/api/sent', { refs: boxes.map(b => b.value), confirmed: boxes.length });
      toast(`Marked ${boxes.length} as sent.`);
      return reload();
    }
    if (name === 'copy-letter') {
      await navigator.clipboard.writeText(`${STATE.letter.subject || ''}\n\n${STATE.letter.body || ''}`);
      return toast('Copied.');
    }
    if (name === 'copy') {
      const r = await api('/api/broker?key=' + encodeURIComponent(node.dataset.key));
      const text = (r.subject ? r.subject + '\n\n' : '') + (r.body || '');
      await navigator.clipboard.writeText(text);
      return toast('Letter copied.');
    }
    if (name === 'verdict') {
      await api('/api/verdict', { key: node.dataset.key, verdict: node.dataset.verdict });
      toast('Verdict saved: ' + node.dataset.verdict);
      await reload();
      return openBroker(node.dataset.key);
    }
    if (name === 'shot') {
      node.disabled = true; node.textContent = 'Capturing...';
      const res = await api('/api/shot', { key: node.dataset.key });
      toast('Screenshot saved.');
      await reload();
      return openBroker(node.dataset.key);
    }
    if (name === 'save-note') {
      await api('/api/note', { key: node.dataset.key, note: $('#b-note').value });
      return toast('Note saved.');
    }
    if (name === 'skip') {
      await api('/api/skip', { text: node.dataset.text });
      toast('Broker skipped.');
      closeDrawer();
      return reload();
    }
    if (name === 'add-gap') {
      try {
        const res = await api('/api/gaps/add', { name: node.dataset.name, email: node.dataset.email, website: node.dataset.website });
        toast(`Added ${node.dataset.name} as ${res.key}. Draft a letter for it from Removals.`);
        node.closest('tr').innerHTML = `<td colspan="5" class="muted">Added as ${esc(res.key)}</td>`;
        await reload();
      } catch (err) {
        toast(err.message || 'Could not add that broker.');
      }
      return;
    }
    if (name === 'after-shot') {
      toast('Capturing screenshot, one moment…');
      try {
        const res = await api('/api/shot', { key: node.dataset.key, kind: node.dataset.kind || 'after' });
        toast(res.blocked ? 'Screenshot saved — but the page blocked the browser, so it proves little.'
                          : 'Screenshot saved.');
        await reload();
        if (STATE.drawerKey) await openBroker(STATE.drawerKey);
      } catch (err) {
        toast(err.message || 'Screenshot failed.');
      }
      return;
    }
    if (name === 'read-reply') {
      const box = document.querySelector('#reply-text');
      const text = box ? box.value : '';
      if (!text.trim()) return toast('Paste the broker reply first.');
      try {
        const res = await api('/api/reply', { ref: node.dataset.ref, text });
        STATE.lastReply = res;
        toast('Reply read: ' + res.kind);
        await reload();
        if (STATE.drawerKey) await openBroker(STATE.drawerKey);
      } catch (err) {
        toast(err.message || 'The engine could not read that reply.');
      }
      return;
    }
    if (name === 'chase') {
      const res = await api('/api/chase', {});
      toast(res.reminders ? `Drafted ${res.reminders} reminder letter(s).`
        : (res.complaint_count ? `${res.complaint_count} request(s) are at the complaint stage.` : 'Nothing overdue to chase.'));
      return reload();
    }
    if (name === 'outcome') {
      await api('/api/outcome', { ref: node.dataset.ref, outcome: node.dataset.outcome });
      toast('Outcome recorded: ' + node.dataset.outcome);
      closeDrawer();
      return reload();
    }
    if (name === 'apply-optery') {
      if (!confirm(`Are these reports about ${STATE.overview.profile.name}?\n\nThey are added to this person's list.`)) return;
      const res = await api('/api/optery/apply', { person: STATE.active, confirmed: true });
      toast(`Imported ${res.applied} broker verdict(s) from Optery reports.`);
      return reload();
    }
    if (name === 'run-scan') {
      const res = await api('/api/scan/run', { limit: 10 });
      if (res.needs === 'city') await askForCity();
      if (!res.started) return toast(res.message, true);
      toast(`Scan started on ${res.total} sites.`);
      STATE.scan = await api('/api/scan');
      return reload();
    }
    if (name === 'apply-filters') {
      STATE.filters = {
        q: $('#f-q').value.trim(), status: $('#f-status').value, type: $('#f-type').value,
        group: '', page: 1,
      };
      return render();
    }
    if (name === 'page') { STATE.filters.page = +node.dataset.page; await render(); return $('table.list').scrollIntoView(); }
    if (name === 'apply-dir') {
      STATE.dir = { q: $('#d-q').value.trim(), type: $('#d-type').value, page: 1 };
      return render();
    }
    if (name === 'dir-page') { STATE.dir.page = +node.dataset.page; await render(); return $('table.list').scrollIntoView(); }
  } catch (problem) {
    toast(problem.message || String(problem), true);
    if (node.tagName === 'BUTTON') { node.disabled = false; node.textContent = label; }
  }
}

document.addEventListener('change', (ev) => {
  if (ev.target.id === 'who-switch') act('person-switch', ev.target);
  if (ev.target.dataset.pages) { ev.target.dataset.page = ev.target.value; act(ev.target.dataset.pages, ev.target); }
  if (ev.target.classList.contains('report-box')) {
    STATE.report.untick[ev.target.checked ? 'delete' : 'add'](ev.target.value);
    showCount();
  }
  if (ev.target.classList.contains('report-pick')) {
    if (ev.target.value) STATE.report.pick[ev.target.dataset.line] = ev.target.value;
    else delete STATE.report.pick[ev.target.dataset.line];
    showCount();
  }
  if (ev.target.id === 'report-sure') { STATE.report.sure = ev.target.checked; showCount(); }
  if (ev.target.classList.contains('sent-box')) {
    const ticked = $$('.sent-box:checked').length;
    const button = $('#mark-chosen');
    button.disabled = !ticked;
    button.textContent = `Mark ${ticked} ticked letter${ticked === 1 ? '' : 's'} as sent`;
  }
});

document.addEventListener('input', (ev) => {
  if (ev.target.id === 'report-text') STATE.report.text = ev.target.value;
  const site = ev.target.dataset.note;
  if (!site) return;
  STATE.siteNotes[site] = ev.target.value;
  $(`#note-${site} .note-count`).textContent = `${ev.target.value.length} / ${ev.target.maxLength}`;
  $(`#note-${site} .note-state`).textContent = 'Not saved yet';
  clearTimeout(noteTimers[site]);
  noteTimers[site] = setTimeout(() => saveSiteNote(site), 1500);
});

document.addEventListener('focusout', (ev) => {
  const site = ev.target.dataset && ev.target.dataset.note;
  // a click on a result saves the note together with it
  if (site && !(ev.relatedTarget && ev.relatedTarget.dataset.act === 'site-result')) saveSiteNote(site);
});

window.addEventListener('beforeunload', (ev) => { if (Object.keys(STATE.siteNotes).length) ev.preventDefault(); });

document.addEventListener('submit', (ev) => {
  ev.preventDefault();
  if (ev.target.classList.contains('find')) {
    STATE.filters = { q: $('#find').value.trim(), status: '', type: '', group: '', page: 1 };
    location.hash = '#/exposure';
  }
});

document.addEventListener('toggle', (ev) => {
  if (ev.target.id === 'more') STATE.openMore = ev.target.open;
  if (ev.target.dataset.fold) STATE.folds[ev.target.open ? 'add' : 'delete'](ev.target.dataset.fold);
  if (ev.target.classList.contains('step') && ev.target.open) {
    // the first group is only remembered as "the first", so more pressing work can still take its place
    STATE.openGroup = ev.target === $('.step') ? null : ev.target.dataset.group;
  }
}, true);

document.addEventListener('click', (ev) => {
  const opened = ev.target.closest('[data-opened]');
  if (opened) {                  // the link opens as usual; then "I sent it" becomes the main button
    STATE.opened.add(opened.dataset.opened);
    const key = STATE.drawerKey;
    if (STATE.view === 'first' && !key) {
      opened.classList.remove('primary');
      const record = $('.fold[data-fold$=":record"]', opened.closest('.site'));
      if (record) record.open = true;             // the next thing to do when you come back
    }
    if (STATE.view === 'lookup' && !key) {         // the answers are what you need when you come back
      opened.classList.remove('primary');
      $$('#look-card .choice').forEach(b => { b.disabled = false; });
      const seen = $('[data-act="look-seen"]');
      if (seen) seen.remove();
    }
    setTimeout(() => { if (key && STATE.drawerKey === key && !($('#reply-text') || {}).value) openBroker(key); }, 300);
    return;
  }
  const target = ev.target.closest('[data-act]');
  if (target) { ev.preventDefault(); act(target.dataset.act, target, ev); return; }
  const row = ev.target.closest('tr.clickable');
  if (row && !ev.target.closest('a')) { openBroker(row.dataset.key); return; }
  if (ev.target.id === 'drawer' || ev.target.id === 'modal') { closeDrawer(); closeModal(); }
});

document.addEventListener('keydown', (ev) => {
  if (ev.key === 'Escape') { closeDrawer(); closeModal(); }
  if (ev.key === 'Enter' && ev.target.id === 'f-q') {
    STATE.filters = { q: ev.target.value.trim(), status: $('#f-status').value, type: $('#f-type').value, group: '', page: 1 };
    render();
  }
  if (ev.key === 'Enter' && ev.target.id === 'd-q') {
    STATE.dir = { q: ev.target.value.trim(), type: $('#d-type').value, page: 1 };
    render();
  }
});

window.addEventListener('hashchange', route);
window.addEventListener('DOMContentLoaded', async () => {
  const hash = (location.hash || '#/dashboard').replace('#/', '');
  if (['dashboard', 'exposure', 'removals', 'brokers', 'history', 'first', 'lookup'].indexOf(hash) >= 0) STATE.view = hash;
  await reload();
  if (!STATE.overview.profile) openProfile();
});
