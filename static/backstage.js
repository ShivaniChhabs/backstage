/*
 * backstage.js — Calendar, Grid preview, Needs queue, Post detail (Phase 2)
 *
 * Loaded after the main script in templates/index.html and uses its helpers:
 * authFetch, escHtml, errorText, openLightbox.
 * All rules (verified-only links, approval with open Needs, etc.) are enforced
 * by the server; this file shows the server's error messages as they come.
 */

// ── Data ──────────────────────────────────────────────────────────────────────

const BS = { tweets: [], pins: [], posts: [], needs: [], series: [], formulas: [], facts: [], tips: [], assets: [], colors: [] };

async function bsLoad(...tables) {
  await Promise.all(tables.map(async t => {
    const res = await authFetch(`/api/records/${t}`);
    if (!res.ok) throw new Error(await errorText(res));
    BS[t] = await res.json();
  }));
  if (tables.includes('needs')) refreshNeedsCount();
}

const byId = (table, id) => BS[table].find(r => r._id === id);

async function bsPatch(table, id, fields) {
  const res = await authFetch(`/api/update/${table}/${id}`, {
    method: 'PATCH', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ fields }),
  });
  if (!res.ok) throw new Error(await errorText(res));
  return (await res.json()).record;
}

async function bsCreate(table, fields) {
  const res = await authFetch(`/api/records/${table}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(fields),
  });
  if (!res.ok) throw new Error(await errorText(res));
  return (await res.json()).record;
}

// ── Small helpers ─────────────────────────────────────────────────────────────

const DAY_NAMES = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July',
                'August', 'September', 'October', 'November', 'December'];

function isoDate(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}
function parseDate(iso) { return new Date(iso + 'T00:00:00'); }
function fmtDate(iso) {
  return iso ? parseDate(iso).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' }) : '';
}
function firstSlideUrl(post) {
  const slides = Array.isArray(post.slides) ? post.slides : [];
  return (slides[0] && slides[0].image_url) || null;
}
function statusPill(status) {
  const cls = { 'Posted': 'status-posted', 'Needs you': 'status-needs', 'Draft': 'status-draft',
                'Approved': 'status-approved', 'Unused': 'status-unused',
                'Open': 'status-needs', 'Done': 'status-posted' }[status] || 'status-default';
  return status ? `<span class="status-badge ${cls}">${escHtml(status)}</span>` : '';
}
function openNeedsFor(postId) {
  return BS.needs.filter(n => n.post_id === postId && n.status === 'Open');
}
function postLabel(p) {
  return p.title || (p.series ? `Untitled ${p.series}` : 'Untitled post');
}
function thumbHtml(post, cls = 'bs-thumb') {
  const url = firstSlideUrl(post);
  return url
    ? `<img class="${cls}" src="${escHtml(url)}" alt="" loading="lazy">`
    : `<div class="${cls}">${escHtml(postLabel(post))}</div>`;
}
function refreshCurrentView() {
  const visible = id => document.getElementById(id).style.display !== 'none';
  if (visible('section-calendar')) loadCalendar();
  else if (visible('section-channels')) loadChannels();
  else if (visible('section-feed')) loadFeed();
  else if (visible('section-needs')) loadNeedsQueue();
  else refreshNeedsCount();
}
function refreshNeedsCount() {
  const open = BS.needs.filter(n => n.status === 'Open').length;
  document.getElementById('needs-count').textContent = open || '';
}

// ── Calendar ──────────────────────────────────────────────────────────────────

let calYear, calMonth;

async function loadCalendar() {
  const now = new Date();
  if (calYear === undefined) { calYear = now.getFullYear(); calMonth = now.getMonth(); }
  try {
    await bsLoad('posts', 'series', 'needs');
    const r = await authFetch('/api/settings/cadence_start');
    if (r.ok) cadenceStart = (await r.json()).value || DEFAULT_CADENCE_START;
  } catch (e) {
    document.getElementById('cal-root').innerHTML = `<div class="bs-banner">Could not load: ${escHtml(e.message)}</div>`;
    return;
  }
  renderCalendar();
}

function changeMonth(delta) {
  calMonth += delta;
  if (calMonth < 0) { calMonth = 11; calYear--; }
  if (calMonth > 11) { calMonth = 0; calYear++; }
  renderCalendar();
}

// Posting cadence: one post every other day, weekends included, counted from the
// cadence_start setting. Same rule as slides/week.py Cadence: post day k takes turn
// k of the rotation (series by rotation number); series sharing a number alternate.
const CADENCE_DAYS = 2;
const DEFAULT_CADENCE_START = '2026-12-14';
let cadenceStart = DEFAULT_CADENCE_START;

function daysBetween(a, b) { return Math.round((b - a) / 864e5); }
function mod(n, m) { return ((n % m) + m) % m; }

function isPostDay(date) {   // on or after the start, every other day; nothing before the start
  const d = daysBetween(parseDate(cadenceStart), date);
  return d >= 0 && mod(d, CADENCE_DAYS) === 0;
}

function seriesForDate(date) {
  if (!isPostDay(date)) return null;
  const ordered = [...BS.series].sort((a, b) => (a.created_at || '').localeCompare(b.created_at || ''));
  const nums = [...new Set(ordered.map(s => s.rotation).filter(r => /^\d+$/.test(r || '')))]
    .sort((a, b) => a - b);
  if (!nums.length) return '';
  const k = Math.floor(daysBetween(parseDate(cadenceStart), date) / CADENCE_DAYS);
  const group = ordered.filter(s => s.rotation === nums[mod(k, nums.length)]).map(s => s.name);
  return group[mod(Math.floor(k / nums.length), group.length)];
}

// First post day from Dec 1 to 14, where Color of the Year goes.
function cotyDay(year) {
  for (let d = 1; d <= 14; d++) {
    const day = new Date(year, 11, d);
    if (isPostDay(day)) return isoDate(day);
  }
  return `${year}-12-01`;
}

function renderCalendar() {
  const root = document.getElementById('cal-root');
  const first = new Date(calYear, calMonth, 1);
  const last = new Date(calYear, calMonth + 1, 0);
  const start = new Date(first);
  start.setDate(first.getDate() - ((first.getDay() + 6) % 7));   // Monday on/before the 1st
  const todayIso = isoDate(new Date());

  const byDate = {};
  BS.posts.forEach(p => { if (p.post_date) (byDate[p.post_date] = byDate[p.post_date] || []).push(p); });

  let html = `<div class="bs-toolbar">
      <button class="bs-btn" onclick="changeMonth(-1)">&#8249;</button>
      <h2>${MONTHS[calMonth]} ${calYear}</h2>
      <button class="bs-btn" onclick="changeMonth(1)">&#8250;</button>
      <span class="bs-muted">A post every other day. Click a post to open it, or an empty slot to start a draft.</span>
    </div>`;

  if (calMonth === 11) {
    const coty = BS.posts.find(p => p.series === 'Color of the Year' && (p.post_date || '').startsWith(`${calYear}-12`));
    html += `<div class="bs-banner">Color of the Year is due early this month. ${coty
      ? `Planned: <a href="#" onclick="openPostDetail('${coty._id}');return false">${escHtml(postLabel(coty))}</a>, ${fmtDate(coty.post_date)}.`
      : `<a href="#" onclick="newPostForSlot('${cotyDay(calYear)}','Color of the Year');return false">Start a draft</a> for ${fmtDate(cotyDay(calYear))}.`}</div>`;
  }

  html += '<div class="bs-cal-grid">';
  ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].forEach(d => html += `<div class="bs-cal-head">${d}</div>`);
  for (let d = new Date(start); d <= last || d.getDay() !== 1; d.setDate(d.getDate() + 1)) {
    const iso = isoDate(d);
    const inMonth = d.getMonth() === calMonth;
    const posts = byDate[iso] || [];
    const postDay = isPostDay(d);
    const slot = !posts.length && inMonth && postDay && iso >= todayIso;   // no draft slots in the past
    const empty = !posts.length && !slot;
    html += `<div class="bs-cal-day${inMonth ? '' : ' outside'}${iso === todayIso ? ' today' : ''}${postDay ? '' : ' rest'}${empty ? ' empty' : ''}">
      <div class="bs-cal-num"><span>${DAY_NAMES[d.getDay()]} ${d.getDate()}</span></div>`;
    posts.forEach(p => {
      const open = openNeedsFor(p._id).length;
      html += `<div class="bs-cal-post" onclick="openPostDetail('${p._id}')">
        ${thumbHtml(p)}
        <div style="min-width:0">
          <div class="bs-cal-title" title="${escHtml(postLabel(p))}">${escHtml(postLabel(p))}</div>
          <div class="bs-cal-meta">${statusPill(p.status)}${open ? `<span class="bs-needs-dot">${open} need${open > 1 ? 's' : ''}</span>` : ''}</div>
        </div>
      </div>`;
    });
    if (slot) {
      const series = seriesForDate(d) || '';
      html += `<button class="bs-cal-slot" onclick="newPostForSlot('${iso}','${escHtml(series)}')">
        ${escHtml(series || 'No series')}<span>+ draft</span></button>`;
    }
    html += '</div>';
  }
  html += '</div>';
  root.innerHTML = html;
}

async function newPostForSlot(date, series) {
  try {
    const fields = { post_date: date };
    if (series) fields.series = series;
    const rec = await bsCreate('posts', fields);
    BS.posts.push(rec);
    openPostDetail(rec._id);
  } catch (e) {
    alert('Could not create the draft: ' + e.message);
  }
}

// ── Grid preview ──────────────────────────────────────────────────────────────

async function loadFeed() {
  const root = document.getElementById('grid-root');
  let pinnedId = null;
  try {
    await bsLoad('posts', 'needs');
    pinnedId = (await authFetch('/api/settings/pinned_post_id').then(r => r.json())).value || null;
  } catch (e) {
    root.innerHTML = `<div class="bs-banner">Could not load: ${escHtml(e.message)}</div>`;
    return;
  }
  const posts = BS.posts.filter(p => p.status === 'Approved' || p.status === 'Posted')
    .sort((a, b) => (b.post_date || '').localeCompare(a.post_date || ''));
  const pi = posts.findIndex(p => p._id === pinnedId);
  if (pi > 0) posts.unshift(posts.splice(pi, 1)[0]);
  const posted = posts.filter(p => p.status === 'Posted').length;

  root.innerHTML = `
    <p class="bs-muted" style="text-align:center;margin-bottom:12px">Approved and Posted posts, newest first, as 4:5 tiles.</p>
    <div class="bs-phone">
      <div class="bs-phone-head">
        <div class="bs-avatar">DR</div>
        <div><div style="font-weight:700">whatshouldiwear.app</div>
             <div class="bs-muted">${posted} posted · ${posts.length - posted} approved, not yet posted</div></div>
      </div>
      <div class="bs-grid">${posts.map(p => `
        <div class="bs-grid-cell" onclick="openPostDetail('${p._id}')" title="${escHtml(postLabel(p))}">
          ${firstSlideUrl(p) ? `<img src="${escHtml(firstSlideUrl(p))}" alt="" loading="lazy">`
                             : `<div class="bs-placeholder">${escHtml(postLabel(p))}</div>`}
          ${p.status === 'Approved' ? '<div class="bs-grid-badge">Approved</div>' : ''}
          ${p._id === pinnedId ? '<div class="bs-grid-icon" style="left:6px;right:auto">📌</div>' : ''}
          ${(p.slides || []).length > 1 ? '<div class="bs-grid-icon">⧉</div>' : ''}
        </div>`).join('')}
      </div>
      ${posts.length ? '' : '<div class="bs-muted" style="padding:40px;text-align:center">Nothing approved yet.</div>'}
    </div>`;
}

// ── Needs queue ───────────────────────────────────────────────────────────────

let showDoneNeeds = false;

async function loadNeedsQueue() {
  try {
    await bsLoad('needs', 'posts');
  } catch (e) {
    document.getElementById('needs-root').innerHTML = `<div class="bs-banner">Could not load: ${escHtml(e.message)}</div>`;
    return;
  }
  renderNeedsQueue();
}

// Which slide a Need is about: the renderer saves it as need.slide. Older Needs
// ("Photo: moss on stone", "Write: trust the suede") are matched by their text.
function needSlideIndex(n, slides) {
  if (n.slide && slides[n.slide - 1]) return n.slide - 1;
  const m = /^(?:Photo|Write): (.+)$/.exec(n.ask || '');
  if (!m) return -1;
  const want = m[1].trim();
  return slides.findIndex(s => JSON.stringify(s.content || {}).includes(JSON.stringify(want).slice(1, -1)));
}

// The slide the Need is about, or the whole post as a strip when it isn't tied to one slide.
function needPreviewHtml(n, post) {
  const slides = (post && Array.isArray(post.slides) ? post.slides : []).filter(s => s.image_url);
  if (!slides.length) return '';
  const urls = JSON.stringify(slides.map(s => s.image_url));
  const at = needSlideIndex(n, slides);
  if (at >= 0) {
    return `<div class="bs-need-preview" title="Open the slides">
      <img src="${escHtml(slides[at].image_url)}" alt="Slide ${at + 1}" loading="lazy"
        onclick="openLightbox(${escHtml(urls)}, ${at})">
      <span>Slide ${at + 1} of ${slides.length}</span></div>`;
  }
  return `<div class="bs-need-preview strip" title="Open the slides">${slides.map((s, i) =>
    `<img src="${escHtml(s.image_url)}" alt="Slide ${i + 1}" loading="lazy" onclick="openLightbox(${escHtml(urls)}, ${i})">`).join('')}
    <span>${slides.length} slide${slides.length > 1 ? 's' : ''}</span></div>`;
}

function renderNeedsQueue() {
  const todayIso = isoDate(new Date());
  const open = BS.needs.filter(n => n.status === 'Open').sort((a, b) =>
    (a.due_date || '9999').localeCompare(b.due_date || '9999') || (a.created_at || '').localeCompare(b.created_at || ''));
  const done = BS.needs.filter(n => n.status === 'Done')
    .sort((a, b) => (b.updated_at || '').localeCompare(a.updated_at || '')).slice(0, 15);

  let html = `<div class="bs-needs">
    <div class="bs-toolbar"><h2>${open.length} open</h2>
      <span class="bs-muted">Oldest due first. Photos are resized on your phone before upload.</span></div>`;
  if (!open.length) html += '<div class="bs-banner">Nothing needs you right now.</div>';

  open.forEach(n => {
    const post = n.post_id ? byId('posts', n.post_id) : null;
    const overdue = n.due_date && n.due_date < todayIso;
    const isApproval = n.type === 'Photo approval' || n.type === 'Joke approval';
    const needsPhoto = n.type === 'Handwriting';
    html += `<div class="bs-need" id="need-${n._id}">${needPreviewHtml(n, post)}<div class="bs-need-main">
      <div class="bs-need-top">
        <span class="bs-chip">${escHtml(n.type || 'Other')}</span>
        ${n.due_date ? `<span class="bs-chip${overdue ? ' overdue' : ''}">Due ${fmtDate(n.due_date)}</span>` : ''}
        ${post ? `<span>for <span class="bs-need-post" onclick="openPostDetail('${post._id}')">${escHtml(postLabel(post))}</span>${post.post_date ? ` · ${fmtDate(post.post_date)}` : ''}</span>` : ''}
      </div>
      <div class="bs-need-ask">${escHtml(n.ask || '')}</div>
      ${n.upload ? `<div class="bs-need-upload"><img src="${escHtml(n.upload)}" alt="Uploaded photo" onclick="openLightbox(['${escHtml(n.upload)}'],0)">
        <button class="bs-btn" onclick="rotateUpload('${n._id}', this)" title="Turn the photo a quarter turn clockwise">Rotate ↻</button></div>` : ''}
      <div class="bs-need-actions">
        <label class="bs-btn big">${n.upload ? 'Replace photo' : 'Upload photo'}
          <input class="bs-file" type="file" accept="image/*" onchange="uploadForNeed('${n._id}', this)">
        </label>
        <button class="bs-btn big primary" onclick="completeNeed('${n._id}')"
          ${needsPhoto && !n.upload ? 'disabled title="Upload the handwriting photo first"' : ''}>
          ${isApproval ? 'Approve' : 'Done'}</button>
        <span class="bs-msg" id="need-msg-${n._id}"></span>
      </div>
    </div></div>`;
  });

  if (done.length) {
    html += `<div><button class="bs-btn" onclick="showDoneNeeds=!showDoneNeeds;renderNeedsQueue()">
      ${showDoneNeeds ? 'Hide' : 'Show'} recently done (${done.length})</button>
      ${showDoneNeeds ? `<ul class="bs-done-list">${done.map(n =>
        `<li>${escHtml(n.ask)} <span class="bs-muted">· ${escHtml(n.updated_by || '')}</span>
         <a href="#" onclick="reopenNeed('${n._id}');return false">reopen</a></li>`).join('')}</ul>` : ''}</div>`;
  }
  document.getElementById('needs-root').innerHTML = html + '</div>';
}

// Downscale phone photos so uploads stay small (Vercel caps request bodies at 4.5 MB).
async function shrinkImage(file, maxSide = 2000) {
  let bitmap;
  try { bitmap = await createImageBitmap(file); } catch { return file; }
  const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext('2d').drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  const blob = await new Promise(r => canvas.toBlob(r, 'image/jpeg', 0.85));
  return blob ? new File([blob], 'photo.jpg', { type: 'image/jpeg' }) : file;
}

async function uploadFile(file) {
  const form = new FormData();
  form.append('file', await shrinkImage(file));
  const res = await authFetch('/api/upload', { method: 'POST', body: form });
  if (!res.ok) throw new Error(await errorText(res));
  return (await res.json()).url;
}

async function uploadForNeed(needId, input) {
  const file = input.files && input.files[0];
  if (!file) return;
  const msg = document.getElementById(`need-msg-${needId}`);
  msg.className = 'bs-msg'; msg.textContent = 'Uploading…';
  try {
    const url = await uploadFile(file);
    const rec = await bsPatch('needs', needId, { upload: url });
    Object.assign(byId('needs', needId), rec);
    renderNeedsQueue();
  } catch (e) {
    msg.className = 'bs-msg err'; msg.textContent = e.message;
  }
}

// Phone photos of handwriting often come in sideways or upside down.
async function rotateUpload(needId, btn) {
  const need = byId('needs', needId);
  const msg = document.getElementById(`need-msg-${needId}`);
  btn.disabled = true;
  try {
    const res = await fetch(need.upload);
    if (!res.ok) throw new Error(`Could not load the photo (${res.status})`);
    const bmp = await createImageBitmap(await res.blob());
    const c = document.createElement('canvas');
    c.width = bmp.height; c.height = bmp.width;
    const g = c.getContext('2d');
    g.translate(c.width, 0); g.rotate(Math.PI / 2); g.drawImage(bmp, 0, 0);
    const blob = await new Promise(r => c.toBlob(r, 'image/jpeg', 0.9));
    const url = await uploadFile(new File([blob], 'rotated.jpg', { type: 'image/jpeg' }));
    Object.assign(need, await bsPatch('needs', needId, { upload: url }));
    renderNeedsQueue();
  } catch (e) {
    btn.disabled = false;
    if (msg) { msg.className = 'bs-msg err'; msg.textContent = e.message; }
  }
}

async function completeNeed(needId) {
  const msg = document.getElementById(`need-msg-${needId}`);
  try {
    await bsPatch('needs', needId, { status: 'Done' });
    await loadNeedsQueue();
  } catch (e) {
    if (msg) { msg.className = 'bs-msg err'; msg.textContent = e.message; }
  }
}

async function reopenNeed(needId) {
  try { await bsPatch('needs', needId, { status: 'Open' }); await loadNeedsQueue(); }
  catch (e) { alert(e.message); }
}

// ── Post detail ───────────────────────────────────────────────────────────────

let detailId = null;

async function openPostDetail(id) {
  detailId = id;
  try {
    await bsLoad('posts', 'needs', 'formulas', 'facts', 'tips', 'assets', 'colors', 'series');
  } catch (e) {
    alert('Could not load the post: ' + e.message);
    return;
  }
  if (!byId('posts', id)) { alert('That post no longer exists.'); return; }
  renderPostDetail();
  document.getElementById('post-modal').classList.add('open');
}

function closePostDetail() {
  document.getElementById('post-modal').classList.remove('open');
  detailId = null;
  refreshCurrentView();
}

document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && detailId && !document.getElementById('modal').classList.contains('open')) {
    closePostDetail();
  }
});

function formulaBlockers(f) {
  return (f.colors || []).map(p => byId('colors', p.color_id))
    .filter(c => !c || !c.verified).map(c => c ? c.name : 'missing color');
}

// Same test as slides/build.py weak_pairs: colors under 12 L* points apart blur together on a phone.
function weakPairs(f) {
  const L = hex => {
    const [r, g, b] = [1, 3, 5].map(i => { const v = parseInt(hex.slice(i, i + 2), 16) / 255;
      return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
    const y = 0.2126 * r + 0.7152 * g + 0.0722 * b;
    return y > 0.008856 ? 116 * Math.cbrt(y) - 16 : 903.3 * y;
  };
  const cs = (f.colors || []).map(p => byId('colors', p.color_id)).filter(c => c && c.hex), out = [];
  cs.forEach((a, i) => cs.slice(i + 1).forEach(b => {
    if (Math.abs(L(a.hex) - L(b.hex)) < 12) out.push(`${a.name} and ${b.name} are close in lightness; may not read on a phone`);
  }));
  return out;
}

function captionWarnings(text) {
  const warns = [];
  const tags = (text.match(/#[\p{L}\p{N}_]+/gu) || []).length;
  if (tags > 5) warns.push(`${tags} hashtags (max 5)`);
  if (text.includes('—')) warns.push('has an em dash');
  if (/save this/i.test(text)) warns.push('says "save this"');
  if (text.length > 2200) warns.push(`${text.length} characters (Instagram max 2200)`);
  return warns;
}

function renderPostDetail() {
  const p = byId('posts', detailId);
  const slides = Array.isArray(p.slides) ? p.slides : [];
  const urls = slides.map(s => s.image_url).filter(Boolean);
  const pins = (Array.isArray(p.pins) ? p.pins : []).filter(x => x && x.image_url);
  const pinUrls = pins.map(x => x.image_url);
  const openNeeds = openNeedsFor(p._id);
  const f = p.formula_id ? byId('formulas', p.formula_id) : null;
  const seriesOpts = ['', ...BS.series.map(s => s.name)];
  const checked = (list, id) => (p[list] || []).includes(id) ? 'checked' : '';

  const linkList = (table, list, isOn, describe) => BS[table].map(r => {
    const on = isOn(r) || checked(list, r._id);
    return `<label class="${on ? '' : 'off'}"><input type="checkbox" data-list="${list}" value="${r._id}"
      ${checked(list, r._id)} ${on ? '' : 'disabled'}> <span>${describe(r)}</span></label>`;
  }).join('') || '<span class="bs-muted">None yet</span>';

  const ratioBar = f ? `<div class="bs-ratio">${(f.colors || []).map(part => {
      const c = byId('colors', part.color_id) || {};
      return `<div title="${escHtml(c.name || '?')} ${part.ratio}" style="flex:${part.ratio};background:${escHtml(c.hex || 'repeating-linear-gradient(45deg,#eee 0 4px,#fff 4px 8px)')}"></div>`;
    }).join('')}</div>
    <div class="bs-muted" style="margin-top:4px">${(f.colors || []).map(part => {
      const c = byId('colors', part.color_id) || {};
      return `${part.ratio} ${escHtml(c.name || '?')}${part.role ? ` (${escHtml(part.role)})` : ''}`;
    }).join(' · ')}</div>${weakPairs(f).map(t => `<div class="bs-warn">${escHtml(t)}</div>`).join('')}` : '';

  const warns = captionWarnings(p.caption || '');

  document.getElementById('post-modal-inner').innerHTML = `
    <div class="bs-pd-head">
      <input class="bs-title" id="pd-title" type="text" value="${escHtml(p.title || '')}" placeholder="${escHtml(postLabel(p))}">
      ${statusPill(p.status)}
      <button class="bs-close" onclick="closePostDetail()" aria-label="Close">✕</button>
    </div>

    <div>
      <div class="bs-slides">${slides.length ? slides.map((s, i) => s.image_url
        ? `<img class="bs-thumb" src="${escHtml(s.image_url)}" alt="Slide ${i + 1}" onclick="openLightbox(${escHtml(JSON.stringify(urls))}, ${urls.indexOf(s.image_url)})">`
        : `<div class="bs-thumb" style="width:180px">Slide ${i + 1}<br>${escHtml(s.template)}<br>not rendered</div>`).join('')
        : '<div class="bs-muted">No slides yet. /draft-week will add them.</div>'}</div>
    </div>

    ${pins.length ? `<div class="bs-pins">
      <b>Pinterest pins</b> <span class="bs-muted">${pins.length} · 1000×1500 · in the download zip</span>
      <div class="bs-slides">${pins.map((pin, i) => `<div class="bs-pin">
        <img class="bs-thumb" src="${escHtml(pin.image_url)}" alt="Pin ${i + 1}" onclick="openLightbox(${escHtml(JSON.stringify(pinUrls))}, ${i})">
        <div class="bs-pin-title">${escHtml(pin.title || '')}</div>
        <button class="bs-btn" onclick="copyText(${escHtml(JSON.stringify(pin.title || ''))}, this)">Copy title</button>
      </div>`).join('')}</div>
    </div>` : ''}

    ${openNeeds.length || true ? `<div class="bs-pd-needs">
      <b>${openNeeds.length ? `${openNeeds.length} open need${openNeeds.length > 1 ? 's' : ''}` : 'No open needs'}</b>
      ${openNeeds.length ? `<ul>${openNeeds.map(n => `<li>${escHtml(n.type || '')}: ${escHtml(n.ask)}${n.due_date ? ` <span class="bs-muted">due ${fmtDate(n.due_date)}</span>` : ''}</li>`).join('')}</ul>
        <a href="#" onclick="closePostDetail();switchSection('needs', [...document.querySelectorAll('.nav-item')].find(x=>x.textContent.includes('Needs queue')));return false">Open the Needs queue</a>` : ''}
      <div class="bs-add-need" style="margin-top:8px">
        <select id="pd-need-type">${['Handwriting', 'Photo approval', 'Joke approval', 'Fact check', 'Other'].map(t => `<option>${t}</option>`).join('')}</select>
        <input type="text" id="pd-need-ask" placeholder='Ask, e.g. "Write: trust the suede"'>
        <input type="date" id="pd-need-due" title="Due date">
        <button class="bs-btn" onclick="addNeedForPost()">Add need</button>
      </div>
    </div>` : ''}

    <div class="bs-cols">
      <div>
        <div class="bs-field"><label><span>Caption</span><span id="pd-cap-count">${(p.caption || '').length}</span></label>
          <textarea id="pd-caption" rows="7" oninput="onCaptionInput()">${escHtml(p.caption || '')}</textarea>
          <div class="bs-warn" id="pd-cap-warn">${warns.join(' · ')}</div>
          <button class="bs-btn" style="align-self:flex-start" onclick="copyText(document.getElementById('pd-caption').value, this)">Copy caption</button>
        </div>
        <div class="bs-field"><label><span>Pinterest title</span><span id="pd-pin-count">${(p.pinterest_title || '').length}/100</span></label>
          <input type="text" id="pd-pinterest" maxlength="100" value="${escHtml(p.pinterest_title || '')}"
            oninput="document.getElementById('pd-pin-count').textContent=this.value.length+'/100'"></div>
        <div class="bs-field"><label><span>X text</span><span id="pd-x-count">${(p.x_text || '').length}/280</span></label>
          <textarea id="pd-x" rows="3" oninput="document.getElementById('pd-x-count').textContent=this.value.length+'/280'">${escHtml(p.x_text || '')}</textarea></div>
        <div class="bs-field"><label>Notes</label><textarea id="pd-notes" rows="2">${escHtml(p.notes || '')}</textarea></div>
      </div>
      <div>
        <div style="display:flex;gap:10px">
          <div class="bs-field" style="flex:1"><label>Date</label><input type="date" id="pd-date" value="${escHtml(p.post_date || '')}"></div>
          <div class="bs-field" style="flex:1.3"><label>Series</label><select id="pd-series">${seriesOpts.map(s =>
            `<option value="${escHtml(s)}" ${s === (p.series || '') ? 'selected' : ''}>${escHtml(s || '—')}</option>`).join('')}</select></div>
        </div>
        <div class="bs-field"><label><span>Cover type</span><span class="bs-muted">${escHtml(coverTypeHint(p))}</span></label>
          <select id="pd-cover">${['', ...COVER_TYPES].map(c =>
            `<option value="${c}" ${c === (p.cover_type || '') ? 'selected' : ''}>${c ? escHtml(COVER_TYPE_LABELS[c]) : '—'}</option>`).join('')}</select></div>
        <div class="bs-field"><label>Formula</label>
          <select id="pd-formula"><option value="">—</option>${BS.formulas.map(fm => {
            const blockers = formulaBlockers(fm);
            const current = fm._id === p.formula_id;
            return `<option value="${fm._id}" ${current ? 'selected' : ''} ${blockers.length && !current ? 'disabled' : ''}>
              ${escHtml(fm.name)}${blockers.length ? ` (unverified: ${escHtml(blockers.join(', '))})` : ''}</option>`;
          }).join('')}</select>${ratioBar}</div>
        <div class="bs-field"><label><span>Facts</span><span class="bs-muted">verified only</span></label>
          <div class="bs-checklist">${linkList('facts', 'fact_ids', r => r.verified,
            r => `${escHtml(r.text || '')}${r.legend ? ' <i>(legend)</i>' : ''}${r.verified ? '' : ' <i>not verified</i>'}`)}</div></div>
        <div class="bs-field"><label><span>Tips</span><span class="bs-muted">verified only</span></label>
          <div class="bs-checklist">${linkList('tips', 'tip_ids', r => r.verified,
            r => `${escHtml(r.text || '')} <span class="bs-muted">${escHtml(r.type || '')}</span>${r.verified ? '' : ' <i>not verified</i>'}`)}</div></div>
        <div class="bs-field"><label>Assets</label>
          <div class="bs-checklist">${linkList('assets', 'asset_ids', () => true,
            r => `${escHtml(r.kind || 'Asset')}: ${escHtml(r.source || r.url || '')}${r.approved ? '' : ' <i>not approved</i>'}`)}</div></div>
        <label style="display:flex;gap:8px;font-size:13px;align-items:center">
          <input type="checkbox" id="pd-app" ${p.app_slide ? 'checked' : ''}> Ends with the hang-tag app slide</label>
      </div>
    </div>

    <div class="bs-footer">
      <span class="bs-msg" id="pd-msg"><span class="bs-muted">Last edit: ${escHtml(p.updated_by || '')} ${p.updated_at ? new Date(p.updated_at).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : ''}</span></span>
      <button class="bs-btn" onclick="savePostDetail()">Save</button>
      ${p.status !== 'Approved' && p.status !== 'Posted' ? `<button class="bs-btn primary" onclick="approvePost()"
          ${openNeeds.length ? `disabled title="Finish the open needs first"` : ''}>Approve</button>` : ''}
      <button class="bs-btn" onclick="downloadForPosting(this)">Download for posting</button>
      ${p.status === 'Approved' ? `<button class="bs-btn primary" onclick="markPosted()">Mark posted</button>` : ''}
      ${p.status === 'Approved' || p.status === 'Posted' ? `<button class="bs-btn" onclick="togglePin()">Pin / unpin in grid</button>` : ''}
    </div>`;
}

// Cover types (visual-playbook.md, Dec 11 audit). Never the same one twice in a row.
const COVER_TYPES = ['photo', 'type', 'flat-lay', 'fabric', 'collage'];
const COVER_TYPE_LABELS = { photo: 'Photo (fills 70%+)', type: 'Type only', 'flat-lay': 'Flat lay / hanger',
                            fabric: 'Fabric close-up', collage: 'Collage (2 to 4 photos)' };
function coverTypeHint(p) {
  if (!p.post_date) return '';
  const dated = BS.posts.filter(x => x.post_date && x._id !== p._id).sort((a, b) => a.post_date.localeCompare(b.post_date));
  const prev = [...dated].reverse().find(x => x.post_date < p.post_date);
  const next = dated.find(x => x.post_date > p.post_date);
  const same = [prev, next].filter(x => x && x.cover_type && x.cover_type === p.cover_type);
  if (same.length) return `same as ${same.map(x => fmtDate(x.post_date)).join(' and ')}: switch one`;
  return prev && prev.cover_type ? `post before is ${prev.cover_type}` : '';
}

function onCaptionInput() {
  const text = document.getElementById('pd-caption').value;
  document.getElementById('pd-cap-count').textContent = text.length;
  document.getElementById('pd-cap-warn').textContent = captionWarnings(text).join(' · ');
}

function postFormValues() {
  const val = id => document.getElementById(id).value;
  const ids = list => [...document.querySelectorAll(`#post-modal-inner input[data-list="${list}"]:checked`)].map(i => i.value);
  return {
    title: val('pd-title').trim(),
    caption: val('pd-caption'),
    pinterest_title: val('pd-pinterest'),
    x_text: val('pd-x'),
    notes: val('pd-notes'),
    post_date: val('pd-date'),
    series: val('pd-series'),
    cover_type: val('pd-cover'),
    formula_id: val('pd-formula'),
    fact_ids: ids('fact_ids'),
    tip_ids: ids('tip_ids'),
    asset_ids: ids('asset_ids'),
    app_slide: document.getElementById('pd-app').checked,
  };
}

// Only send fields that changed. Empty values clear the field (null).
function postChanges() {
  const p = byId('posts', detailId);
  const changes = {};
  Object.entries(postFormValues()).forEach(([k, v]) => {
    const before = p[k];
    const empty = v === '' || (Array.isArray(v) && !v.length) || v === false;
    const beforeEmpty = before === undefined || before === null || before === '' || before === false
                        || (Array.isArray(before) && !before.length);
    if (empty && beforeEmpty) return;
    if (JSON.stringify(v) === JSON.stringify(before)) return;
    changes[k] = empty && k !== 'app_slide' ? null : v;
  });
  return changes;
}

function setMsg(text, kind = '') {
  const el = document.getElementById('pd-msg');
  if (el) { el.className = 'bs-msg ' + kind; el.textContent = text; }
}

async function savePostDetail(extra = {}) {
  const changes = { ...postChanges(), ...extra };
  if (!Object.keys(changes).length) { setMsg('No changes.', 'ok'); return true; }
  try {
    const rec = await bsPatch('posts', detailId, changes);
    Object.assign(byId('posts', detailId), rec);
    await bsLoad('posts', 'needs');
    renderPostDetail();
    setMsg('Saved.', 'ok');
    return true;
  } catch (e) {
    setMsg(e.message, 'err');
    return false;
  }
}

async function approvePost() { await savePostDetail({ status: 'Approved' }); }

async function markPosted() {
  if (!confirm('Mark this post as Posted? Do this after it is live on Instagram.')) return;
  await savePostDetail({ status: 'Posted' });
}

async function togglePin() {
  const current = (await authFetch('/api/settings/pinned_post_id').then(r => r.json())).value;
  await authFetch('/api/settings/pinned_post_id', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ value: current === detailId ? null : detailId }),
  });
  setMsg(current === detailId ? 'Unpinned.' : 'Pinned to the top of the grid.', 'ok');
}

async function addNeedForPost() {
  const ask = document.getElementById('pd-need-ask').value.trim();
  if (!ask) { setMsg('Write the ask first.', 'err'); return; }
  const fields = { type: document.getElementById('pd-need-type').value, ask, post_id: detailId };
  const due = document.getElementById('pd-need-due').value;
  if (due) fields.due_date = due;
  try {
    // Save edits first so the re-render after adding the need doesn't drop them
    if (!(await savePostDetail())) return;
    await bsCreate('needs', fields);
    await bsLoad('posts', 'needs');
    renderPostDetail();
    setMsg('Need added. The post is now waiting on you.', 'ok');
  } catch (e) {
    setMsg(e.message, 'err');
  }
}

async function copyText(text, btn) {
  try {
    await navigator.clipboard.writeText(text);
    if (btn) { const t = btn.textContent; btn.textContent = 'Copied'; setTimeout(() => btn.textContent = t, 1500); }
  } catch {
    alert('Could not copy. Select the caption and copy it by hand.');
  }
}

// ── Download for posting: zip of slide images + caption.txt; caption to clipboard ──

async function downloadForPosting(btn) {
  const p = byId('posts', detailId);
  const caption = p.caption || '';
  let copied = false;
  try { await navigator.clipboard.writeText(caption); copied = true; } catch {}
  const slides = (p.slides || []).filter(s => s.image_url);
  if (!slides.length) {
    setMsg(`No rendered slides yet.${copied ? ' Caption copied.' : ''}`, 'err');
    return;
  }
  btn.disabled = true;
  setMsg('Building zip…');
  try {
    const files = [];
    for (let i = 0; i < slides.length; i++) {
      const res = await fetch(slides[i].image_url);
      if (!res.ok) throw new Error(`Slide ${i + 1} would not download (${res.status})`);
      const type = res.headers.get('content-type') || '';
      const ext = type.includes('jpeg') ? 'jpg' : type.includes('webp') ? 'webp' : 'png';
      const name = `${String(i + 1).padStart(2, '0')}-${(slides[i].template || 'slide').replace(/[^a-z0-9-]+/gi, '-')}.${ext}`;
      files.push({ name, data: new Uint8Array(await res.arrayBuffer()) });
    }
    files.push({ name: 'caption.txt', data: new TextEncoder().encode(caption) });
    const pins = (p.pins || []).filter(x => x && x.image_url);
    for (let i = 0; i < pins.length; i++) {
      const res = await fetch(pins[i].image_url);
      if (!res.ok) throw new Error(`Pin ${i + 1} would not download (${res.status})`);
      files.push({ name: `pins/pin-${i + 1}.png`, data: new Uint8Array(await res.arrayBuffer()) });
    }
    if (pins.length) files.push({ name: 'pins/pin-titles.txt', data: new TextEncoder().encode(
      pins.map((x, i) => `pin-${i + 1}.png\n${x.title || ''}\n`).join('\n')) });
    const blob = new Blob([makeZip(files)], { type: 'application/zip' });
    const slug = (p.title || 'post').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `${p.post_date || 'undated'}-${slug}.zip`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
    setMsg(`Downloaded ${slides.length} slide${slides.length > 1 ? 's' : ''}${pins.length ? ` and ${pins.length} pins` : ''}.${copied ? ' Caption copied.' : ' Copy the caption from caption.txt.'}`, 'ok');
  } catch (e) {
    setMsg(e.message, 'err');
  } finally {
    btn.disabled = false;
  }
}

// Minimal zip writer (no compression; PNGs are already compressed).
const CRC_TABLE = (() => {
  const t = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1;
    t[n] = c >>> 0;
  }
  return t;
})();

function crc32(bytes) {
  let crc = 0xFFFFFFFF;
  for (let i = 0; i < bytes.length; i++) crc = CRC_TABLE[(crc ^ bytes[i]) & 0xFF] ^ (crc >>> 8);
  return (crc ^ 0xFFFFFFFF) >>> 0;
}

function makeZip(files) {
  const enc = new TextEncoder();
  const now = new Date();
  const dosTime = (now.getHours() << 11) | (now.getMinutes() << 5) | (now.getSeconds() >> 1);
  const dosDate = ((now.getFullYear() - 1980) << 9) | ((now.getMonth() + 1) << 5) | now.getDate();
  const parts = [], central = [];
  let offset = 0;
  files.forEach(f => {
    const name = enc.encode(f.name);
    const crc = crc32(f.data);
    const local = new DataView(new ArrayBuffer(30));
    local.setUint32(0, 0x04034b50, true); local.setUint16(4, 20, true); local.setUint16(6, 0x0800, true);
    local.setUint16(8, 0, true); local.setUint16(10, dosTime, true); local.setUint16(12, dosDate, true);
    local.setUint32(14, crc, true); local.setUint32(18, f.data.length, true); local.setUint32(22, f.data.length, true);
    local.setUint16(26, name.length, true); local.setUint16(28, 0, true);
    parts.push(new Uint8Array(local.buffer), name, f.data);

    const cen = new DataView(new ArrayBuffer(46));
    cen.setUint32(0, 0x02014b50, true); cen.setUint16(4, 20, true); cen.setUint16(6, 20, true);
    cen.setUint16(8, 0x0800, true); cen.setUint16(10, 0, true); cen.setUint16(12, dosTime, true);
    cen.setUint16(14, dosDate, true); cen.setUint32(16, crc, true); cen.setUint32(20, f.data.length, true);
    cen.setUint32(24, f.data.length, true); cen.setUint16(28, name.length, true);
    cen.setUint32(42, offset, true);
    central.push(new Uint8Array(cen.buffer), name);
    offset += 30 + name.length + f.data.length;
  });
  const centralSize = central.reduce((n, a) => n + a.length, 0);
  const end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true); end.setUint16(8, files.length, true); end.setUint16(10, files.length, true);
  end.setUint32(12, centralSize, true); end.setUint32(16, offset, true);
  return new Blob([...parts, ...central, new Uint8Array(end.buffer)]);
}


// ── All channels calendar: Instagram posts, Pinterest pins and tweets by day ──

const CHANNELS = {
  ig:  { label: 'IG',  name: 'Instagram' },
  pin: { label: 'Pin', name: 'Pinterest' },
  x:   { label: 'X',   name: 'X' },
};
let chOn = (() => { try { return JSON.parse(localStorage.getItem('bs_channels_on')) || { ig: true, pin: true, x: true }; }
                    catch { return { ig: true, pin: true, x: true }; } })();
let pinsTableId = null;
let chQuick = null;   // {kind, id} shown in the quick view

async function loadChannels() {
  const now = new Date();
  if (calYear === undefined) { calYear = now.getFullYear(); calMonth = now.getMonth(); }
  try {
    if (!pinsTableId) {
      const r = await authFetch('/api/tables');
      if (r.ok) pinsTableId = ((await r.json()).find(t => t.name === 'Pins') || {}).id || null;
    }
    await bsLoad('posts', 'tweets', 'needs');
    if (pinsTableId) {
      const r = await authFetch(`/api/records/${pinsTableId}`);
      if (!r.ok) throw new Error(await errorText(r));
      BS.pins = await r.json();
    }
  } catch (e) {
    document.getElementById('channels-root').innerHTML = `<div class="bs-banner">Could not load: ${escHtml(e.message)}</div>`;
    return;
  }
  renderChannels();
}

function changeChannelsMonth(delta) {
  calMonth += delta;
  if (calMonth < 0) { calMonth = 11; calYear--; }
  if (calMonth > 11) { calMonth = 0; calYear++; }
  renderChannels();
}

function toggleChannel(ch) {
  chOn[ch] = !chOn[ch];
  try { localStorage.setItem('bs_channels_on', JSON.stringify(chOn)); } catch {}
  renderChannels();
}

function channelItems() {
  const items = [];
  BS.posts.forEach(p => p.post_date && items.push({
    ch: 'ig', id: p._id, date: p.post_date, order: 1, title: postLabel(p),
    img: firstSlideUrl(p), status: p.status }));
  BS.pins.forEach(p => p.pin_date && items.push({
    ch: 'pin', id: p._id, date: p.pin_date, order: 2, title: p.title || 'Untitled pin',
    img: ((p.slides || [])[0] || {}).image_url || null, status: p.status }));
  BS.tweets.forEach(t => t.tweet_date && items.push({
    ch: 'x', id: t._id, date: t.tweet_date, order: t.slot === 'Evening' ? 4 : 0,
    title: t.text || '', tag: t.slot === 'Evening' ? 'X · PM' : t.slot === 'Morning' ? 'X · AM' : 'X',
    img: t.image_url || null, status: t.status }));
  return items.filter(i => chOn[i.ch]);
}

function renderChannels() {
  const root = document.getElementById('channels-root');
  const first = new Date(calYear, calMonth, 1);
  const last = new Date(calYear, calMonth + 1, 0);
  const start = new Date(first);
  start.setDate(first.getDate() - ((first.getDay() + 6) % 7));
  const todayIso = isoDate(new Date());

  const byDate = {};
  channelItems().forEach(i => (byDate[i.date] = byDate[i.date] || []).push(i));
  const inMonth = Object.keys(byDate).filter(d => d.startsWith(`${calYear}-${String(calMonth + 1).padStart(2, '0')}`));
  const counts = { ig: 0, pin: 0, x: 0 };
  inMonth.forEach(d => byDate[d].forEach(i => counts[i.ch]++));

  let html = `<div class="bs-toolbar">
      <button class="bs-btn" onclick="changeChannelsMonth(-1)">&#8249;</button>
      <h2>${MONTHS[calMonth]} ${calYear}</h2>
      <button class="bs-btn" onclick="changeChannelsMonth(1)">&#8250;</button>
      <div class="ch-toggles">${Object.entries(CHANNELS).map(([k, c]) =>
        `<button class="ch-toggle ch-${k}${chOn[k] ? ' on' : ''}" onclick="toggleChannel('${k}')">${c.name}${chOn[k] ? ` <span>${counts[k]}</span>` : ''}</button>`).join('')}</div>
    </div>`;
  html += '<div class="bs-cal-grid ch-grid">';
  ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].forEach(d => html += `<div class="bs-cal-head">${d}</div>`);
  for (let d = new Date(start); d <= last || d.getDay() !== 1; d.setDate(d.getDate() + 1)) {
    const iso = isoDate(d);
    const items = (byDate[iso] || []).sort((a, b) => a.order - b.order);
    html += `<div class="bs-cal-day ch-day${d.getMonth() === calMonth ? '' : ' outside'}${iso === todayIso ? ' today' : ''}${items.length ? '' : ' empty'}">
      <div class="bs-cal-num"><span>${DAY_NAMES[d.getDay()]} ${d.getDate()}</span></div>`;
    items.forEach(i => {
      const click = i.ch === 'ig' ? `openPostDetail('${i.id}')` : `openChannelQuick('${i.ch}','${i.id}')`;
      html += `<div class="ch-item ch-${i.ch}" onclick="${click}" title="${escHtml(i.title)}">
        ${i.img ? `<img class="ch-thumb" src="${escHtml(i.img)}" alt="" loading="lazy">` : `<div class="ch-thumb"></div>`}
        <div class="ch-body">
          <div class="ch-line"><span class="ch-tag">${i.tag || CHANNELS[i.ch].label}</span><span class="ch-dot ${statusDotClass(i.status)}" title="${escHtml(i.status || '')}"></span></div>
          <div class="ch-title">${escHtml(i.title)}</div>
        </div>
      </div>`;
    });
    html += '</div>';
  }
  html += '</div>';
  root.innerHTML = html;
}

function statusDotClass(status) {
  return { 'Posted': 'posted', 'Approved': 'approved', 'Needs you': 'needs' }[status] || 'draft';
}

function openChannelQuick(kind, id) {
  chQuick = { kind, id };
  renderChannelQuick();
  document.getElementById('ch-modal').classList.add('open');
}

function closeChannelQuick() {
  document.getElementById('ch-modal').classList.remove('open');
  chQuick = null;
}

function renderChannelQuick() {
  const { kind, id } = chQuick;
  const r = (kind === 'x' ? BS.tweets : BS.pins).find(x => x._id === id);
  if (!r) return;
  const post = r.post_id ? byId('posts', r.post_id) : null;
  const img = kind === 'x' ? r.image_url : ((r.slides || [])[0] || {}).image_url;
  const main = kind === 'x' ? (r.text || '') : (r.title || '');
  const extra = kind === 'x' ? (r.thread || '') : (r.description || '');
  const statuses = ['Draft', 'Needs you', 'Approved', 'Posted'];
  document.getElementById('ch-modal-inner').innerHTML = `
    <div class="bs-pd-head">
      <b style="flex:1">${kind === 'x' ? `Tweet · ${fmtDate(r.tweet_date)}${r.slot ? ', ' + escHtml(r.slot) : ''}` : `Pin · ${fmtDate(r.pin_date)}${r.board ? ' · ' + escHtml(r.board) : ''}`}</b>
      <button class="bs-close" onclick="closeChannelQuick()" aria-label="Close">✕</button>
    </div>
    <div class="ch-quick">
      ${img ? `<img class="ch-quick-img ${kind}" src="${escHtml(img)}" alt="" onclick="openLightbox(${escHtml(JSON.stringify([img]))}, 0)">` : ''}
      <div class="ch-quick-body">
        <div class="ch-quick-text">${escHtml(main)}</div>
        ${kind === 'x' ? `<div class="bs-muted">${main.length}/280${r.format ? ' · ' + escHtml(r.format) : ''}</div>` : ''}
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button class="bs-btn primary" onclick="copyText(${escHtml(JSON.stringify(main))}, this)">${kind === 'x' ? 'Copy tweet' : 'Copy title'}</button>
          ${extra ? `<button class="bs-btn" onclick="copyText(${escHtml(JSON.stringify(extra))}, this)">${kind === 'x' ? 'Copy thread' : 'Copy description'}</button>` : ''}
          ${img ? `<a class="bs-btn" href="${escHtml(img)}" target="_blank" rel="noopener" download>Open image</a>` : ''}
        </div>
        ${extra ? `<div class="ch-quick-extra">${escHtml(extra)}</div>` : ''}
        ${kind === 'pin' && r.link ? `<div class="bs-muted">Link: ${escHtml(r.link)}</div>` : ''}
        ${post ? `<div class="bs-muted">From the IG post <a href="#" onclick="closeChannelQuick();openPostDetail('${post._id}');return false">${escHtml(postLabel(post))}</a></div>` : ''}
        <div class="bs-field"><label>Status</label>
          <select onchange="setChannelStatus(this.value)">${statuses.map(s => `<option${s === r.status ? ' selected' : ''}>${s}</option>`).join('')}</select></div>
        ${r.notes ? `<div class="bs-muted">${escHtml(r.notes)}</div>` : ''}
      </div>
    </div>`;
}

async function setChannelStatus(status) {
  const { kind, id } = chQuick;
  const table = kind === 'x' ? 'tweets' : pinsTableId;
  try {
    const rec = await bsPatch(table, id, { status });
    const list = kind === 'x' ? BS.tweets : BS.pins;
    list[list.findIndex(x => x._id === id)] = rec;
    renderChannelQuick();
    renderChannels();
  } catch (e) {
    alert('Could not save: ' + e.message);
  }
}

document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && chQuick) closeChannelQuick();
});
