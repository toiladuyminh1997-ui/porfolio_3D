"""(Bản v42 — trình xem GLB thời gian thực, nay đã thay bằng ảnh xoay render sẵn: render_turntable.py + pack_turntable.py.
GLB vẫn giữ trong src/models/chars/ vì bản lưu docs/v42 dùng.)

Xuất một nhân vật (file .blend thường, KHÔNG phải file rig) thành GLB thật nhẹ cho trang "Thiết kế nhân vật".

    blender -b --factory-startup <nguồn.blend> -P export_char.py -- <key>

Cấu hình từng nhân vật trong tools/chars/characters.json (nguồn, đối tượng thêm/bỏ, ngân sách tam giác).
Các bước:
  1. lấy các lưới đang hiện khi render (+ "include", - "exclude"), bỏ mặt phẳng nền, giác mạc kính
  2. áp modifier (subdivision tối đa 1 cấp), giảm lưới (Decimate) cho vừa ngân sách tam giác
  3. thay mỗi vật liệu bằng Principled đơn giản: ảnh màu (+ alpha) và ảnh normal thu nhỏ,
     độ nhám / kim loại = hằng số trung bình (vật liệu thủ tục: vàng, bạc, kính... đoán theo tên)
  4. xuất GLB: lưới nén Draco, ảnh WebP -> web/src/models/chars/<key>.glb
"""
import bpy, bmesh, json, os, re, sys, ctypes, math
import numpy as np

try:   # máy người dùng: chạy ở mức ưu tiên thấp để không làm đơ máy
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x40)
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.dirname(os.path.dirname(HERE))
KEY = sys.argv[sys.argv.index('--') + 1]
CFG = json.load(open(os.path.join(HERE, 'characters.json'), encoding='utf8'))
C = next(c for c in CFG['characters'] if c['key'] == KEY)
OUT = os.path.join(WEB, 'src', 'models', 'chars', KEY + '.glb')
os.makedirs(os.path.dirname(OUT), exist_ok=True)

BUDGET = C.get('tris', 90000)      # tổng tam giác sau khi giảm
TEX = C.get('tex', 1024)           # cạnh ảnh lớn nhất
NTEX = C.get('ntex', 512)          # cạnh ảnh normal lớn nhất
# (không loại theo tên 'Plane': mặt của Modir / Odin là 'Plane.001'; mặt phẳng nền khổng lồ bị lọc theo kích thước bên dưới)
EXCL = [re.compile(p, re.I) for p in C.get('exclude', []) + [r'^thuytinh']]
INCL = [re.compile(p, re.I) for p in C.get('include', [])]
INCL_COLL = set(C.get('include_colls', []))
EXCL_COLL = set(C.get('exclude_colls', []))
log = lambda *a: print('[char]', *a, flush=True)

sc = bpy.context.scene
vl = bpy.context.view_layer
sc.frame_set(C.get('frame', sc.frame_start))


def coll_names(o):
    out = set()
    for c in o.users_collection:
        out.add(c.name)
    return out


def wanted(o):
    if o.type not in ('MESH', 'CURVE', 'SURFACE', 'META', 'FONT'):
        return False
    if any(p.search(o.name) for p in EXCL) and not any(p.search(o.name) for p in INCL):
        return False
    cn = coll_names(o)
    if cn & EXCL_COLL:
        return False
    if any(p.search(o.name) for p in INCL) or (cn & INCL_COLL):
        return True
    return o.visible_get(view_layer=vl) and not o.hide_render


# ---------------------------------------------------------------- hiện mọi collection để lấy được đối tượng ẩn
def unhide_layer(lc):
    lc.exclude = False
    lc.hide_viewport = False
    for ch in lc.children:
        unhide_layer(ch)


picked = [o for o in sc.objects if wanted(o)]
if INCL or INCL_COLL:
    unhide_layer(vl.layer_collection)
    for c in bpy.data.collections:
        c.hide_viewport = False
for o in picked:
    o.hide_viewport = False
    o.hide_set(False)
vl.update()

# bỏ mặt phẳng nền khổng lồ: cạnh lớn hơn 6 lần chiều cao trung vị của các phần
dims = sorted(max(o.dimensions) for o in picked)
med = dims[len(dims) // 2] if dims else 1
picked = [o for o in picked if not (max(o.dimensions) > 12 * med and min(o.dimensions) < 1e-3)]
log('đối tượng:', len(picked))

# subdivision: tối đa 1 cấp (bản web), multires về 0
for o in picked:
    for m in o.modifiers:
        if m.type == 'SUBSURF':
            m.levels = min(m.render_levels, C.get('subsurf', 1))
        elif m.type == 'MULTIRES':
            m.levels = 0
        elif m.type == 'PARTICLE_SYSTEM':
            pass
        if not m.show_render:
            m.show_viewport = False
vl.update()
dg = bpy.context.evaluated_depsgraph_get()

# ---------------------------------------------------------------- lưới mới (đã áp modifier, toạ độ thế giới)
new_objs = []
coll = bpy.data.collections.new('WEB_EXPORT')
sc.collection.children.link(coll)
for o in picked:
    ev = o.evaluated_get(dg)
    try:
        me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=False, depsgraph=dg)
    except Exception as e:
        log('bỏ qua', o.name, e)
        continue
    if not me or not len(me.polygons):
        continue
    me.transform(o.matrix_world)
    # giữ đúng các vật liệu theo slot
    me.materials.clear()
    for s in o.material_slots:
        me.materials.append(s.material)
    no = bpy.data.objects.new('W_' + o.name, me)
    coll.objects.link(no)
    new_objs.append(no)

# tỉa bớt sợi (râu / lông làm bằng hàng nghìn ống nhỏ: Decimate không giảm được) -> giữ ngẫu nhiên một phần
import random
for o in new_objs:
    keep = next((v for pat, v in C.get('thin', {}).items() if re.search(pat, o.name, re.I)), None)
    if keep is None:
        continue
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.faces.ensure_lookup_table()
    seen, drop = set(), []
    rnd = random.Random(7)
    for f in bm.faces:
        if f.index in seen:
            continue
        isl, st = [], [f]
        seen.add(f.index)
        while st:
            g = st.pop()
            isl.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen:
                        seen.add(h.index)
                        st.append(h)
        if rnd.random() > keep:
            drop.extend(isl)
    n0 = len(bm.faces)
    bmesh.ops.delete(bm, geom=drop, context='FACES')
    bm.to_mesh(o.data)
    bm.free()
    log('tỉa', o.name, n0, '->', len(o.data.polygons))


# đếm tam giác, chia ngân sách
def tri_count(me):
    return sum(len(p.vertices) - 2 for p in me.polygons)


counts = {o.name: tri_count(o.data) for o in new_objs}
total = sum(counts.values())
log('tam giác gốc:', total)
caps = C.get('caps', {})
if total > BUDGET:
    # mỗi phần giữ tối thiểu ~600 tam giác; phần thừa chia theo tỉ lệ
    floor = 600
    lo, hi = 0.0, 1.0
    for _ in range(40):
        r = (lo + hi) / 2
        s = sum(min(c, max(floor, c * r)) for c in counts.values())
        lo, hi = (r, hi) if s < BUDGET else (lo, r)
    r = lo
    for o in new_objs:
        c = counts[o.name]
        target = min(c, max(floor, c * r))
        for pat, cap in caps.items():
            if re.search(pat, o.name, re.I):
                target = min(target, cap)
        if target < c * 0.97:
            m = o.modifiers.new('dec', 'DECIMATE')
            m.ratio = target / c
            m.use_collapse_triangulate = True
    dg = bpy.context.evaluated_depsgraph_get()
    for o in new_objs:
        if o.modifiers:
            ev = o.evaluated_get(dg)
            me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=False, depsgraph=dg)
            old = o.data
            o.modifiers.clear()
            o.data = me
            bpy.data.meshes.remove(old)
log('tam giác sau giảm:', sum(tri_count(o.data) for o in new_objs))

# làm mượt bóng (giữ cạnh sắc nếu có custom normal)
for o in new_objs:
    for p in o.data.polygons:
        p.use_smooth = True

# ---------------------------------------------------------------- vật liệu
def upstream_image(sock, depth=0):
    """Ảnh đầu tiên phía trước một ổ cắm (đi ngược qua mix/hue/ramp/group...)."""
    if depth > 12 or not sock.is_linked:
        return None
    n = sock.links[0].from_node
    if n.type == 'TEX_IMAGE' and n.image:
        return n
    if n.type == 'GROUP' and n.node_tree:
        return None
    for i in n.inputs:
        if i.is_linked and i.type in ('RGBA', 'VALUE', 'VECTOR') and i.name not in ('Vector', 'Fac') or (i.is_linked and n.type == 'NORMAL_MAP'):
            r = upstream_image(i, depth + 1)
            if r:
                return r
    return None


def find_principled(mat):
    nt = mat.node_tree
    if not nt:
        return None
    out = next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output), None) or \
        next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'), None)
    if out and out.inputs['Surface'].is_linked:
        stack = [out.inputs['Surface'].links[0].from_node]
        seen = set()
        while stack:
            n = stack.pop(0)
            if n.name in seen:
                continue
            seen.add(n.name)
            if n.type == 'BSDF_PRINCIPLED':
                return n
            for i in n.inputs:
                if i.is_linked:
                    stack.append(i.links[0].from_node)
    return next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)


def img_array(img, size):
    """Ảnh -> mảng numpy (h, w, 4) đã thu nhỏ để cạnh lớn nhất <= size."""
    w, h = img.size
    if not w or not h:
        return None
    k = min(1.0, size / max(w, h))
    tw, th = max(4, round(w * k)), max(4, round(h * k))
    cp = img.copy()
    try:
        if (tw, th) != (w, h):
            cp.scale(tw, th)
        a = np.empty(tw * th * 4, np.float32)
        cp.pixels.foreach_get(a)
    finally:
        bpy.data.images.remove(cp)
    img.buffers_free()
    return a.reshape(th, tw, 4)


def new_image(name, arr, non_color=False, alpha=True):
    # is_data đặt Non-Color ngay khi tạo: đổi colorspace SAU khi gán điểm ảnh làm Blender dựng lại ảnh
    # "generated" -> ảnh đen (normal map đen = bóng gãy từng tam giác trên web)
    h, w = arr.shape[:2]
    im = bpy.data.images.new(name, w, h, alpha=bool(alpha), is_data=bool(non_color))
    im.pixels.foreach_set(np.ascontiguousarray(arr, np.float32).ravel())
    im.pack()
    return im


PRESETS = [   # vật liệu thủ tục (không có ảnh) -> giá trị gần đúng theo tên
    (r'gold|vàng|vang', dict(base=(1.0, 0.76, 0.33, 1), metal=1, rough=0.25)),
    (r'silver|bạc|chrome|metal|kim loai', dict(base=(0.9, 0.9, 0.92, 1), metal=1, rough=0.2)),
    (r'diamond|crystal|glass|kinh|kính|ngoc|ngọc|nacre|pearl', dict(base=(0.92, 0.95, 1.0, 0.55), metal=0.1, rough=0.05, blend=True)),
    (r'long.?mi|eyelash|lash|rau|beard', dict(base=(0.05, 0.04, 0.035, 1), metal=0, rough=0.6)),
]

done = {}
sizes = C.get('tex_by_mat', {})


def obj_area_share():
    """Diện tích bề mặt của từng vật liệu (để chọn cỡ ảnh: phần lớn 1024, phần nhỏ 512/256)."""
    area = {}
    for o in new_objs:
        me = o.data
        for p in me.polygons:
            m = me.materials[p.material_index] if p.material_index < len(me.materials) else None
            if m:
                area[m.name] = area.get(m.name, 0) + p.area
    tot = sum(area.values()) or 1
    return {k: v / tot for k, v in area.items()}


share = obj_area_share()


def tex_size(mname, base):
    for pat, s in sizes.items():
        if re.search(pat, mname, re.I):
            return s
    a = share.get(mname, 0)
    # vật liệu phủ phần lớn nhân vật (thân, áo choàng): nét hơn một chút
    s = int(base * 1.5) if a > 0.3 else base if a > 0.12 else base // 2 if a > 0.02 else base // 4
    return max(128, s)


def avg_color(img):
    a = img_array(img, 32)
    if a is None:
        return None
    m = a[..., 3] > 0.5
    rgb = a[..., :3][m].mean(0) if m.any() else a[..., :3].reshape(-1, 3).mean(0)
    return [float(rgb[0]), float(rgb[1]), float(rgb[2]), 1.0]


def convert(mat, has_uv=True):
    key = (mat.name, has_uv)
    if key in done:
        return done[key]
    p = find_principled(mat) if mat.use_nodes else None
    base_c = list(p.inputs['Base Color'].default_value) if p else list(mat.diffuse_color)
    metal = p.inputs['Metallic'].default_value if p else 0.0
    rough = p.inputs['Roughness'].default_value if p else 0.5
    alpha_c = p.inputs['Alpha'].default_value if p else 1.0
    b_img = upstream_image(p.inputs['Base Color']) if p else None
    a_img = upstream_image(p.inputs['Alpha']) if p else None
    n_img = None
    if p and p.inputs['Normal'].is_linked:
        nn = p.inputs['Normal'].links[0].from_node
        if nn.type == 'NORMAL_MAP':
            n_img = upstream_image(nn.inputs['Color'])
    r_img = upstream_image(p.inputs['Roughness']) if p else None
    m_img = upstream_image(p.inputs['Metallic']) if p else None
    if b_img and (not b_img.image or not b_img.image.size[0] or not b_img.image.size[1]):
        b_img = None
    if b_img and not has_uv:   # không có UV: ảnh vô nghĩa -> màu trung bình
        c = avg_color(b_img.image)
        b_img = None
        if c:
            base_c = c
        n_img = None
    preset = None
    if not b_img:
        for pat, pr in PRESETS:
            if re.search(pat, mat.name, re.I):
                preset = pr
                break
    blend = False
    nm = bpy.data.materials.new('M_' + mat.name + ('' if has_uv else '_nouv'))
    nm.use_nodes = True
    nt = nm.node_tree
    bs = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    ts = tex_size(mat.name, TEX)
    if b_img:
        arr = img_array(b_img.image, ts)
        if arr is None:
            arr = np.ones((4, 4, 4), np.float32)
        if b_img.image.colorspace_settings.name not in ('sRGB',) and b_img.image.is_float:
            arr[..., :3] = np.where(arr[..., :3] <= 0.0031308, arr[..., :3] * 12.92, 1.055 * np.power(np.clip(arr[..., :3], 0, None), 1 / 2.4) - 0.055)
        has_a = False
        if a_img and a_img.image:
            if a_img.image == b_img.image:
                has_a = bool(arr[..., 3].min() < 0.98)
            else:
                aa = img_array(a_img.image, ts)
                if aa is not None:
                    if aa.shape[:2] != arr.shape[:2]:   # khác cỡ: lấy mẫu gần nhất
                        yy = (np.arange(arr.shape[0]) * aa.shape[0] / arr.shape[0]).astype(int)
                        xx = (np.arange(arr.shape[1]) * aa.shape[1] / arr.shape[1]).astype(int)
                        aa = aa[yy][:, xx]
                    arr[..., 3] = aa[..., 0]
                    has_a = bool(arr[..., 3].min() < 0.98)
        elif alpha_c < 0.99:
            arr[..., 3] *= alpha_c
            has_a = True
        if not has_a:
            arr[..., 3] = 1.0
        im = new_image('T_' + mat.name, arr, alpha=has_a)
        tn = nt.nodes.new('ShaderNodeTexImage')
        tn.image = im
        nt.links.new(tn.outputs['Color'], bs.inputs['Base Color'])
        if has_a:
            nt.links.new(tn.outputs['Alpha'], bs.inputs['Alpha'])
            blend = True
    elif preset:
        bs.inputs['Base Color'].default_value = preset['base']
        metal, rough = preset['metal'], preset['rough']
        if preset['base'][3] < 1:
            bs.inputs['Alpha'].default_value = preset['base'][3]
            blend = True
    else:
        bs.inputs['Base Color'].default_value = base_c
        if alpha_c < 0.99:
            bs.inputs['Alpha'].default_value = alpha_c
            blend = True
    # độ nhám / kim loại: trung bình của ảnh (đỡ thêm 1 ảnh cho mỗi vật liệu)
    if r_img and r_img.image:
        a = img_array(r_img.image, 64)
        if a is not None:
            rough = float(a[..., 0].mean())
    if m_img and m_img.image:
        a = img_array(m_img.image, 64)
        if a is not None:
            metal = float(a[..., 0].mean())
    bs.inputs['Metallic'].default_value = min(1, max(0, metal))
    bs.inputs['Roughness'].default_value = min(1, max(0.04, rough))
    if n_img and n_img.image and not C.get('no_normal'):
        arr = img_array(n_img.image, min(NTEX, ts))
        if arr is not None:
            arr[..., 3] = 1
            im = new_image('N_' + mat.name, arr, non_color=True, alpha=False)
            tn = nt.nodes.new('ShaderNodeTexImage')
            tn.image = im
            nmap = nt.nodes.new('ShaderNodeNormalMap')
            nt.links.new(tn.outputs['Color'], nmap.inputs['Color'])
            nt.links.new(nmap.outputs['Normal'], bs.inputs['Normal'])
    nm.surface_render_method = 'BLENDED' if blend else 'DITHERED'
    try:
        nm.blend_method = 'BLEND' if blend else 'OPAQUE'
    except Exception:
        pass
    nm.use_backface_culling = False
    done[key] = nm
    log('vật liệu', mat.name, '->', 'ảnh' if b_img else ('preset' if preset else 'màu'), ts, 'N' if n_img else '', 'alpha' if blend else '')
    return nm


for o in new_objs:
    me = o.data
    uv = len(me.uv_layers) > 0
    for i, m in enumerate(me.materials):
        if m:
            me.materials[i] = convert(m, uv)
        else:
            me.materials[i] = None

# ---------------------------------------------------------------- xuất
bpy.ops.object.select_all(action='DESELECT')
for o in new_objs:
    o.select_set(True)
vl.objects.active = new_objs[0]
kw = dict(filepath=OUT, export_format='GLB', use_selection=True, export_apply=False,
          export_yup=True, export_texcoords=True, export_normals=True, export_tangents=False,
          export_materials='EXPORT', export_image_format='WEBP', export_image_quality=C.get('quality', 78),
          export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=7,
          export_draco_position_quantization=14, export_draco_normal_quantization=8,
          export_draco_texcoord_quantization=12, export_draco_color_quantization=8,
          export_animations=False, export_skins=False, export_morph=False, export_cameras=False,
          export_lights=False, export_extras=False)
try:
    bpy.ops.export_scene.gltf(**kw)
except TypeError as e:   # tên tham số khác giữa các bản Blender
    log('thử lại không có tham số lạ', e)
    for k in ('export_image_quality', 'export_draco_color_quantization', 'export_tangents'):
        kw.pop(k, None)
    bpy.ops.export_scene.gltf(**kw)
log('XONG', OUT, round(os.path.getsize(OUT) / 1e6, 2), 'MB')
