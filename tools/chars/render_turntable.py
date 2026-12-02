"""Ảnh xoay 360° của một nhân vật, render Cycles bằng chính World HDRI studio + đèn trong file .blend của nhân vật
(đúng thiết lập của các ảnh render mẫu: Cycles, AgX, nền trong suốt -> nền đen).

    blender -b --factory-startup <nguồn.blend> -P render_turntable.py -- <key> [N=36] [W=900] [H=1200] [SPP=128] [ONLY=0,9]

Nhân vật đứng yên đúng như trong file; camera + đèn + World HDRI cùng quay quanh trục đứng của nhân vật
-> mọi góc đều được chiếu sáng như ảnh chính diện, vải mô phỏng / lông / ràng buộc không bị tách. Khung hình tính theo hộp bao của nhân vật ở MỌI góc quay (không bị cắt khi xoay).
Ảnh PNG (RGBA) -> tools/chars/_work/frames/<key>/f_XX.png ; tools/chars/pack_turntable.py đổi sang WebP cho web.
"""
import bpy, json, math, os, re, sys, ctypes
from mathutils import Vector, Matrix, Euler

try:   # không làm đơ máy người dùng
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x40)
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[sys.argv.index('--') + 1:]
KEY = argv[0]
OPT = dict(a.split('=', 1) for a in argv[1:])
N = int(OPT.get('N', 36))
W, H = int(OPT.get('W', 0)), int(OPT.get('H', 0))   # 0 = tự chọn tỉ lệ theo dáng nhân vật (PIX điểm ảnh)
PIX = int(OPT.get('PIX', 900 * 1200))
SPP = int(OPT.get('SPP', 128))
ONLY = [int(x) for x in OPT['ONLY'].split(',')] if 'ONLY' in OPT else None
C = next(c for c in json.load(open(os.path.join(HERE, 'characters.json'), encoding='utf8'))['characters'] if c['key'] == KEY)
OUT = OPT.get('OUT') or os.path.join(HERE, '_work', 'frames', KEY)   # OUT=...: thư mục thử, không đè ảnh thật
os.makedirs(OUT, exist_ok=True)
log = lambda *a: print('[tt]', *a, flush=True)

sc = bpy.context.scene
vl = bpy.context.view_layer
sc.frame_set(C.get('frame', sc.frame_current))


# ---------------------------------------------------------------- nối lại texture mất đường dẫn
# Nhiều file trỏ ảnh tới chỗ cũ (vd. C:/fullbodytung_body_BaseColor.png) -> Cycles vẽ hồng / thiếu map
# (màu, alpha, độ nhám, kim loại, normal...). Tìm theo tên file trong thư mục nhân vật + thư viện BlendKit.
def relink_images():
    proj = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))          # E:/Profolio 3D
    roots = [os.path.join(proj, C['src'].replace('\\', '/').split('/')[0]),
             os.path.join(os.path.expanduser('~'), 'blenderkit_data')]
    index = {}
    for rt in roots:
        for dp, dn, fn in os.walk(rt):
            for f in fn:
                if f.lower().endswith(('.png', '.jpg', '.jpeg', '.tga', '.tif', '.tiff', '.exr', '.hdr', '.webp', '.bmp')):
                    index.setdefault(f.lower(), os.path.join(dp, f))
    fixed, missing = [], []
    # thư mục các ảnh đang mở được (để chọn đúng bản khi cả dự án có nhiều file trùng tên)
    used_dirs = set()
    for im in bpy.data.images:
        if im.source == 'FILE' and not im.packed_file:
            pth = bpy.path.abspath(im.filepath)
            if pth and os.path.exists(pth):
                used_dirs.add(os.path.normcase(os.path.dirname(os.path.abspath(pth))))
    wide = None   # chỉ mục cả E:/Profolio 3D, dựng khi cần (vd. thân Dương dùng map của Tùng ở tung/CL)

    def find_wide(base):
        nonlocal wide
        if wide is None:
            wide = {}
            for dp, dn, fn in os.walk(proj):
                dn[:] = [d for d in dn if d not in ('.git', 'docs', 'node_modules', '_work')]
                for f in fn:
                    if f.lower().endswith(('.png', '.jpg', '.jpeg', '.tga', '.tif', '.tiff', '.exr', '.hdr', '.webp', '.bmp')):
                        wide.setdefault(f.lower(), []).append(os.path.join(dp, f))
        cands = wide.get(base, [])
        best = [c for c in cands if os.path.normcase(os.path.dirname(c)) in used_dirs]
        return (best or cands or [None])[0]

    for im in bpy.data.images:
        if im.source not in ('FILE', 'SEQUENCE', 'TILED') or im.packed_file or im.library:
            continue
        path = bpy.path.abspath(im.filepath, library=im.library)
        if path and os.path.exists(path):
            continue
        base = os.path.basename(path.replace('\\', '/')).lower()
        hit = index.get(base) or (find_wide(base) if base and im.users else None)
        if hit:
            im.filepath = hit
            try:
                im.reload()
            except Exception:
                pass
            fixed.append(base)
        elif im.users:
            missing.append(im.name)
    log('texture nối lại:', len(fixed), fixed[:12])
    if missing:
        log('TEXTURE THIẾU:', len(missing), missing[:20])
        # không tìm thấy ở đâu: thay bằng ảnh một màu trung tính (Cycles vẽ ảnh mất thành màu hồng)
        # ảnh cắm vào ổ nào (Base Color / Normal / Roughness / Alpha...) -> màu thay thế đúng vai trò.
        # Đoán theo tên dễ sai: "ao gia low 2.bmp" là ÁO GIÁP chứ không phải map AO.
        role = {}
        for m in bpy.data.materials:
            if not m.use_nodes or not m.node_tree:
                continue
            for nd in m.node_tree.nodes:
                if nd.type != 'TEX_IMAGE' or not nd.image or nd.image.name not in missing:
                    continue
                for s in nd.outputs:
                    for l in s.links:
                        to = l.to_node
                        sk = l.to_socket.name.lower()
                        if to.type == 'NORMAL_MAP' or sk == 'normal':
                            r = 'normal'
                        elif to.type in ('BUMP', 'DISPLACEMENT') or 'height' in sk or 'displace' in sk:
                            r = 'height'
                        elif sk == 'metallic':
                            r = 'metal'
                        elif 'rough' in sk:
                            r = 'rough'
                        elif sk == 'alpha' or s.name == 'Alpha':
                            r = 'alpha'
                        elif 'emission' in sk:
                            r = 'emit'
                        elif to.type == 'BSDF_PRINCIPLED' and sk == 'base color':
                            met = to.inputs['Metallic']
                            r = 'base_metal' if (not met.is_linked and met.default_value >= 0.5) else 'base'
                        else:
                            continue
                        role.setdefault(nd.image.name, r)
        COL = {'normal': (0.5, 0.5, 1, 1), 'height': (0.5, 0.5, 0.5, 1), 'metal': (0, 0, 0, 1),
               'rough': (0.5, 0.5, 0.5, 1), 'alpha': (1, 1, 1, 1), 'emit': (0, 0, 0, 1),
               'base_metal': (0.8, 0.8, 0.8, 1), 'base': (0.22, 0.2, 0.19, 1)}
        for name in missing:
            im = bpy.data.images[name]
            n = name.lower()
            if name in role:
                col = COL[role[name]]
            elif re.search(r'(^|[_\-. ])(ao|occlusion|ambientocclusion|cavity)([_\-. ]|$)', n) and not re.search(r'ao gia', n):
                col = (1, 1, 1, 1)
            elif re.search(r'normal|nrm|nor\b', n):
                col = (0.5, 0.5, 1, 1)
            elif re.search(r'rough|gloss|reflect|spec|metal|height|disp|bump', n):
                col = (0.45, 0.45, 0.45, 1)
            else:
                col = (0.22, 0.2, 0.19, 1)   # màu / diffuse: kim loại sẫm trung tính
            im.source = 'GENERATED'
            im.generated_width = im.generated_height = 4
            im.generated_color = col
            log('  thay ảnh mất', name, role.get(name, '(theo tên)'), '->', col[:3])


relink_images()
if 'CHECK' in OPT:   # CHECK=1: chỉ kiểm tra texture, không render
    log('XONG kiểm tra')
    os._exit(0)

EXCL = [re.compile(p, re.I) for p in C.get('exclude', [])]
INCL = [re.compile(p, re.I) for p in C.get('include', [])]
INCL_COLL = set(C.get('include_colls', []))
EXCL_COLL = set(C.get('exclude_colls', []))


def colls(o):
    return {c.name for c in o.users_collection}


def unhide_layer(lc):
    lc.exclude = False
    lc.hide_viewport = False
    for ch in lc.children:
        unhide_layer(ch)


# ---------------------------------------------------------------- chọn phần của nhân vật
was_visible = {o.name: (o.visible_get(view_layer=vl) and not o.hide_render) for o in sc.objects}
if INCL or INCL_COLL:   # cần lấy cả phần đang ẩn (vd. người cưỡi trong collection tắt)
    unhide_layer(vl.layer_collection)
    for c in bpy.data.collections:
        c.hide_viewport = False
        c.hide_render = False if c.name in INCL_COLL else c.hide_render
    vl.update()


def wanted(o):
    if o.type in ('CAMERA', 'LIGHT', 'LIGHT_PROBE', 'SPEAKER'):
        return False
    if any(p.search(o.name) for p in EXCL) and not any(p.search(o.name) for p in INCL):
        return False
    cn = colls(o)
    if cn & EXCL_COLL:
        return False
    if any(p.search(o.name) for p in INCL) or (cn & INCL_COLL):
        return True
    return was_visible.get(o.name, False)


chars = [o for o in sc.objects if wanted(o)]
# mặt phẳng nền khổng lồ (sàn 200 m) -> bỏ, nền ảnh luôn đen như ảnh mẫu
mesh_dims = sorted(max(o.dimensions) for o in chars if o.type == 'MESH' and max(o.dimensions) > 0)
med = mesh_dims[len(mesh_dims) // 2] if mesh_dims else 1
chars = [o for o in chars if not (o.type == 'MESH' and max(o.dimensions) > 12 * med and min(o.dimensions) < 1e-3)]


def _wbox(o):
    ps = [o.matrix_world @ Vector(v) for v in o.bound_box]
    return Vector((min(p.x for p in ps), min(p.y for p in ps), min(p.z for p in ps))), \
        Vector((max(p.x for p in ps), max(p.y for p in ps), max(p.z for p in ps)))


# vật lạc ở xa (hạt lấp lánh, mảnh thừa cách nhân vật hàng chục mét) làm khung phình to -> chỉ giữ cụm
# dính liền quanh phần lưới nhiều đỉnh nhất (thân), mở rộng dần theo các hộp bao chạm nhau
geo = [o for o in chars if o.type in ('MESH', 'CURVE', 'SURFACE', 'FONT', 'CURVES')]
if len(geo) > 1 and 'NOCLUSTER' not in OPT:
    boxes = {o.name: _wbox(o) for o in geo}
    seed = max((o for o in geo if o.type == 'MESH'), key=lambda o: len(o.data.vertices), default=geo[0])
    clo, chi = (v.copy() for v in boxes[seed.name])
    core = {seed.name}
    grown = True
    while grown:
        grown = False
        m = (chi - clo) * 0.25
        a, b = clo - m, chi + m
        for o in geo:
            if o.name in core:
                continue
            l, hgt = boxes[o.name]
            if all(l[i] <= b[i] and hgt[i] >= a[i] for i in range(3)):
                core.add(o.name)
                clo = Vector(map(min, clo, l))
                chi = Vector(map(max, chi, hgt))
                grown = True
    lost = [o.name for o in geo if o.name not in core]
    if lost:
        log('bỏ vật lạc ngoài cụm nhân vật:', lost)
        chars = [o for o in chars if o.name not in lost]
keep = {o.name for o in chars}
for o in sc.objects:
    if o.type in ('CAMERA',):
        continue
    if o.type == 'LIGHT':
        o.hide_render = not was_visible.get(o.name, False)   # giữ đèn của file như lúc render mẫu
        continue
    if o.name in keep:
        o.hide_render = False
        o.hide_viewport = False
        try:
            o.hide_set(False)
        except RuntimeError:
            pass
    else:
        o.hide_render = True
# lông particle chải về phía trước (chỉ đẹp khi nhìn chính diện, xoay sang bên thành vệt ngang): tắt khi render xoay
HIDE_HAIR = [re.compile(p, re.I) for p in C.get('hide_hair', [])] + ([re.compile('.')] if OPT.get('NOHAIR') else [])
for o in chars:
    # Hair Dynamics giữ nguyên như file (camera quay quanh nên lông mô phỏng vẫn đúng chỗ); HAIRDYN=0 để tắt
    for m in o.modifiers if OPT.get('HAIRDYN') == '0' else []:
        if m.type == 'PARTICLE_SYSTEM' and m.particle_system.settings.type == 'HAIR' and m.particle_system.use_hair_dynamics:
            m.particle_system.use_hair_dynamics = False
            log('tắt Hair Dynamics', o.name, m.particle_system.settings.name)
    if HIDE_HAIR and any(p.search(o.name) for p in HIDE_HAIR):
        for m in o.modifiers:
            if m.type == 'PARTICLE_SYSTEM' and m.particle_system.settings.type == 'HAIR':
                m.show_render = False
                log('tắt lông particle', o.name, m.particle_system.settings.name)
# file rig (vd. Nheil bản thường 2): tư thế nghỉ, bỏ tư thế đang lưu
for o in sc.objects:
    if o.type == 'ARMATURE' and C.get('rest_pose'):
        o.data.pose_position = 'REST'
vl.update()
log('phần nhân vật:', len(chars))

# ---------------------------------------------------------------- hộp bao (lưới đã tính modifier)
dg = bpy.context.evaluated_depsgraph_get()
import numpy as np
arrs = []   # toạ độ thế giới (N,3) của từng phần
for o in chars:
    if o.type not in ('MESH', 'CURVE', 'SURFACE', 'FONT', 'CURVES'):
        continue
    ev = o.evaluated_get(dg)
    mw = np.array(ev.matrix_world, dtype=np.float64)
    # lưới: lấy đỉnh thật (hộp cục bộ của vật bị xoay nghiêng -> hộp thế giới phình gấp đôi, vd. cánh Thalia)
    if o.type == 'MESH' and len(ev.data.vertices):
        co = np.empty(len(ev.data.vertices) * 3, dtype=np.float32)
        ev.data.vertices.foreach_get('co', co)
        co = co.reshape(-1, 3).astype(np.float64)
    else:
        co = np.array([tuple(v) for v in ev.bound_box], dtype=np.float64)
    arrs.append(co @ mw[:3, :3].T + mw[:3, 3])
allp = np.concatenate(arrs)
mn, mx = allp.min(0), allp.max(0)
lo, hi = Vector(mn.tolist()), Vector(mx.tolist())
cx, cy = (lo.x + hi.x) / 2, (lo.y + hi.y) / 2
h = hi.z - lo.z
# bán kính lớn nhất quanh trục đứng (để xoay vòng không bị cắt ngang)
r = float(np.sqrt((allp[:, 0] - cx) ** 2 + (allp[:, 1] - cy) ** 2).max())
del allp, arrs
log('hộp bao', [round(x, 2) for x in lo], [round(x, 2) for x in hi], 'r', round(r, 2))

if not W or not H:   # người cưỡi thú / cánh dang rộng -> khung ngang; người đứng -> khung dọc 3:4
    asp = min(1.4, max(0.75, 2 * r * 1.02 / h))
    W = int(round(math.sqrt(PIX * asp) / 8) * 8)
    H = int(round(math.sqrt(PIX / asp) / 8) * 8)
log('khung', W, 'x', H)
if 'DRY' in OPT:   # DRY=1: chỉ chọn phần nhân vật + tính khung, không render
    log('XONG thử khung')
    os._exit(0)

# ---------------------------------------------------------------- camera chính diện (nhân vật nhìn về -Y)
# KHÔNG xoay nhân vật: vải mô phỏng (Cloth), lông có Hair Dynamics, ràng buộc... lưu theo toạ độ thế giới nên
# đứng yên khi thân xoay -> quần áo tách khỏi người. Thay vào đó CAMERA + ĐÈN + HDRI cùng quay quanh trục đứng
# của nhân vật: ánh sáng ở mọi góc vẫn y như ảnh chính diện, nhân vật giữ nguyên như trong file.
cam_d = bpy.data.cameras.new('TT_CAM')
cam_d.lens = float(C.get('lens', 70))
cam_d.sensor_fit = 'VERTICAL'
cam = bpy.data.objects.new('TT_CAM', cam_d)
sc.collection.objects.link(cam)
vfov = 2 * math.atan(cam_d.sensor_height / 2 / cam_d.lens)
hfov = 2 * math.atan(math.tan(vfov / 2) * W / H)
margin = float(C.get('margin', 1.06))
dist = max((h / 2) * margin / math.tan(vfov / 2), r * margin / math.tan(hfov / 2)) + r
aim_z = lo.z + h * 0.5
cam_d.clip_start = max(0.01, dist / 200)
cam_d.clip_end = dist * 10
sc.camera = cam
CAM0 = Matrix.Translation((cx, cy - dist, aim_z)) @ Euler((math.radians(90), 0, 0)).to_matrix().to_4x4()

# đèn của file (đang bật khi render mẫu) + vật phát sáng làm đèn studio (mặt phẳng emission ngoài nhân vật)
movers = [o for o in sc.objects if o.type == 'LIGHT' and not o.hide_render]
M0 = {o.name: o.matrix_world.copy() for o in movers}
log('đèn quay theo camera:', [o.name for o in movers])

# World: chèn Vector Rotate (trục Z) ngay sau toạ độ hướng nhìn -> HDRI / bầu trời quay cùng camera
wrot = []
wd = sc.world
if wd and wd.use_nodes and wd.node_tree:
    nt = wd.node_tree
    def _vr():
        v = nt.nodes.new('ShaderNodeVectorRotate')
        v.rotation_type = 'Z_AXIS'
        wrot.append(v)
        return v
    for l in list(nt.links):
        if l.from_node.type == 'TEX_COORD' and l.from_socket.name in ('Generated', 'Object', 'Normal'):
            src, dst = l.from_socket, l.to_socket
            nt.links.remove(l)
            v = _vr()
            nt.links.new(src, v.inputs['Vector'])
            nt.links.new(v.outputs['Vector'], dst)
    for nd in list(nt.nodes):
        if nd.type in ('TEX_ENVIRONMENT', 'TEX_SKY') and not nd.inputs['Vector'].is_linked:
            tc = nt.nodes.new('ShaderNodeTexCoord')
            v = _vr()
            nt.links.new(tc.outputs['Generated'], v.inputs['Vector'])
            nt.links.new(v.outputs['Vector'], nd.inputs['Vector'])
log('World quay:', len(wrot), 'chỗ')


def orbit(phi):
    """camera, đèn, World quay góc phi quanh trục đứng qua tâm nhân vật"""
    Rz = Matrix.Translation((cx, cy, 0)) @ Matrix.Rotation(phi, 4, 'Z') @ Matrix.Translation((-cx, -cy, 0))
    cam.matrix_world = Rz @ CAM0
    for o in movers:
        o.matrix_world = Rz @ M0[o.name]
    for v in wrot:   # nhìn theo hướng d sau khi quay = hướng Rz(-phi)·d của HDRI gốc
        v.inputs['Angle'].default_value = -phi


# ---------------------------------------------------------------- render
R = sc.render
try:
    R.engine = 'CYCLES'
except TypeError:
    pass
sc.cycles.device = 'CPU'
if OPT.get('GPU') == '1':   # card đồ hoạ (OptiX > CUDA), CPU vẫn để dành cho máy; lỗi thì quay về CPU
    try:
        cp = bpy.context.preferences.addons['cycles'].preferences
        for kind in ('OPTIX', 'CUDA'):
            try:
                cp.compute_device_type = kind
            except TypeError:
                continue
            cp.get_devices()
            gpus = [d for d in cp.devices if d.type == kind]
            if gpus:
                for d in cp.devices:
                    d.use = d.type == kind
                sc.cycles.device = 'GPU'
                log('render bằng GPU', kind, [d.name for d in gpus])
                break
    except Exception as e:
        log('không bật được GPU, dùng CPU:', e)
sc.cycles.samples = SPP
sc.cycles.use_adaptive_sampling = True
sc.cycles.adaptive_threshold = 0.02
sc.cycles.use_denoising = True
try:
    sc.cycles.denoiser = 'OPENIMAGEDENOISE'
except TypeError:
    pass
R.threads_mode = 'FIXED'
R.threads = int(OPT.get('THREADS', 10))
R.resolution_x, R.resolution_y, R.resolution_percentage = W, H, 100
R.film_transparent = True
R.image_settings.file_format = 'PNG'
R.image_settings.color_mode = 'RGBA'
R.image_settings.color_depth = '8'
R.use_persistent_data = True     # giữ BVH / ảnh giữa các góc quay -> nhanh hơn nhiều
sc.render.use_motion_blur = False

angles = ONLY if ONLY is not None else range(N)
import time
for i in angles:
    # góc i: xem nhân vật như khi nó quay +i/N vòng (cùng chiều với bản cũ) = camera quay -i/N vòng
    orbit(-2 * math.pi * i / N)
    R.filepath = os.path.join(OUT, f'f_{i:02d}.png')
    t = time.time()
    bpy.ops.render.render(write_still=True)
    log(f'góc {i}/{N}', round(time.time() - t, 1), 's')
json.dump({'n': N, 'w': W, 'h': H, 'spp': SPP, 'lens': cam_d.lens, 'dist': dist, 'height': h, 'r': r},
          open(os.path.join(OUT, 'meta.json'), 'w'))
log('XONG', OUT)
