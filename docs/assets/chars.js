/* Trang "Thiết kế nhân vật": một khung 3D duy nhất, bấm tên để đổi nhân vật.
   - Mô hình tải khi được chọn (GLB nén Draco + ảnh WebP, tools/chars/export_char.py), giữ tối đa 3 cái trong bộ nhớ.
   - Kéo để xoay, cuộn / chụm hai ngón để phóng to; tự xoay chậm khi không chạm vào.
   - Chỉ vẽ lại khi có chuyển động (xoay, phóng, tải xong) để đỡ tốn pin.
   ?shot=<key>: chế độ chụp ảnh đại diện (tools/chars/thumbs.py). */
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const DATA = window.CHARS || [];
const SHOT = new URLSearchParams(location.search).get('shot');
const coarse = matchMedia('(pointer: coarse)').matches;
const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;

const canvas = $('#cv-canvas');
const loadBox = $('#cv-load');
let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: !coarse, alpha: true, preserveDrawingBuffer: !!SHOT });
} catch (e) {
  document.body.classList.add('no-webgl');
}

if (renderer) {
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, SHOT ? 2 : coarse ? 1.5 : 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;

  const scene = new THREE.Scene();
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  const camera = new THREE.PerspectiveCamera(30, 1, 0.01, 200);

  // ánh sáng studio: đèn chính ấm phía trước-trái, đèn viền màu chương phía sau, ánh nền dịu
  const key = new THREE.DirectionalLight(0xfff1e0, 2.2);
  const rim = new THREE.DirectionalLight(0x9fb8d9, 2.4);
  const fill = new THREE.HemisphereLight(0xbfc8e0, 0x1a1410, 0.5);
  scene.add(key, rim, fill);

  // bóng mềm giả dưới chân (một tấm ảnh gradient, rẻ hơn đổ bóng thật)
  const sh = document.createElement('canvas');
  sh.width = sh.height = 128;
  const g = sh.getContext('2d'), gr = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  gr.addColorStop(0, 'rgba(0,0,0,.55)'); gr.addColorStop(1, 'rgba(0,0,0,0)');
  g.fillStyle = gr; g.fillRect(0, 0, 128, 128);
  const shadow = new THREE.Mesh(new THREE.PlaneGeometry(1, 1),
    new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(sh), transparent: true, depthWrite: false }));
  shadow.rotation.x = -Math.PI / 2;
  scene.add(shadow);

  const controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.enablePan = false;
  controls.rotateSpeed = 0.8;
  controls.zoomSpeed = 0.9;
  controls.minPolarAngle = 0.12;
  controls.maxPolarAngle = Math.PI * 0.62;
  controls.autoRotate = !reduce && !SHOT;
  controls.autoRotateSpeed = 0.9;

  const draco = new DRACOLoader().setDecoderPath(window.DRACO_URL).setDecoderConfig({ type: 'wasm' });
  const loader = new GLTFLoader().setDRACOLoader(draco);

  const cache = new Map();   // key -> THREE.Group (đã căn giữa)
  let current = null, currentKey = null, home = null, dirty = true, token = 0;

  function prep(root) {
    root.traverse(o => {
      if (!o.isMesh) return;
      o.frustumCulled = false;
      const ms = Array.isArray(o.material) ? o.material : [o.material];
      for (const m of ms) {
        m.envMapIntensity = 0.9;
        m.side = THREE.DoubleSide;
        if (m.transparent && m.map) {
          // tóc / ren / lông mi dạng thẻ: cắt theo alpha thay vì trộn (không lỗi thứ tự vẽ)
          m.transparent = false;
          m.alphaTest = coarse ? 0.45 : 0.3;
          m.alphaToCoverage = !coarse;
          m.depthWrite = true;
        } else if (m.transparent) {
          m.depthWrite = false;   // kính, pha lê
        }
      }
    });
    // đặt chân xuống đất, tâm ở giữa
    const box = new THREE.Box3().setFromObject(root);
    const c = box.getCenter(new THREE.Vector3());
    root.position.set(-c.x, -box.min.y, -c.z);
    const wrap = new THREE.Group();
    wrap.add(root);
    wrap.userData.size = box.getSize(new THREE.Vector3());
    return wrap;
  }

  function frame(size) {
    const h = size.y, w = Math.max(size.x, size.z);
    const fov = THREE.MathUtils.degToRad(camera.fov);
    const aspect = camera.aspect;
    // khoảng cách để cả chiều cao lẫn chiều ngang đều vừa khung (chừa lề)
    const dh = (h / 2) / Math.tan(fov / 2);
    const dw = (w / 2) / (Math.tan(fov / 2) * aspect);
    const d = Math.max(dh, dw) * 1.18;
    const target = new THREE.Vector3(0, h * 0.5, 0);
    home = { pos: new THREE.Vector3(0, h * 0.56, d).applyAxisAngle(new THREE.Vector3(0, 1, 0), -0.35), target };
    camera.near = d / 100; camera.far = d * 20;
    camera.updateProjectionMatrix();
    controls.minDistance = Math.max(h, w) * 0.22;
    controls.maxDistance = d * 2.2;
    camera.position.copy(home.pos);
    controls.target.copy(target);
    controls.update();
    const s = Math.max(size.x, size.z) * 1.5;
    shadow.scale.set(s, s, 1);
    key.position.set(-d * 0.6, h * 1.4, d * 0.9);
    rim.position.set(d * 0.7, h * 1.1, -d * 1.0);
    dirty = true;
  }

  function show(key2) {
    const d = DATA.find(x => x.key === key2) || DATA[0];
    if (!d) return;
    currentKey = d.key;
    const my = ++token;
    document.body.style.setProperty('--accent', d.accent || '#c9b48a');
    rim.color.set(d.accent || '#9fb8d9');
    const ready = grp => {
      if (my !== token) return;
      if (current) scene.remove(current);
      current = grp;
      scene.add(grp);
      frame(grp.userData.size);
      loadBox.classList.remove('on');
      document.body.classList.add('cv-ready');
      if (SHOT) requestAnimationFrame(() => requestAnimationFrame(() => { window.SHOT_READY = true; }));
    };
    if (cache.has(d.key)) { ready(cache.get(d.key)); return; }
    loadBox.classList.add('on');
    loadBox.firstElementChild.textContent = 'Đang tải mô hình…';
    loader.load(d.file, gltf => {
      const grp = prep(gltf.scene);
      cache.set(d.key, grp);
      // giữ tối đa 3 mô hình, giải phóng cái cũ nhất (trừ cái đang hiện)
      while (cache.size > 3) {
        const [k0, g0] = cache.entries().next().value;
        if (g0 === current || k0 === d.key) { cache.delete(k0); cache.set(k0, g0); break; }
        cache.delete(k0);
        dispose(g0);
      }
      ready(grp);
    }, e => {
      if (e.total) loadBox.firstElementChild.textContent = `Đang tải mô hình… ${Math.round(e.loaded / e.total * 100)}%`;
    }, err => {
      console.warn(err);
      loadBox.firstElementChild.textContent = 'Không tải được mô hình';
    });
  }

  function dispose(grp) {
    grp.traverse(o => {
      if (!o.isMesh) return;
      o.geometry.dispose();
      (Array.isArray(o.material) ? o.material : [o.material]).forEach(m => {
        for (const k in m) if (m[k] && m[k].isTexture) m[k].dispose();
        m.dispose();
      });
    });
  }

  function resize() {
    const r = canvas.getBoundingClientRect();
    renderer.setSize(r.width, r.height, false);
    camera.aspect = r.width / Math.max(1, r.height);
    camera.updateProjectionMatrix();
    if (current) frame(current.userData.size);
    dirty = true;
  }
  new ResizeObserver(resize).observe(canvas);

  // người xem chạm vào -> dừng tự xoay; để yên 6 giây -> xoay tiếp
  let idleT;
  controls.addEventListener('start', () => {
    controls.autoRotate = false;
    document.body.classList.add('cv-touched');
    clearTimeout(idleT);
  });
  controls.addEventListener('end', () => {
    clearTimeout(idleT);
    if (!reduce && !SHOT && spin) idleT = setTimeout(() => { controls.autoRotate = true; }, 6000);
  });
  controls.addEventListener('change', () => { dirty = true; });

  let spin = !reduce;
  const zoom = k => {
    const dir = camera.position.clone().sub(controls.target);
    const len = THREE.MathUtils.clamp(dir.length() * k, controls.minDistance, controls.maxDistance);
    camera.position.copy(controls.target).add(dir.setLength(len));
    controls.update();
  };
  $$('[data-act]').forEach(b => b.addEventListener('click', () => {
    const a = b.dataset.act;
    if (a === 'zin') zoom(0.8);
    if (a === 'zout') zoom(1.25);
    if (a === 'reset' && home) { camera.position.copy(home.pos); controls.target.copy(home.target); controls.update(); }
    if (a === 'spin') { spin = !spin; controls.autoRotate = spin; b.classList.toggle('on', spin); }
  }));

  let visible = true;
  new IntersectionObserver(([e]) => { visible = e.isIntersecting; }).observe(canvas);
  (function loop() {
    requestAnimationFrame(loop);
    if (!visible || document.hidden) return;
    const moving = controls.update();   // true khi còn quán tính / tự xoay
    if (moving || dirty || controls.autoRotate) {
      renderer.render(scene, camera);
      dirty = false;
    }
  })();

  window.CV = { show };
}

/* ---------- danh sách nhân vật ---------- */
const list = $('#cv-list');
const nameEl = $('#cv-name'), subEl = $('#cv-sub'), descEl = $('#cv-desc');
function select(k, push = true) {
  const d = DATA.find(x => x.key === k) || DATA[0];
  if (!d) return;
  $$('button', list).forEach(b => b.classList.toggle('on', b.dataset.key === d.key));
  nameEl.textContent = d.name;
  subEl.textContent = d.sub ? `${d.chapter} · ${d.sub}` : d.chapter;
  descEl.textContent = d.desc || '';
  document.title = `${d.name}${d.sub ? ' (' + d.sub + ')' : ''} — Thiết kế nhân vật`;
  if (push) try { history.replaceState(null, '', '#' + d.key); } catch { }
  const btn = $(`button[data-key="${d.key}"]`, list);
  if (btn && push) btn.scrollIntoView({ block: 'nearest', inline: 'center', behavior: reduce ? 'auto' : 'smooth' });
  if (window.CV) window.CV.show(d.key);
}
list.addEventListener('click', e => {
  const b = e.target.closest('button[data-key]');
  if (b) select(b.dataset.key);
});
addEventListener('keydown', e => {
  if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
  const i = DATA.findIndex(x => x.key === (location.hash.slice(1) || DATA[0].key));
  const j = (i + (e.key === 'ArrowRight' ? 1 : -1) + DATA.length) % DATA.length;
  select(DATA[j].key);
});
select(SHOT || location.hash.slice(1) || (DATA[0] && DATA[0].key), false);
if (SHOT) document.documentElement.classList.add('cv-shot');
