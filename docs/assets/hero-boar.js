/* Trang chủ kiểu Dogstudio: lợn rừng 3D ("lợn đầu trang" — lợn con chồm giữa dây leo lá, tools/blender_lon_dau_trang.py)
   đi theo người đọc suốt trang.
   - Mỗi phần (đầu trang, trích dẫn, mục lục, chân trang) có một "góc máy" riêng; cuộn tới đâu,
     con lợn lướt mượt (có quán tính) sang vị trí/góc xoay/kích thước của phần đó.
   - Ánh sáng đổi màu theo phần; rê chuột lên một chương trong mục lục -> nhuộm màu chương đó.
   - Đầu lợn cử động theo vòng lặp + nhìn theo con trỏ (uốn bằng shader, mô hình không có xương).
   - Cành cây/lá văng quanh trôi lững lờ. */
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const canvas = document.getElementById('boar');
const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
// điện thoại / máy cảm ứng: mô hình nhẹ (ít lưới, texture 1024), độ phân giải dựng hình thấp hơn
const light = matchMedia('(max-width: 900px), (pointer: coarse)').matches;

// Toạ độ mô hình (in ra bởi tools/blender_lon_dau_trang.py, dòng HERO_CONST):
// NECK = tâm xoay đầu; NECK0/AXIS/SPAN = vùng đầu (trọng số 0 -> 1 dọc trục gốc cổ -> giữa đầu);
// HEAD_BASIS = hướng mõm / đỉnh đầu / ngang đầu (ngó = quanh đỉnh đầu, gật = quanh trục ngang, nghiêng = quanh mõm)
// HERO_CONST_BEGIN (tools/blender_lon_dau_trang.py tự ghi lại đoạn này)
const NECK = new THREE.Vector3(0.0056, 0.3567, 0.0289);
const NECK0 = new THREE.Vector3(-0.0321, 0.3066, -0.0677);
const AXIS = new THREE.Vector3(0.3275, 0.4349, 0.8388);
const SPAN = new THREE.Vector2(0.0724, 0.204);
const HEAD_BASIS = new THREE.Matrix3().set(   // cột = FWD, UP, SIDE
  0.3626, -0.028, -0.9315,
  0.077, 0.997, 0.0,
  0.9288, -0.0717, 0.3637);
const FADE = new THREE.Vector2(-0.9588, -0.6588);   // mờ dần phần thấp nhất (ngọn dây leo)
// Tâm quay = trọng tâm thân lợn (không lấy tâm khung bao, vì lá và dây leo trải rộng quanh)
const PIVOT = new THREE.Vector3(0.0464, 0.0857, 0.1029);
// HERO_CONST_END

/* Góc máy cho từng phần: vị trí (x, y, z), xoay quanh trục đứng (ry), cúi/ngẩng (rx), cỡ (s),
   màu đèn viền trái/phải, độ sáng. ry = -π/2: mũi hướng thẳng về người xem. */
// fade: độ rõ của con lợn (1 = rõ). Mục lục có 2 điểm (đầu + cuối) để con lợn đứng yên một chỗ suốt danh sách.
const KEYS = [
  { sel: '.hero',  face: true, sx: 0.52, sa: 1.12, x: 1.15, y: 0.0,  z: 1.9,  ry: -2.2,  rx: 0.0,  s: 1.12,  rimL: 0x7a5cff, rimR: 0x2ec5ff, light: 1.0, fade: 1,
    ph: { x: -0.25, y: -0.5, z: 1.9, s: 0.85 } },     // cận đầu, bên phải  (ph = điện thoại dọc: khoảng trống giữa tiêu đề và đoạn giới thiệu)
  { sel: '.quote', x: -1.85, y: -0.1, z: 0.2,  ry: -3.0,  rx: 0.0,  s: 0.95, rimL: 0x9b6bff, rimR: 0xff7a3c, light: 1.0, fade: 1,
    ph: { x: 0, y: 0.6, z: 0.2, s: 0.85 } },     // toàn thân nhảy, bên trái  (điện thoại: phía trên câu trích dẫn)
  // đọc thử: chữ bên trái, con lợn lùi về bên phải, ánh lửa ấm
  { sel: '.trial', x: 1.45, y: -0.25, z: 0.3, ry: -1.7, rx: 0.05, s: 0.9, rimL: 0xd9a35b, rimR: 0x7a5cff, light: 0.95, fade: 0.85, ph: { fade: 0 } },   // điện thoại: kín chữ -> ẩn
  // mục lục (như danh sách dự án Dogstudio): con lợn nhỏ lại, đứng bên phải sau danh sách, đổi màu theo chương
  { sel: '.toc',   x: 1.55, y: -0.2, z: -0.5, ry: -2.0,  rx: 0.05, s: 0.8,  rimL: 0x3a7bff, rimR: 0x7a5cff, light: 0.9, fade: 0.9 },
  { sel: '.toc', end: true, x: 1.5, y: -0.1, z: -0.6, ry: -2.5, rx: 0.05, s: 0.8, rimL: 0x3a7bff, rimR: 0x7a5cff, light: 0.9, fade: 0.9 },
  // dải nhân vật: con lợn mờ hẳn để ảnh nhân vật nổi lên
  { sel: '.cast',  x: -1.6, y: -0.3, z: -1.2, ry: -0.9, rx: 0.05, s: 0.75, rimL: 0x7a5cff, rimR: 0x2ec5ff, light: 0.8, fade: 0.25, ph: { fade: 0 } },
  { sel: '.contact', x: 1.35, y: -0.15, z: 0.6, ry: -4.4, rx: 0.0, s: 0.9, rimL: 0xff7a3c, rimR: 0x9b6bff, light: 1.0, fade: 0.9, ph: { fade: 0 } },
  { sel: '.foot',  x: 0.1,  y: 0.35, z: 1.6,  ry: -6.0,  rx: -0.1, s: 1.0,  rimL: 0xff7a3c, rimR: 0x7a5cff, light: 0.88, fade: 1 },     // cận cảnh cuối trang, rõ lại
].filter(k => document.querySelector(k.sel));   // mục nào không có trên trang thì bỏ

// kích thước chung của con lợn (nhân với s của từng góc máy): máy tính / điện thoại dọc
const SIZE = { desk: 0.8, phone: 0.7 };
// tác giả không muốn con lợn cử động (đầu, thở, lá trôi, nghiêng theo chuột): chỉ còn đổi vị trí theo cuộn trang
const ANIM = false;
// con lợn là phù điêu dẹt: nhìn chéo trông như gãy -> luôn quay đúng góc của file blend (camera CAM_tranh, nhìn nghiêng 90°).
// tools/blender_lon_dau_trang.py xoay sẵn mô hình FACE_RY = 1.943 -> quay ngược lại, cộng thêm góc từ vị trí con lợn tới camera.
const FACE_RY = 1.943;   // chỉ góc máy có face: true (đầu trang) nhìn nghiêng đúng như file; các đoạn khác xoay như cũ
// sx: vị trí ngang theo tỉ lệ nửa bề rộng khung nhìn (0 = giữa, 1 = mép phải) — giữ đúng chỗ trên mọi tỉ lệ màn hình

// độ sáng tổng thể của con lợn đầu trang (lông sáng màu + lá cam -> cần nhẹ tay hơn nhiều so với con lợn rừng đen cũ)
const LOOK = { key: 46, rim: 22, fill: 0.75, env: 0.3, exposure: 1.05, rimGlow: 0.12, rimTint: 0.35, tint: 1.5 };

let renderer = null;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: !light, alpha: true, powerPreference: 'high-performance' });
} catch (e) {
  console.warn('WebGL không khả dụng — dùng ảnh tĩnh', e);
}

if (renderer) {
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, light ? 1.5 : 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.AgXToneMapping;   // giống Blender (AgX): lông sáng không bị cháy trắng như ACES
  renderer.toneMappingExposure = 0;

  const scene = new THREE.Scene();
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 60);

  // ánh sáng lấy theo file blend (đèn chính ấm trên-trái, đèn phụ lạnh yếu, đèn viền ấm sau lưng), giảm mạnh so với con lợn rừng đen cũ
  const key = new THREE.SpotLight(0xfff0dc, LOOK.key, 20, 0.6, 0.7, 1.5);
  key.position.set(-2.2, 3.6, 4.6);
  const rimL = new THREE.PointLight(0x7a5cff, LOOK.rim, 12, 1.6);
  rimL.position.set(-3, 1.6, -2.2);
  const rimR = new THREE.PointLight(0x2ec5ff, LOOK.rim, 12, 1.6);
  rimR.position.set(3, 0.8, -2);
  const fill = new THREE.HemisphereLight(0xc4c6d4, 0x1a1510, LOOK.fill);
  scene.add(key, key.target, rimL, rimR, fill);

  const boar = new THREE.Group();
  scene.add(boar);

  const U = {
    uHead: { value: new THREE.Vector3() },
    uNeck: { value: NECK },
    uNeck0: { value: NECK0 },
    uAxis: { value: AXIS },
    uSpan: { value: SPAN },
    uBasis: { value: HEAD_BASIS },
    uFade: { value: FADE },
    uTime: { value: 0 },
    uRim: { value: new THREE.Color(0x8f8cff) },
    uTint: { value: new THREE.Color(0xffffff) },   // màu chương đang chọn
    uTintAmt: { value: 0 },                          // 0 = màu gốc, 1 = nhuộm hẳn màu chương
  };
  // headOn = 1: thân lợn (đầu được uốn); 0: cành/lá (trôi lững lờ, không uốn theo đầu)
  // skinW = mô hình có trọng số đầu theo skin (thuộc tính headW, từ COLOR_0); không có thì ước lượng dọc trục cổ như cũ
  function patch(mat, headOn, skinW) {
    mat.envMapIntensity = LOOK.env;
    mat.transparent = true;
    mat.onBeforeCompile = sh => {
      Object.assign(sh.uniforms, U, { uHeadOn: { value: headOn } });
      sh.vertexShader = sh.vertexShader
        .replace('#include <common>', `#include <common>
          uniform vec3 uHead; uniform vec3 uNeck; uniform float uHeadOn; uniform float uTime; varying float vLocalY;
          uniform vec3 uNeck0; uniform vec3 uAxis; uniform vec2 uSpan; uniform mat3 uBasis;
          mat3 rotXYZ(vec3 a) {
            float cy = cos(a.x), sy = sin(a.x), cz = cos(a.y), sz = sin(a.y), cx = cos(a.z), sx = sin(a.z);
            mat3 ry = mat3(cy, 0., -sy, 0., 1., 0., sy, 0., cy);
            mat3 rz = mat3(cz, sz, 0., -sz, cz, 0., 0., 0., 1.);
            mat3 rx = mat3(1., 0., 0., 0., cx, sx, 0., -sx, cx);
            return ry * rz * rx;
          }
          ${skinW ? 'attribute vec4 headW;' : ''}
          float headWt(vec3 p) {
            ${skinW ? 'return headW.r;' : 'return smoothstep(uSpan.x, uSpan.y, dot(p - uNeck0, uAxis));'}
          }`)
        .replace('#include <beginnormal_vertex>', `#include <beginnormal_vertex>
          float hw = headWt(position) * uHeadOn;
          mat3 HR = uBasis * rotXYZ(uHead * hw) * transpose(uBasis);   // xoay trong hệ trục của đầu
          objectNormal = HR * objectNormal;`)
        .replace('#include <begin_vertex>', `#include <begin_vertex>
          transformed = HR * (transformed - uNeck) + uNeck;
          // cành/lá: trôi lững lờ, mỗi chỗ một nhịp
          float leaf = 1.0 - uHeadOn;
          vec3 ph = position * 3.1;
          transformed += leaf * vec3(sin(uTime * 0.7 + ph.y) * 0.025, sin(uTime * 0.9 + ph.x) * 0.035, cos(uTime * 0.6 + ph.z) * 0.025);
          vLocalY = position.y;`);
      sh.fragmentShader = sh.fragmentShader
        .replace('#include <common>', '#include <common>\nuniform vec3 uRim; uniform vec3 uTint; uniform float uTintAmt; uniform vec2 uFade; varying float vLocalY;')
        .replace('#include <dithering_fragment>', `#include <dithering_fragment>
          // nhuộm màu chương: giữ độ sáng tối của lông / bùn, thay sắc màu bằng màu chương
          float lum = dot(gl_FragColor.rgb, vec3(0.299, 0.587, 0.114));
          gl_FragColor.rgb = mix(gl_FragColor.rgb, uTint * lum * ${LOOK.tint.toFixed(2)}, uTintAmt);
          float rim = pow(1.0 - clamp(dot(normalize(vNormal), normalize(vViewPosition)), 0.0, 1.0), 2.4);
          gl_FragColor.rgb += uRim * rim * (${LOOK.rimGlow.toFixed(2)} + uTintAmt * ${LOOK.rimTint.toFixed(2)});
          gl_FragColor.a *= smoothstep(uFade.x, uFade.y, vLocalY);`);
    };
    mat.customProgramCacheKey = () => 'boar-' + headOn + (skinW ? 's' : '');
  }

  let ready = false;
  const draco = new DRACOLoader().setDecoderPath(new URL('./vendor/three/examples/jsm/libs/draco/gltf/', import.meta.url).href);
  new GLTFLoader().setDRACOLoader(draco).load((light && window.MODEL_URL_M) || window.MODEL_URL, g => {
    g.scene.traverse(o => {
      if (o.isMesh) {
        const isBody = /body/i.test(o.name) || /body/i.test(o.parent?.name || '');
        o.material = o.material.clone();
        o.material.vertexColors = false;   // COLOR_0 không phải màu: là trọng số đầu
        const col = o.geometry.getAttribute('color');
        let skinW = false;
        if (col) {
          if (isBody) { o.geometry.setAttribute('headW', col); skinW = true; }
          o.geometry.deleteAttribute('color');
        }
        patch(o.material, isBody ? 1 : 0, skinW);
        o.frustumCulled = false;
      }
    });
    g.scene.position.copy(PIVOT).negate();   // dời mô hình để trọng tâm thân nằm đúng tâm xoay của nhóm
    boar.add(g.scene);
    ready = true;
    document.body.classList.add('has-3d');
  }, undefined, e => console.warn('Không tải được mô hình lợn rừng', e));

  /* ---------- con trỏ + màu theo chương ---------- */
  const mouse = new THREE.Vector2(), mouseS = new THREE.Vector2();
  addEventListener('pointermove', e => mouse.set(e.clientX / innerWidth * 2 - 1, -(e.clientY / innerHeight) * 2 + 1));
  let tint = null;
  document.querySelectorAll('a.toc-row').forEach(r => {
    r.addEventListener('pointerenter', () => { tint = new THREE.Color(r.dataset.accent); });
    r.addEventListener('pointerleave', () => { tint = null; });
  });

  /* ---------- vòng lặp cử động đầu ---------- */
  const TAU = Math.PI * 2;
  function idle(t) {
    const p = t / 12;
    const look = Math.sin(TAU * p) * 0.34 + Math.sin(TAU * p * 2.6) * 0.06;
    const sniffEnv = Math.pow(Math.max(0, Math.sin(TAU * t / 3.4)), 10);
    const sniff = sniffEnv * (0.2 + Math.sin(t * 22) * 0.03);
    const nod = Math.sin(TAU * p * 2) * 0.06;
    return { yaw: look, pitch: sniff + nod, roll: look * 0.25, breathe: Math.sin(t * 1.5) };
  }

  /* ---------- góc máy theo vị trí cuộn ---------- */
  const secs = KEYS.map(k => document.querySelector(k.sel));
  function anchor(i) {   // điểm "đến": giữa màn hình đầu tiên của phần (hoặc màn hình cuối nếu end)
    const el = secs[i];
    if (KEYS[i].end) return el.offsetTop + el.offsetHeight - Math.min(el.offsetHeight, innerHeight) / 2;
    return el.offsetTop + Math.min(el.offsetHeight, innerHeight) / 2;
  }
  function scrollK() {
    const y = scrollY + innerHeight / 2;
    for (let i = 0; i < secs.length - 1; i++) {
      const a = anchor(i), b = anchor(i + 1);
      if (y < b) return i + THREE.MathUtils.clamp((y - a) / (b - a), 0, 1);
    }
    return secs.length - 1;
  }
  const ease = t => t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;   // easeInOutCubic
  const cur = { x: KEYS[0].x, y: KEYS[0].y, z: KEYS[0].z, ry: KEYS[0].ry, rx: KEYS[0].rx, s: KEYS[0].s, light: 1, fade: 1 };
  const cL = new THREE.Color(), cR = new THREE.Color(), tmpA = new THREE.Color(), tmpB = new THREE.Color(), actColor = new THREE.Color();
  const WHITE = new THREE.Color(0xffffff), KEY0 = key.color.clone(), FILL0 = fill.color.clone();

  let portrait = false;
  function resize() {
    renderer.setSize(innerWidth, innerHeight, false);
    const camZ = innerWidth < innerHeight ? 9 : 6, tanH = Math.tan(THREE.MathUtils.degToRad(15));
    const asp = innerWidth / innerHeight;
    for (const k of KEYS) {
      if (k.sx !== undefined) k.x = k.sx * (camZ - k.z) * tanH * asp;
      if (k.sa !== undefined) k.s = k.sa * Math.min(1, Math.sqrt(asp / 2));   // màn hẹp: nhỏ lại cho vừa khoảng trống bên phải chữ
      if (k.face) { const x = asp < 1 && k.ph && 'x' in k.ph ? k.ph.x : k.x, z = asp < 1 && k.ph && 'z' in k.ph ? k.ph.z : k.z; k.ry = -FACE_RY - Math.atan2(x, camZ - z); }
    }
    camera.aspect = innerWidth / innerHeight;
    portrait = innerWidth < innerHeight;
    camera.position.set(0, 0.2, portrait ? 9 : 6);
    camera.lookAt(0, 0, 0);
    camera.updateProjectionMatrix();
  }
  resize();
  addEventListener('resize', resize);

  const clock = new THREE.Clock();
  const head = new THREE.Vector3();
  let exposure = 0, odd = false;
  const actRow = () => document.querySelector('.toc-row.is-active');
  function frame() {
    requestAnimationFrame(frame);
    // con lợn gần như ẩn (sau mục lục): vẽ cách một khung hình, đỡ tốn pin
    odd = !odd;
    // tranh bìa chương đang phủ kín (mục lục) thì cũng chỉ vẽ cách một khung
    if (odd && (cur.fade < 0.12 || document.body.classList.contains('toc-cover-on'))) return;
    const dt = Math.min(clock.getDelta(), 0.05);
    if (!ready || document.hidden) return;
    const t = reduce ? 0 : clock.elapsedTime;
    U.uTime.value = ANIM ? t : 0;   // 0 = lá đứng yên
    exposure = Math.min(LOOK.exposure, exposure + dt * 0.5);

    // nội suy giữa hai góc máy gần nhất, rồi đuổi theo mềm (cảm giác có trọng lượng như Dogstudio)
    const k = scrollK();
    const i = Math.min(Math.floor(k), KEYS.length - 2), f = ease(k - i);
    const KA = KEYS[i], KB = KEYS[i + 1];
    const A = portrait && KA.ph ? { ...KA, ...KA.ph } : KA, B = portrait && KB.ph ? { ...KB, ...KB.ph } : KB;
    const damp = 1 - Math.pow(0.0025, dt);   // ~ chậm dần đều, độc lập tốc độ khung hình
    for (const p of ['x', 'y', 'z', 'ry', 'rx', 's', 'light', 'fade']) {
      let target = A[p] + (B[p] - A[p]) * f;
      if (portrait && p === 'x' && !(KA.ph && 'x' in KA.ph)) target *= 0.35;   // điện thoại: giữ con lợn gần giữa
      cur[p] += (target - cur[p]) * damp;
    }
    // màu: chương đang rê chuột > chương đang sáng theo cuộn > màu của góc máy
    const act = actRow();
    const want = tint || (act ? actColor.set(act.dataset.accent) : null);
    tmpA.set(A.rimL).lerp(tmpB.set(B.rimL), f); cL.lerp(want || tmpA, 0.06); rimL.color.copy(cL);
    tmpA.set(A.rimR).lerp(tmpB.set(B.rimR), f); cR.lerp(want || tmpA, 0.06); rimR.color.copy(cR);
    U.uRim.value.copy(cL).lerp(cR, 0.5);
    // Dogstudio: cả con vật đổi màu theo dự án -> thân lợn, đèn chính, ánh sáng nền cùng ngả sang màu chương
    if (want) U.uTint.value.lerp(want, 0.08);
    U.uTintAmt.value += ((want ? 0.62 : 0) - U.uTintAmt.value) * 0.07;
    key.color.lerp(want ? tmpA.copy(want).lerp(WHITE, 0.45) : KEY0, 0.06);
    fill.color.lerp(want || FILL0, 0.06);
    renderer.toneMappingExposure = exposure * cur.light;
    canvas.style.opacity = cur.fade.toFixed(3);   // mờ đi trong mục lục

    // con trỏ: cả con lợn nghiêng nhẹ theo (parallax), đầu nhìn theo
    mouseS.lerp(mouse, 0.05);
    const a = idle(t);
    if (ANIM) {
      head.x += (a.yaw * 0.6 + mouseS.x * 0.35 - head.x) * 0.08;
      head.y += (a.pitch + mouseS.y * 0.2 - head.y) * 0.1;
      head.z += (a.roll - head.z) * 0.08;
    }
    U.uHead.value.copy(head);

    const m = ANIM ? 1 : 0;
    boar.position.set(cur.x + m * (mouseS.x * 0.08), cur.y + m * (mouseS.y * 0.05 + Math.sin(t * 0.8) * 0.02), cur.z);
    boar.rotation.set(cur.rx - m * mouseS.y * 0.04, cur.ry + m * mouseS.x * 0.08, 0);
    const sz = cur.s * (portrait ? SIZE.phone : SIZE.desk);
    boar.scale.set(sz, sz * (1 + m * a.breathe * 0.006), sz * (1 + m * a.breathe * 0.01));
    renderer.render(scene, camera);
  }
  frame();
}
