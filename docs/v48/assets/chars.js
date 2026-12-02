/* Trang "Thiết kế nhân vật": ảnh xoay 360° render sẵn bằng Cycles (tools/chars/render_turntable.py) —
   đúng ánh sáng studio / HDRI của file .blend từng nhân vật, nên giống hệt các ảnh render mẫu.
   - 72 góc (5°/góc). Kéo ngang để xoay (có đà nhẹ khi thả tay); không tự xoay.
   - Máy tính: bộ d_XX (≤1200x1100); điện thoại / màn dọc: bộ m_XX (≤760x760) cho nhẹ và mượt.
   - Cuộn chuột / chụm hai ngón / nút +− để phóng to: tải bản nét đầy đủ z_XX của góc đang xem.
   - Đứng yên ở một góc mà khung cần nét hơn bộ ảnh xoay (màn 2x–3x): cũng hiện bản z_XX của góc đó.
   - Ảnh được giải mã trước (img.decode) rồi mới dùng -> kéo không bị khựng vì giải mã giữa chừng.
   Không dùng WebGL: chỉ một <canvas> 2D. */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const DATA = window.CHARS || [];
  const canvas = $('#cv-canvas'), ctx = canvas.getContext('2d');
  const loadBox = $('#cv-load'), loadTxt = loadBox.firstElementChild;
  const PHONE = matchMedia('(max-width: 860px), (orientation: portrait)').matches;   // = media của <link preload>
  const SET = PHONE ? 'm' : 'd';
  const LANES = PHONE ? 4 : 6;   // số ảnh tải song song
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;

  const ZMAX = 4;
  let cur = null, frames = [], big = new Map(), token = 0, got = 0;
  let angle = 0, vel = 0, zoom = 1, panX = 0, panY = 0;   // pan: lệch tâm, theo phần của khung ảnh
  let dirty = true;
  let W = 1, H = 1, dpr = 1;

  /* ---------- tải ảnh ---------- */
  const url = (d, kind, i) => `${d.base}${kind}_${String(i).padStart(2, '0')}.webp`;
  const order = n => {   // 0, n/2, n/4, 3n/4… chia đôi dần: kéo xoay được (thô) ngay khi mới có vài góc
    const out = [], seen = new Set();
    for (let step = n; step >= 1; step = Math.floor(step / 2)) {
      for (let i = 0; i < n; i += step) if (!seen.has(i)) { seen.add(i); out.push(i); }
      if (step === 1) break;
    }
    for (let i = 0; i < n; i++) if (!seen.has(i)) out.push(i);
    return out;
  };
  const ready = im => (im.decode ? im.decode().catch(() => { }) : Promise.resolve()).then(() => im);
  function loadFrames(d) {
    const my = ++token;
    frames = new Array(d.n).fill(null);
    big = new Map();
    got = 0;
    loadBox.classList.add('on');
    loadTxt.textContent = 'Đang tải ảnh xoay…';
    const q = order(d.n);
    let k = 0;
    const next = () => {
      if (my !== token || k >= q.length) return;
      const i = q[k++];
      const im = new Image();
      im.decoding = 'async';
      im.onload = () => ready(im).then(() => {
        if (my !== token) return;
        frames[i] = im;
        got++;
        dirty = true;
        loadTxt.textContent = `Đang tải ảnh xoay… ${Math.round(got / d.n * 100)}%`;
        if (got >= Math.min(d.n, 8)) loadBox.classList.remove('on');
        next();
      });
      im.onerror = next;
      im.src = url(d, d.v === 2 ? SET : 's', i);   // v1: bộ 36 góc cũ (s_ / l_)
    };
    for (let c = 0; c < LANES; c++) next();
  }
  function wantBig(i) {   // bản nét đầy đủ (z_ / l_) của một góc: khi đứng yên hoặc phóng to
    if (!cur || big.has(i)) return;
    const im = new Image(), my = token;
    big.set(i, null);
    im.onload = () => ready(im).then(() => {
      if (my !== token) return;   // đã chuyển sang nhân vật khác
      big.set(i, im);
      dirty = true;
      // giữ tối đa 12 ảnh lớn đã giải mã (mỗi ảnh vài MB bộ nhớ); bỏ ảnh cũ nhất, trình duyệt vẫn còn bản cache
      const done = [...big.keys()].filter(k => big.get(k) && k !== i);
      for (const k of done.slice(0, Math.max(0, done.length - 11))) big.delete(k);
    });
    im.onerror = () => { if (my === token) big.delete(i); };
    im.src = url(cur, cur.v === 2 ? 'z' : 'l', i);
  }

  /* ---------- vẽ ---------- */
  const nearest = i => {   // ảnh đã tải gần góc i nhất
    const n = frames.length;
    for (let o = 0; o <= n / 2; o++) {
      if (frames[(i + o) % n]) return (i + o) % n;
      if (frames[(i - o + n) % n]) return (i - o + n) % n;
    }
    return -1;
  };
  function fit() {
    const ar = cur.w / cur.h;
    let fw = W * 0.96, fh = fw / ar;
    if (fh > H * 0.96) { fh = H * 0.96; fw = fh * ar; }
    return [fw, fh];
  }
  function clampPan() {
    if (!cur) return;
    const lim = Math.max(0, (zoom - 1) / 2 / zoom) * 1.05;
    panX = Math.max(-lim, Math.min(lim, panX));
    panY = Math.max(-lim, Math.min(lim, panY));
  }
  const smooth = t => t * t * (3 - 2 * t);
  function draw() {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = '#000';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    if (!cur || !frames.length) return;
    const n = frames.length, a = ((angle % n) + n) % n;
    const i0 = Math.floor(a) % n, i1 = (i0 + 1) % n;
    const [fw, fh] = fit();
    const s = zoom;
    const x = W / 2 - fw * s / 2 - panX * fw * s, y = H / 2 - fh * s / 2 - panY * fh * s;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    if (zoom > 1.15) {   // phóng to: một góc (gần nhất), bản nét z_ khi đã tải xong
      const i = Math.round(a) % n;
      wantBig(i);
      const j = frames[i] ? i : nearest(i);
      const im = big.get(i) || (j >= 0 ? frames[j] : null);
      if (im) ctx.drawImage(im, x, y, fw * s, fh * s);
      return;
    }
    // đứng yên ở một góc: nếu khung vẽ cần nhiều điểm ảnh hơn bộ ảnh xoay (điện thoại màn 3x, máy Retina, màn lớn)
    // thì hiện bản nét đầy đủ z_ của đúng góc đó -> lúc kéo dùng ảnh nhẹ cho mượt, dừng lại là nét
    if (!pointers.size && !vel && Math.abs(a - Math.round(a)) < 0.002) {
      const i = Math.round(a) % n, f0 = frames[i];
      if (!f0 || fh * dpr > f0.naturalHeight * 1.05) {
        wantBig(i);
        const im = big.get(i);
        if (im) { ctx.drawImage(im, x, y, fw * s, fh * s); return; }
      }
    }
    // hai góc liền nhau cách 5°: chỉ hoà mờ ở khoảng giữa (không thấy bóng đôi), còn lại hiện đúng một ảnh
    const f = smooth(Math.max(0, Math.min(1, (a - Math.floor(a) - 0.3) / 0.4)));
    let A = frames[i0], B = frames[i1];
    if (!A && !B) { const j = nearest(f < 0.5 ? i0 : i1); A = j >= 0 ? frames[j] : null; }
    if (A && (f < 1 || !B)) { ctx.globalAlpha = 1; ctx.drawImage(A, x, y, fw * s, fh * s); }
    if (B && (f > 0 || !A)) { ctx.globalAlpha = A ? f : 1; ctx.drawImage(B, x, y, fw * s, fh * s); }
    ctx.globalAlpha = 1;
  }

  /* ---------- tương tác ---------- */
  const pointers = new Map();
  let last = null, pinch = null, lastTap = 0;
  // một vòng = kéo khoảng 1,3 lần bề ngang khung (72 góc)
  const pxPerFrame = () => Math.max(4, Math.min(14, W * 1.3 / (frames.length || 72)));
  canvas.addEventListener('pointerdown', e => {
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    document.body.classList.add('cv-touched');
    vel = 0;
    if (pointers.size === 2) {
      const [p, q] = [...pointers.values()];
      pinch = { d: Math.hypot(p.x - q.x, p.y - q.y), z: zoom };
    } else {
      last = { x: e.clientX, y: e.clientY, t: performance.now() };
      const now = performance.now();
      if (now - lastTap < 300) setZoom(zoom > 1.2 ? 1 : 2.2, e);   // chạm / bấm đúp: phóng to tại điểm đó
      lastTap = now;
    }
  });
  canvas.addEventListener('pointermove', e => {
    if (!pointers.has(e.pointerId)) return;
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pinch && pointers.size === 2) {
      const [p, q] = [...pointers.values()];
      setZoom(pinch.z * Math.hypot(p.x - q.x, p.y - q.y) / pinch.d);
      return;
    }
    if (!last) return;
    const now = performance.now();
    const dx = e.clientX - last.x, dy = e.clientY - last.y, dt = Math.max(1, now - last.t);
    last = { x: e.clientX, y: e.clientY, t: now };
    if (zoom > 1.05) {   // đang phóng to: kéo để xem quanh
      const [fw, fh] = fit();
      panX -= dx / (fw * zoom);
      panY -= dy / (fh * zoom);
      clampPan();
    } else {             // kéo sang phải -> mặt trước nhân vật trôi theo ngón tay sang phải
      const d = dx / pxPerFrame();
      angle += d;
      vel = 0.7 * vel + 0.3 * (d / dt * 16);   // vận tốc làm mượt (góc / khung 60Hz) cho đà khi thả tay
    }
    dirty = true;
  });
  const up = e => {
    pointers.delete(e.pointerId);
    if (pointers.size < 2) pinch = null;
    if (!pointers.size) {
      if (last && performance.now() - last.t > 80) vel = 0;   // giữ yên rồi mới thả: không trôi
      last = null;
    }
  };
  canvas.addEventListener('pointerup', up);
  canvas.addEventListener('pointercancel', up);
  canvas.addEventListener('wheel', e => {
    e.preventDefault();
    setZoom(zoom * Math.exp(-e.deltaY * 0.0015), e);
  }, { passive: false });

  function setZoom(z, e) {
    const nz = Math.max(1, Math.min(ZMAX, z));
    if (e && cur) {   // giữ điểm dưới con trỏ đứng yên khi phóng
      const r = canvas.getBoundingClientRect();
      const [fw, fh] = fit();
      const mx = (e.clientX - r.left - W / 2) / (fw * zoom) + panX;
      const my = (e.clientY - r.top - H / 2) / (fh * zoom) + panY;
      panX = mx - (e.clientX - r.left - W / 2) / (fw * nz);
      panY = my - (e.clientY - r.top - H / 2) / (fh * nz);
    }
    zoom = nz;
    if (zoom === 1) panX = panY = 0;
    else angle = Math.round(angle);   // phóng to: dừng đúng một góc
    clampPan();
    vel = 0;
    document.body.classList.toggle('cv-zoomed', zoom > 1.05);
    dirty = true;
  }
  $$('[data-act]').forEach(b => b.addEventListener('click', () => {
    const a = b.dataset.act;
    if (a === 'zin') setZoom(zoom * 1.4);
    if (a === 'zout') setZoom(zoom / 1.4);
    if (a === 'reset') { setZoom(1); vel = 0; angle = Math.round(angle / (frames.length || 1)) * frames.length; dirty = true; }
  }));

  function resize() {
    const r = canvas.getBoundingClientRect();
    dpr = Math.min(devicePixelRatio || 1, 3);   // điện thoại màn 3x: vẽ đủ điểm ảnh, không để trình duyệt kéo giãn
    W = Math.max(1, r.width); H = Math.max(1, r.height);
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
    dirty = true;
  }
  new ResizeObserver(resize).observe(canvas);
  resize();

  let visible = true, prev = performance.now();
  new IntersectionObserver(([e]) => { visible = e.isIntersecting; }).observe(canvas);
  (function loop(t) {
    requestAnimationFrame(loop);
    const dt = Math.min(0.05, (t - prev) / 1000 || 0);
    prev = t;
    if (!visible || document.hidden || !cur) return;
    if (!pointers.size && Math.abs(vel) > 0.01) {   // đà ngắn sau khi thả tay, tắt hẳn sau chừng nửa giây
      angle += vel * dt * 60;
      vel *= Math.pow(0.006, dt);
      if (Math.abs(vel) <= 0.01) vel = 0;
      dirty = true;
    } else if (!pointers.size && zoom === 1 && Math.abs(angle - Math.round(angle)) > 0.001) {
      // dừng giữa hai góc: trượt nhẹ về góc gần nhất -> luôn dừng ở một ảnh nét, không hoà mờ
      const tgt = Math.round(angle);
      angle += (tgt - angle) * Math.min(1, dt * 12);
      if (Math.abs(tgt - angle) < 0.002) angle = tgt;
      dirty = true;
    }
    if (dirty) { draw(); dirty = false; }
  })(performance.now());

  /* ---------- danh sách nhân vật ---------- */
  const list = $('#cv-list');
  const nameEl = $('#cv-name'), subEl = $('#cv-sub'), descEl = $('#cv-desc');
  // tên luôn một dòng: tên dài (Chuồn Chuồn, Bướm Đêm) thu nhỏ cho vừa cột bên trái
  function fitName() {
    nameEl.style.fontSize = '';
    const room = nameEl.parentElement.clientWidth - 8, w = nameEl.offsetWidth;
    if (room > 0 && w > room) nameEl.style.fontSize = (parseFloat(getComputedStyle(nameEl).fontSize) * room / w).toFixed(1) + 'px';
  }
  if (document.fonts) document.fonts.ready.then(fitName);
  addEventListener('resize', fitName);
  function select(k, push = true) {
    const d = DATA.find(x => x.key === k) || DATA[0];
    if (!d) return;
    $$('button', list).forEach(b => b.classList.toggle('on', b.dataset.key === d.key));
    nameEl.textContent = d.name;
    fitName();
    subEl.textContent = d.chapter;
    descEl.textContent = d.desc || '';
    document.body.style.setProperty('--accent', d.accent || '#c9b48a');
    document.title = `${d.name} — Thiết kế nhân vật`;
    if (push) try { history.replaceState(null, '', '#' + d.key); } catch { }
    if (!cur || cur.key !== d.key) {   // tải ảnh trước, phần cuộn danh sách để sau (lỗi ở đó không chặn việc đổi nhân vật)
      cur = d;
      angle = 0; vel = 0; zoom = 1; panX = panY = 0;
      document.body.classList.remove('cv-zoomed');
      loadFrames(d);
      dirty = true;
    }
    const btn = $(`button[data-key="${d.key}"]`, list);
    if (btn && push) try { btn.scrollIntoView({ block: 'nearest', inline: 'center', behavior: reduce ? 'auto' : 'smooth' }); } catch { }
  }
  list.addEventListener('click', e => {
    const b = e.target.closest('button[data-key]');
    if (b) select(b.dataset.key);
  });
  // rê chuột / chạm vào tên: tải trước ảnh góc đầu -> bấm là hiện ngay
  const pre = new Set();
  const prefetch = e => {
    const b = e.target.closest && e.target.closest('button[data-key]');
    if (!b || pre.has(b.dataset.key)) return;
    const d = DATA.find(x => x.key === b.dataset.key);
    if (!d || d === cur) return;
    pre.add(d.key);
    const im = new Image();
    im.src = url(d, d.v === 2 ? SET : 's', 0);
  };
  list.addEventListener('pointerover', prefetch);
  list.addEventListener('focusin', prefetch);
  addEventListener('keydown', e => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
    const i = Math.max(0, DATA.findIndex(x => x === cur));
    select(DATA[(i + (e.key === 'ArrowRight' ? 1 : -1) + DATA.length) % DATA.length].key);
  });
  addEventListener('hashchange', () => select(decodeURIComponent(location.hash.slice(1)), false));
  select(decodeURIComponent(location.hash.slice(1)) || (DATA[0] && DATA[0].key), false);
})();
