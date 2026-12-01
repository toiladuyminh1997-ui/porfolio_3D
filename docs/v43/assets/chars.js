/* Trang "Thiết kế nhân vật": ảnh xoay 360° render sẵn bằng Cycles (tools/chars/render_turntable.py) —
   đúng ánh sáng studio / HDRI của file .blend từng nhân vật, nên giống hệt các ảnh render mẫu.
   - Kéo ngang để xoay (có quán tính), tự xoay chậm khi để yên; giữa hai góc liền nhau ảnh được hoà mờ cho mượt.
   - Cuộn chuột / chụm hai ngón / nút +− để phóng to; khi phóng to, kéo để xem quanh và tải bản ảnh nét của góc đang xem.
   - Ảnh nhỏ (s_XX) của nhân vật được tải khi chọn, theo thứ tự rải đều các góc để xoay được ngay; ảnh lớn (l_XX) chỉ khi phóng to.
   Không dùng WebGL: chỉ một <canvas> 2D. */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const DATA = window.CHARS || [];
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const canvas = $('#cv-canvas'), ctx = canvas.getContext('2d');
  const loadBox = $('#cv-load'), loadTxt = loadBox.firstElementChild;

  const AUTO_TURN = 11;        // giây cho một vòng tự xoay
  const ZMAX = 4;
  let cur = null, small = [], large = new Map(), token = 0;
  let angle = 0, vel = 0, zoom = 1, panX = 0, panY = 0;   // pan: lệch tâm, theo phần của khung ảnh
  let spin = !reduce, touched = 0, dirty = true;
  let W = 1, H = 1, dpr = 1;

  /* ---------- tải ảnh ---------- */
  const url = (d, kind, i) => `${d.base}${kind}_${String(i).padStart(2, '0')}.webp`;
  const order = n => {   // 0, n/4, n/2, 3n/4, rồi chia đôi dần: xoay được (thô) ngay khi mới tải vài ảnh
    const out = [], seen = new Set();
    for (let step = n; step >= 1; step = Math.floor(step / 2)) {
      for (let i = 0; i < n; i += step) if (!seen.has(i)) { seen.add(i); out.push(i); }
      if (step === 1) break;
    }
    return out;
  };
  function loadSmall(d) {
    const my = ++token;
    small = new Array(d.n).fill(null);
    large = new Map();
    let got = 0;
    loadBox.classList.add('on');
    loadTxt.textContent = 'Đang tải ảnh xoay…';
    const q = order(d.n);
    let k = 0;
    const next = () => {
      if (my !== token || k >= q.length) return;
      const i = q[k++];
      const im = new Image();
      im.decoding = 'async';
      im.onload = () => {
        if (my !== token) return;
        small[i] = im;
        got++;
        dirty = true;
        loadTxt.textContent = `Đang tải ảnh xoay… ${Math.round(got / d.n * 100)}%`;
        if (got >= Math.min(d.n, 4)) loadBox.classList.remove('on');
        next();
      };
      im.onerror = next;
      im.src = url(d, 's', i);
    };
    for (let c = 0; c < 4; c++) next();   // 4 luồng tải song song
  }
  function wantLarge(i) {
    if (!cur || large.has(i)) return;
    const im = new Image();
    large.set(i, null);
    im.onload = () => { large.set(i, im); dirty = true; };
    im.src = url(cur, 'l', i);
  }

  /* ---------- vẽ ---------- */
  const nearest = i => {   // ảnh đã tải gần góc i nhất
    const n = small.length;
    for (let o = 0; o <= n / 2; o++) {
      if (small[(i + o) % n]) return (i + o) % n;
      if (small[(i - o + n) % n]) return (i - o + n) % n;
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
  function draw() {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = '#000';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    if (!cur || !small.length) return;
    const n = small.length, a = ((angle % n) + n) % n;
    const i0 = Math.floor(a), i1 = (i0 + 1) % n, f = a - i0;
    const [fw, fh] = fit();
    const s = zoom;
    const x = W / 2 - fw * s / 2 - panX * fw * s, y = H / 2 - fh * s / 2 - panY * fh * s;
    const hi = zoom > 1.2;
    const pick = i => {
      if (hi) { wantLarge(i); const L = large.get(i); if (L) return L; }
      const j = small[i] ? i : nearest(i);
      return j >= 0 ? small[j] : null;
    };
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.imageSmoothingQuality = 'high';
    const A = pick(i0);
    if (A) { ctx.globalAlpha = 1; ctx.drawImage(A, x, y, fw * s, fh * s); }
    // hoà mờ sang góc kế tiếp khi đang quay (36 góc -> chuyển động liền mạch hơn)
    if (f > 0.02 && !hi) {
      const B = small[i1];
      if (B && B !== A) { ctx.globalAlpha = f; ctx.drawImage(B, x, y, fw * s, fh * s); }
    }
    ctx.globalAlpha = 1;
  }

  /* ---------- tương tác ---------- */
  const pointers = new Map();
  let last = null, pinch = null, lastTap = 0;
  const pxPerFrame = () => Math.max(8, Math.min(22, W / 60));
  canvas.addEventListener('pointerdown', e => {
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    touched = performance.now();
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
    touched = performance.now();
    if (pinch && pointers.size === 2) {
      const [p, q] = [...pointers.values()];
      setZoom(pinch.z * Math.hypot(p.x - q.x, p.y - q.y) / pinch.d);
      return;
    }
    if (!last) return;
    const dx = e.clientX - last.x, dy = e.clientY - last.y, dt = Math.max(1, performance.now() - last.t);
    last = { x: e.clientX, y: e.clientY, t: performance.now() };
    if (zoom > 1.05) {   // đang phóng to: kéo để xem quanh
      const [fw, fh] = fit();
      panX -= dx / (fw * zoom);
      panY -= dy / (fh * zoom);
      clampPan();
    } else {             // kéo sang phải -> mặt trước nhân vật trôi theo ngón tay sang phải
      const d = dx / pxPerFrame();
      angle += d;
      vel = d / dt * 16;
    }
    dirty = true;
  });
  const up = e => {
    pointers.delete(e.pointerId);
    if (pointers.size < 2) pinch = null;
    if (!pointers.size) last = null;
  };
  canvas.addEventListener('pointerup', up);
  canvas.addEventListener('pointercancel', up);
  canvas.addEventListener('wheel', e => {
    e.preventDefault();
    touched = performance.now();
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
    clampPan();
    vel = 0;
    document.body.classList.toggle('cv-zoomed', zoom > 1.05);
    dirty = true;
  }
  $$('[data-act]').forEach(b => b.addEventListener('click', () => {
    const a = b.dataset.act;
    touched = performance.now();
    if (a === 'zin') setZoom(zoom * 1.4);
    if (a === 'zout') setZoom(zoom / 1.4);
    if (a === 'reset') { setZoom(1); angle = Math.round(angle / small.length) * small.length; }
    if (a === 'spin') { spin = !spin; b.classList.toggle('on', spin); }
  }));

  function resize() {
    const r = canvas.getBoundingClientRect();
    dpr = Math.min(devicePixelRatio || 1, 2);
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
    if (!pointers.size && Math.abs(vel) > 0.002) {   // quán tính sau khi thả tay
      angle += vel;
      vel *= Math.pow(0.04, dt);
      dirty = true;
    } else if (spin && !pointers.size && zoom === 1 && performance.now() - touched > 5000) {
      angle += dt * small.length / AUTO_TURN;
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
    const btn = $(`button[data-key="${d.key}"]`, list);
    if (btn && push) btn.scrollIntoView({ block: 'nearest', inline: 'center', behavior: reduce ? 'auto' : 'smooth' });
    if (cur && cur.key === d.key) return;
    cur = d;
    angle = 0; vel = 0; zoom = 1; panX = panY = 0;
    document.body.classList.remove('cv-zoomed');
    loadSmall(d);
  }
  list.addEventListener('click', e => {
    const b = e.target.closest('button[data-key]');
    if (b) select(b.dataset.key);
  });
  addEventListener('keydown', e => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
    const i = Math.max(0, DATA.findIndex(x => x === cur));
    select(DATA[(i + (e.key === 'ArrowRight' ? 1 : -1) + DATA.length) % DATA.length].key);
  });
  addEventListener('hashchange', () => select(decodeURIComponent(location.hash.slice(1)), false));
  select(decodeURIComponent(location.hash.slice(1)) || (DATA[0] && DATA[0].key), false);
})();
