/* Trang Giải mã — cây Yggdrasil bằng hạt sáng ở giữa, các chương là những tấm kính bay vòng quanh thân cây
   (tranh bìa chương). Kéo / lăn chuột / ← → để xoay vòng; bấm một tấm kính để mở các slide giải mã của chương đó.
   Dữ liệu: window.GM = { deck, pdf, items: [{key, label, title, en, realm, accent, bg, img, n}] } (tools/build.py). */
import * as THREE from 'three';

const D = window.GM, P = D.items, N = P.length;
const $ = (s, r = document) => r.querySelector(s);
const mobile = matchMedia('(max-width: 760px), (pointer: coarse)').matches;
const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
const body = document.body;

/* ---------------- dựng hình ---------------- */
const canvas = $('#gm-gl');
let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: !mobile, alpha: false, powerPreference: 'high-performance' });
} catch (e) {
  body.classList.add('gm-nogl');
  throw e;
}
renderer.setPixelRatio(Math.min(devicePixelRatio || 1, mobile ? 1.5 : 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 120);

const colBg = new THREE.Color('#07080d'), colAc = new THREE.Color('#d9c49a');
const wantAc = new THREE.Color();

/* nền: quầng sáng mờ theo màu chương đang chọn */
const bgMat = new THREE.ShaderMaterial({
  depthTest: false, depthWrite: false,
  uniforms: { uBg: { value: colBg }, uAc: { value: colAc }, uT: { value: 0 }, uAsp: { value: 1 } },
  vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 1., 1.); }',
  fragmentShader: `precision highp float; varying vec2 vUv; uniform vec3 uBg, uAc; uniform float uT, uAsp;
    float h(vec2 p){ return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
    void main(){
      vec2 p = vUv - .5; p.x *= uAsp;
      vec3 c = uBg;
      c += uAc * .10 * smoothstep(.9, .0, length(p - vec2(0., .05)));
      c += uAc * .05 * smoothstep(.7, .0, length(p - vec2(.1 * sin(uT * .05), -.55)));
      c *= 1. - .5 * smoothstep(.5, 1.3, length(p));
      c += (h(vUv * 900. + uT) - .5) * .012;
      gl_FragColor = vec4(c, 1.);
    }`,
});
const bgQuad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), bgMat);
bgQuad.frustumCulled = false; bgQuad.renderOrder = -10;
scene.add(bgQuad);

/* ---------- cây Yggdrasil bằng hạt sáng (thân xoắn, tán chùm, rễ toả, bụi sáng) ---------- */
const Y_TOP = 5.2, Y_BOT = -5.6;
const COUNT = mobile ? 22000 : 60000;
const gauss = () => (Math.random() + Math.random() + Math.random() - 1.5) / 1.5;
function buildTree() {
  const pos = new Float32Array(COUNT * 3), rnd = new Float32Array(COUNT * 4);
  const clumps = Array.from({ length: 12 }, (_, i) => {
    const a = i / 12 * Math.PI * 2 + Math.random() * .4, r = 1.2 + Math.random() * 2.6;
    return [Math.cos(a) * r, Y_TOP - 1.4 + Math.random() * 1.8, Math.sin(a) * r, .7 + Math.random() * .9];
  });
  for (let i = 0; i < COUNT; i++) {
    const u = Math.random();
    let x, y, z, k;
    if (u < .4) {            // thân
      y = Y_BOT + 1.2 + Math.random() * (Y_TOP - Y_BOT - 2.2);
      const flare = 1 + Math.max(0, (Y_BOT + 3.5 - y) / 2.5) * 1.4 + Math.max(0, (y - (Y_TOP - 2.4)) / 2) * .7;
      const r = (.42 + .12 * Math.sin(y * 1.7) + .07 * Math.sin(y * .6 + 1)) * flare;
      const a = Math.random() * Math.PI * 2 + y * .45, rr = r * (.75 + .25 * Math.sqrt(Math.random()));
      x = Math.cos(a) * rr + gauss() * .04; z = Math.sin(a) * rr + gauss() * .04; k = 0;
    } else if (u < .64) {    // tán
      const c = clumps[(Math.random() * clumps.length) | 0];
      x = c[0] + gauss() * c[3]; y = c[1] + gauss() * c[3] * .6; z = c[2] + gauss() * c[3]; k = 1;
    } else if (u < .76) {    // cành
      const c = clumps[(Math.random() * clumps.length) | 0], t = Math.random();
      x = c[0] * t + gauss() * .06; y = (Y_TOP - 2.6) + (c[1] - (Y_TOP - 2.6)) * Math.pow(t, .7) + gauss() * .06; z = c[2] * t + gauss() * .06; k = 1;
    } else if (u < .87) {    // rễ
      const a = ((Math.random() * 9) | 0) / 9 * Math.PI * 2 + gauss() * .08, t = Math.pow(Math.random(), .8);
      x = Math.cos(a) * t * 4.6; z = Math.sin(a) * t * 4.6; y = Y_BOT + .9 - t * 1.4 + Math.sin(t * 9 + a) * .2 + gauss() * .05; k = 2;
    } else {                 // bụi sáng
      x = (Math.random() - .5) * 30; y = (Math.random() - .5) * 18; z = (Math.random() - .5) * 20 - 4; k = 3;
    }
    pos.set([x, y, z], i * 3);
    rnd.set([Math.random(), Math.random(), Math.random(), k], i * 4);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setAttribute('aR', new THREE.BufferAttribute(rnd, 4));
  return g;
}
const treeMat = new THREE.ShaderMaterial({
  transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
  uniforms: { uT: { value: 0 }, uPx: { value: 1 }, uAc: { value: colAc }, uFade: { value: 1 } },
  vertexShader: `attribute vec4 aR; uniform float uT, uPx; varying vec4 vR; varying float vTw;
    void main(){
      vec3 p = position; float k = aR.w, s = aR.x * 6.2831;
      p += vec3(sin(uT * .23 + s), sin(uT * .31 + s * 1.3), cos(uT * .19 + s)) * (k > 2.5 ? .3 : (k > .5 ? .05 : .02));
      vec4 mv = modelViewMatrix * vec4(p, 1.);
      float size = k > 2.5 ? mix(1.4, 4.5, aR.y * aR.y) : (k > .5 && k < 1.5 ? mix(1.5, 8., pow(aR.y, 4.)) : mix(1.1, 3.2, aR.y));
      gl_PointSize = max(size * uPx / -mv.z, 1.1);
      gl_Position = projectionMatrix * mv;
      vR = aR; vTw = .55 + .45 * sin(uT * (1. + aR.z * 2.5) + s);
    }`,
  fragmentShader: `precision highp float; uniform vec3 uAc; uniform float uFade; varying vec4 vR; varying float vTw;
    void main(){
      float d = length(gl_PointCoord - .5);
      if (d > .5) discard;
      float a = smoothstep(.5, .05, d), core = smoothstep(.18, .0, d);
      vec3 warm = vec3(1., .84, .55), c = mix(uAc, mix(warm, vec3(.75, .95, .9), .5), vR.y * .7);
      c = mix(c, warm, step(.9, vR.z) * .8);
      c = mix(c, vec3(1.), step(.985, vR.x));
      float k = vR.w, al = k > 2.5 ? .8 : (k > 1.5 ? .8 : (k > .5 ? .75 : .55));
      gl_FragColor = vec4(c * (a * .9 + core * 1.6), 1.) * al * vTw * uFade;
    }`,
});
const tree = new THREE.Points(buildTree(), treeMat);
tree.frustumCulled = false;
scene.add(tree);

/* ---------- các tấm kính chương: một vòng nghiêng quanh thân cây ---------- */
const ring = new THREE.Group();
ring.rotation.x = .2;                      // nghiêng: tấm phía trước thấp, phía sau cao
ring.position.y = -.9;                     // vòng quanh nửa dưới thân, để tán cây lộ ra phía trên
scene.add(ring);
let R = 6.2;
const CW = mobile ? 2.2 : 2.6, CH = CW / 1.6;
const STEP = Math.PI * 2 / N;
const cardVS = `uniform float uT, uHover; uniform vec2 uHit; varying vec2 vUv;
  void main(){
    vUv = uv; vec3 p = position;
    float bow = (uv.x - .5) * (uv.x - .5);
    p.z += -bow * .35;
    float d = distance(uv, uHit);
    p.z += sin(d * 22. - uT * 5.) * .03 * uHover * smoothstep(.6, .0, d);
    gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.);
  }`;
const cardFS = `precision highp float; uniform sampler2D uTex; uniform float uT, uAct, uHover, uAlpha; uniform vec3 uAc; uniform vec2 uHit;
  varying vec2 vUv;
  float box(vec2 p, vec2 b, float r){ vec2 q = abs(p) - b + r; return length(max(q, 0.)) + min(max(q.x, q.y), 0.) - r; }
  void main(){
    vec2 p = vUv - .5; p.x *= 1.6;
    float sd = box(p, vec2(.8, .5), .06);
    float shape = smoothstep(.004, -.004, sd);
    if (shape < .01) discard;
    vec2 dir = normalize(p + 1e-4);
    float edge = smoothstep(-.09, 0., sd);
    vec2 uv = vUv - dir * edge * .012;
    float ca = .0006 + uHover * .002;
    vec3 c = vec3(texture2D(uTex, uv + dir * ca).r, texture2D(uTex, uv).g, texture2D(uTex, uv - dir * ca).b);
    float g = dot(c, vec3(.299, .587, .114));
    c = mix(mix(vec3(g), uAc * g * 1.3, .3) * .55, c, .35 + .65 * uAct);
    float band = smoothstep(.08, .0, abs(vUv.x + vUv.y * .6 - fract(uT * .05) * 2.2 + .3));
    c += band * .06 * (.4 + uAct);
    float rim = smoothstep(.024, .0, abs(sd + .006));
    c += uAc * rim * (.5 + .7 * uAct) + vec3(1.) * smoothstep(.006, .0, abs(sd + .002)) * .3;
    c += uAc * .2 * uHover * smoothstep(.4, .0, distance(vUv, uHit));
    gl_FragColor = vec4(c, shape * uAlpha);
  }`;
const projAc = P.map(p => new THREE.Color(p.accent));
const cards = P.map((p, i) => {
  const mat = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, side: THREE.DoubleSide,
    uniforms: { uTex: { value: new THREE.Texture() }, uT: { value: 0 }, uAct: { value: 0 }, uHover: { value: 0 },
                uAlpha: { value: 0 }, uAc: { value: projAc[i] }, uHit: { value: new THREE.Vector2(.5, .5) } },
    vertexShader: cardVS, fragmentShader: cardFS,
  });
  const m = new THREE.Mesh(new THREE.PlaneGeometry(CW, CH, 32, 20), mat);
  m.userData.i = i;
  ring.add(m);
  return m;
});

/* ảnh tấm kính: tranh bìa chương + tên chương, vẽ bằng canvas 2D */
const loadImg = src => new Promise((ok, no) => { const im = new Image(); im.decoding = 'async'; im.onload = () => ok(im); im.onerror = no; im.src = src; });
async function cardTexture(p) {
  const W = 1024, H = 640, cv = document.createElement('canvas');
  cv.width = W; cv.height = H;
  const ctx = cv.getContext('2d');
  ctx.fillStyle = p.bg; ctx.fillRect(0, 0, W, H);
  if (p.img) {
    try {
      const im = await loadImg(p.img);
      const s = Math.max(W / im.width, H / im.height);
      ctx.drawImage(im, (W - im.width * s) / 2, (H - im.height * s) / 2, im.width * s, im.height * s);
    } catch (e) { /* không có ảnh: nền màu chương */ }
  }
  const v = ctx.createLinearGradient(0, 0, 0, H);
  v.addColorStop(0, 'rgba(0,0,0,.35)'); v.addColorStop(.45, 'rgba(0,0,0,.12)'); v.addColorStop(1, 'rgba(0,0,0,.78)');
  ctx.fillStyle = v; ctx.fillRect(0, 0, W, H);
  ctx.shadowColor = 'rgba(0,0,0,.7)'; ctx.shadowBlur = 24;
  ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic';
  ctx.fillStyle = p.accent;
  ctx.font = '600 30px Aptima, "Segoe UI", sans-serif';
  ctx.letterSpacing = '8px';
  ctx.fillText(p.realm.toUpperCase(), 56, 82);
  ctx.letterSpacing = '0px';
  ctx.fillStyle = '#f4ecdc';
  let fs = 92;
  ctx.font = `400 ${fs}px Aphrodite, serif`;
  while (ctx.measureText(p.title).width > W - 112 && fs > 50) { fs -= 4; ctx.font = `400 ${fs}px Aphrodite, serif`; }
  ctx.fillText(p.title, 56, H - 120);
  ctx.globalAlpha = .82;
  ctx.font = 'italic 400 30px Aptima, "Segoe UI", sans-serif';
  ctx.fillText(p.en, 58, H - 72);
  ctx.globalAlpha = 1;
  ctx.textAlign = 'right';
  ctx.fillStyle = p.accent;
  ctx.font = '500 26px Aptima, "Segoe UI", sans-serif';
  ctx.letterSpacing = '4px';
  ctx.fillText(`${p.n} SLIDE  →`, W - 56, H - 72);
  const t = new THREE.CanvasTexture(cv);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  return t;
}

/* ---------------- điều khiển: xoay vòng ---------------- */
let pos = 0, target = 0, lastInput = 0, opened = -1;
const mouse = new THREE.Vector2(-9, -9), mouseS = new THREE.Vector2();
const wrapI = i => ((Math.round(i) % N) + N) % N;
const cur = () => wrapI(pos);
const go = i => { target = i; lastInput = performance.now(); };
function goNearest(i) {   // đi đường ngắn nhất tới tấm i
  let d = i - wrapI(target);
  if (d > N / 2) d -= N; if (d < -N / 2) d += N;
  go(Math.round(target) + d);
}

addEventListener('wheel', e => {
  if (opened >= 0) return;
  e.preventDefault();
  target += e.deltaY * .0018; lastInput = performance.now();
}, { passive: false });
addEventListener('keydown', e => {
  if (e.key === 'Escape' && opened >= 0) return close();
  if (opened >= 0) return;
  if (['ArrowRight', 'ArrowDown'].includes(e.key)) go(Math.round(target) + 1);
  if (['ArrowLeft', 'ArrowUp'].includes(e.key)) go(Math.round(target) - 1);
  if (e.key === 'Enter') open(cur());
});
let drag = null;
canvas.addEventListener('pointerdown', e => { drag = { x: e.clientX, t: target, moved: 0 }; });
addEventListener('pointermove', e => {
  mouse.set(e.clientX / innerWidth * 2 - 1, -(e.clientY / innerHeight) * 2 + 1);
  if (!drag || opened >= 0) return;
  const dx = e.clientX - drag.x;
  drag.moved = Math.max(drag.moved, Math.abs(dx));
  target = drag.t - dx * (mobile ? .012 : .006); lastInput = performance.now();
});
addEventListener('pointerup', e => {
  const d = drag; drag = null;
  if (!d || opened >= 0) return;
  if (d.moved > 8) return;
  const hit = pick(e.clientX, e.clientY);
  if (hit != null) open(hit);    // bấm tấm kính nào mở giải mã chương đó
});
const ray = new THREE.Raycaster();
function pick(x, y) {
  ray.setFromCamera(new THREE.Vector2(x / innerWidth * 2 - 1, -(y / innerHeight) * 2 + 1), camera);
  const h = ray.intersectObjects(cards.filter(c => c.visible), false)[0];
  return h ? h.object.userData.i : null;
}

/* ---------------- giao diện chữ ---------------- */
const list = $('#gm-list');
list.innerHTML = P.map((p, i) => `<li><button data-i="${i}"><span class="gm-li-k">${p.label}</span>${p.title}</button></li>`).join('');
list.addEventListener('click', e => { const b = e.target.closest('button'); if (b) open(+b.dataset.i); });
list.addEventListener('pointerover', e => { const b = e.target.closest('button'); if (b) goNearest(+b.dataset.i); });
$('#gm-prev').addEventListener('click', () => go(Math.round(target) - 1));
$('#gm-next').addEventListener('click', () => go(Math.round(target) + 1));
let shown = -1;
function updateUI(i) {
  if (i === shown) return;
  shown = i;
  const p = P[i];
  $('#gm-pager-t').textContent = `${p.label} · ${p.title}`;
  $('#gm-cap-k').textContent = p.realm;
  $('#gm-cap-t').textContent = p.title;
  list.querySelectorAll('button').forEach(b => b.classList.toggle('on', +b.dataset.i === i));
  document.documentElement.style.setProperty('--gm-ac', p.accent);
}

/* ---------------- xem giải mã một chương (slide nhúng) ---------------- */
const view = $('#gm-view'), frameEl = $('#gm-frame');
function open(i, push = true) {
  const p = P[i];
  opened = i;
  goNearest(i);
  $('#gm-v-k').textContent = p.realm;
  $('#gm-v-t').textContent = p.title;
  $('#gm-v-n').textContent = `1 / ${p.n}`;
  view.style.setProperty('--gm-ac', p.accent);
  frameEl.src = `${D.deck}?ch=${encodeURIComponent(p.key)}`;
  view.hidden = false;
  body.classList.add('gm-open');
  if (push) history.pushState(null, '', '#/' + p.slug);
  setTimeout(() => frameEl.focus(), 300);
}
function close(push = true) {
  if (opened < 0) return;
  opened = -1;
  view.hidden = true;
  body.classList.remove('gm-open');
  frameEl.src = 'about:blank';
  if (push && location.hash) history.pushState(null, '', location.pathname + location.search);
}
$('#gm-v-x').addEventListener('click', () => close());
$('#gm-v-prev').addEventListener('click', () => frameEl.contentWindow?.postMessage({ gm: 'go', d: -1 }, '*'));
$('#gm-v-next').addEventListener('click', () => frameEl.contentWindow?.postMessage({ gm: 'go', d: 1 }, '*'));
addEventListener('message', e => {
  const d = e.data || {};
  if (d.gm === 'pos') $('#gm-v-n').textContent = `${d.i + 1} / ${d.n}`;
  if (d.gm === 'close') close();
});
function route() {
  const m = location.hash.match(/^#\/([\w-]+)/);
  const i = m ? P.findIndex(p => p.slug === m[1]) : -1;
  if (i >= 0) { if (opened !== i) { pos = target = i; open(i, false); } }
  else close(false);
}
addEventListener('popstate', route);

/* ---------------- khung hình ---------------- */
function resize() {
  const w = innerWidth, h = innerHeight;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.fov = w < h ? 56 : 38;
  camera.updateProjectionMatrix();
  R = w < h ? 2.9 : Math.min(4.8, 3.5 + (w / h - 1) * 1.3);
  bgMat.uniforms.uAsp.value = w / h;
  treeMat.uniforms.uPx.value = h * renderer.getPixelRatio() * .024;
}
resize();
addEventListener('resize', resize);

const clock = new THREE.Clock();
const tmp = new THREE.Vector3();
function frame() {
  requestAnimationFrame(frame);
  if (document.hidden) return;
  const dt = Math.min(clock.getDelta(), .05), t = reduce ? 0 : clock.elapsedTime;
  // tự trôi chậm khi không ai chạm; thôi lăn thì dừng đúng một tấm
  const idle = performance.now() - lastInput > 4000 && opened < 0 && !reduce;
  if (idle) target += dt * .06;
  else if (!drag && performance.now() - lastInput > 160) target += (Math.round(target) - target) * (1 - Math.pow(.004, dt));
  pos += (target - pos) * (1 - Math.pow(.01, dt));
  mouseS.lerp(mouse, 1 - Math.pow(.05, dt));

  const ox = camera.aspect < 1 ? 0 : -1.4;   // máy tính: cây lệch phải, chừa chỗ cho danh sách chương bên trái
  camera.position.set(ox + mouseS.x * .4, .6 + mouseS.y * .3, camera.aspect < 1 ? 15.5 : 14.5);
  camera.lookAt(ox, -.2, 0);
  tree.rotation.y = t * .03 - pos * STEP * .25;

  const ci = cur();
  wantAc.copy(projAc[ci]);
  colAc.lerp(wantAc, 1 - Math.pow(.2, dt));
  bgMat.uniforms.uT.value = t;
  treeMat.uniforms.uT.value = t;
  treeMat.uniforms.uFade.value += ((opened >= 0 ? .35 : 1) - treeMat.uniforms.uFade.value) * .08;

  // tấm kính: xếp quanh cây, luôn quay mặt về người xem; tấm phía trước rõ, phía sau mờ
  let hover = null;
  if (opened < 0 && !drag && !mobile && mouse.x > -2) {
    ray.setFromCamera(mouse, camera);
    const h = ray.intersectObjects(cards, false)[0];
    if (h) { hover = h; cards[h.object.userData.i].material.uniforms.uHit.value.lerp(h.uv, .2); }
  }
  canvas.style.cursor = hover ? 'pointer' : 'grab';
  cards.forEach((c, i) => {
    const a = (i - pos) * STEP;
    c.position.set(Math.sin(a) * R, Math.sin(t * .6 + i * 1.7) * .08, Math.cos(a) * R);
    c.quaternion.copy(camera.quaternion);
    tmp.copy(c.position).applyMatrix4(ring.matrixWorld);
    const front = (Math.cos(a) + 1) / 2;                     // 1 = phía trước, 0 = sau thân cây
    const u = c.material.uniforms;
    const isHover = hover && hover.object === c;
    u.uT.value = t;
    u.uAct.value += (((i === ci || isHover) ? 1 : front * .35) - u.uAct.value) * .1;
    u.uHover.value += ((isHover ? 1 : 0) - u.uHover.value) * .1;
    u.uAlpha.value = (.25 + .75 * front) * (opened >= 0 ? .25 : 1);
    const sc = (i === ci ? 1.18 : 1) * (isHover ? 1.06 : 1);
    c.scale.setScalar(c.scale.x + (sc - c.scale.x) * .12);
    c.renderOrder = Math.round(front * 100);
    c.visible = u.uAlpha.value > .02;
  });
  if (hover) updateUI(hover.object.userData.i); else updateUI(ci);
  renderer.render(scene, camera);
}

/* ---------------- tải ---------------- */
(async () => {
  await Promise.race([Promise.all([document.fonts.load('92px Aphrodite'), document.fonts.load('30px Aptima')]), new Promise(r => setTimeout(r, 2500))]);
  await Promise.all(P.map(async (p, i) => {
    try { cards[i].material.uniforms.uTex.value = await cardTexture(p); } catch (e) { console.warn('Không vẽ được tấm kính', p.key, e); }
  }));
  body.classList.remove('gm-loading');
  route();
})();
frame();
