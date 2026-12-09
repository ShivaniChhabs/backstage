// Layout rules, run inside the rendered slide. Returns {errors, warnings}.
() => {
  const errors = [], warnings = [], W = 1080, H = 1350;
  const slide = document.getElementById('slide');
  const name = el => (el.id && '#' + el.id + ' ' || '') + '"' + (el.innerText || el.className).trim().slice(0, 30).replace(/\s+/g, ' ') + '"';
  const blocks = [...slide.querySelectorAll('.blk')];
  const rects = blocks.map(b => {
    // Tight box around a block's visible content, including overflowing text
    const r = b.getBoundingClientRect(); let box = {l: r.left, t: r.top, r: r.right, b: r.bottom};
    const w = document.createTreeWalker(b, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) { if (!w.currentNode.data.trim()) continue;
      const g = document.createRange(); g.selectNodeContents(w.currentNode);
      for (const q of g.getClientRects()) box = {l: Math.min(box.l, q.left), t: box.t, r: Math.max(box.r, q.right), b: Math.max(box.b, q.bottom)}; }
    return box;
  });

  for (const f of ['72px "Instrument Serif"', '28px Inter', '42px Caveat'])
    if (![...document.fonts].some(x => x.status === 'loaded' && f.includes(x.family.replace(/"/g, '')))) errors.push('font not loaded: ' + f);
  for (const i of document.images) if (!i.naturalWidth) errors.push('image did not load: ' + i.src.slice(0, 80));
  document.querySelectorAll('.note img[data-empty]').forEach(() => errors.push('no writing found in the handwriting photo'));

  blocks.forEach((b, i) => {
    const r = rects[i];
    if (r.l < 40 || r.t < 40 || r.r > W - 40 || r.b > H - 40) errors.push(`${name(b)} runs into the slide edge`);
    for (let j = i + 1; j < blocks.length; j++) {
      const q = rects[j], ox = Math.min(r.r, q.r) - Math.max(r.l, q.l), oy = Math.min(r.b, q.b) - Math.max(r.t, q.t);
      if (ox > 6 && oy > 6) errors.push(`${name(b)} overlaps ${name(blocks[j])}`);
    }
  });
  slide.querySelectorAll('[data-fit]').forEach(el => {
    if (el.offsetHeight > +el.dataset.fit + 1) errors.push(`${name(el)} is too long to fit`);
  });

  let tilted = 0;
  slide.querySelectorAll('*').forEach(el => {
    const t = getComputedStyle(el).transform;
    if (t === 'none' || el.classList.contains('tape') || el.ownerSVGElement) return;
    const m = new DOMMatrix(t), deg = Math.abs(Math.atan2(m.b, m.a) * 180 / Math.PI);
    if (deg < 0.01) return;
    tilted++;
    if (!el.matches('.photo,.sticky')) errors.push(`${name(el)} is tilted; only photos and stickies may tilt`);
    if (deg < 0.99 || deg > 2.01) errors.push(`${name(el)} tilts ${deg.toFixed(1)}°; keep it 1 to 2°`);
  });
  if (tilted > 2) errors.push(`${tilted} tilted items; max two`);

  const tapes = [...slide.querySelectorAll('.tape')];
  tapes.forEach(t => {
    if (!t.parentElement.classList.contains('photo')) errors.push('tape on something that is not a photo');
    const a = t.getBoundingClientRect();
    blocks.forEach((b, i) => { if (b.contains(t)) return; const q = rects[i];
      if (Math.min(a.right, q.r) - Math.max(a.left, q.l) > 4 && Math.min(a.bottom, q.b) - Math.max(a.top, q.t) > 4) errors.push(`tape covers ${name(b)}`); });
  });

  const notes = slide.querySelectorAll('.note');
  if (notes.length > 1) errors.push('more than one handwritten note');
  if (notes.length && !document.getElementById('arrow')) errors.push('the handwritten note has no arrow');

  const path = document.getElementById('ap');
  if (path) {
    const L = path.getTotalLength(), hit = new Set();
    for (let d = 0; d < L; d += 6) { const p = path.getPointAtLength(d);
      rects.forEach((r, i) => { if (p.x > r.l + 2 && p.x < r.r - 2 && p.y > r.t + 2 && p.y < r.b - 2) hit.add(blocks[i]); }); }
    hit.forEach(b => errors.push(`the arrow crosses ${name(b)}`));
  }

  // Text size and contrast against the nearest solid background
  const lum = c => { const [r, g, b] = c.map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const rgb = s => s.match(/[\d.]+/g).map(Number);
  const seen = new Set(), w = document.createTreeWalker(slide, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) {
    const el = w.currentNode.parentElement; if (!w.currentNode.data.trim() || seen.has(el)) continue; seen.add(el);
    const cs = getComputedStyle(el);
    if (parseFloat(cs.fontSize) < 18.5) errors.push(`${name(el)} is ${cs.fontSize}; too small for a phone`);
    let p = el, bg = null;
    while (p && !bg) { const c = rgb(getComputedStyle(p).backgroundColor); if (c.length === 3 || c[3] === 1) bg = c; p = p.parentElement; }
    const a = lum(rgb(cs.color)), b = lum(bg || [255, 255, 255]), k = (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
    if (k < 4.5) errors.push(`${name(el)} contrast is ${k.toFixed(1)}:1; needs 4.5:1`);
  }

  // Balance: share of each quadrant covered by blocks
  const q = [[0, 0], [1, 0], [0, 1], [1, 1]].map(([x, y]) => {
    let hit = 0, n = 0;
    for (let i = x * W / 2 + 10; i < (x + 1) * W / 2; i += 20) for (let j = y * H / 2 + 10; j < (y + 1) * H / 2; j += 20) {
      n++; if (rects.some(r => i > r.l && i < r.r && j > r.t && j < r.b)) hit++; }
    return hit / n;
  });
  const corner = ['top left', 'top right', 'bottom left', 'bottom right'];
  for (let i = 0; i < 4; i++) if (q[i] < .22 && q[3 - i] > .5) warnings.push(`${corner[i]} is nearly empty while ${corner[3 - i]} is crowded`);
  return {errors, warnings};
}
