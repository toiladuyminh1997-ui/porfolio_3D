"""Lợn đầu trang (E:\\Profolio 3D\\lợn đầu trang\\lợn đầu trang.blend) -> src/models/lon-dau-trang(.glb|-m.glb) cho phần đầu trang.
Thay hình con lợn trên web, chuyển động (hero-boar.js) giữ nguyên.

  blender -b --factory-startup -P web/tools/blender_lon_dau_trang.py                  # bản máy tính
  set LIGHT=1 & blender -b --factory-startup -P web/tools/blender_lon_dau_trang.py    # bản điện thoại (-m)

- Thân lợn: mesh đã pose (áp armature), màu lông chỉnh như trong file blend (AO, giảm bão hoà, tăng tương phản)
  được "nướng" thẳng vào texture vì glTF không giữ các node chỉnh màu.
- Lá + dây leo (LA_ref, tách từ mesh ref) -> boar_branches (trôi lững lờ trong shader), giảm lưới.
- Xoay sẵn để góc máy đầu trang (ry = -1.25 trong hero-boar.js) nhìn đúng mặt trước như tranh.
- In ra các hằng số cổ / trục đầu / tâm xoay / vùng mờ chân để dán vào hero-boar.js (dòng HERO_CONST).
"""
import bpy, os, math, json
import numpy as np
from mathutils import Vector, Matrix

try:
    import ctypes; ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x40)
except Exception:
    pass

ROOT = r'E:\Profolio 3D\web'
SRC = r'E:\Profolio 3D\lợn đầu trang\lợn đầu trang.blend'
LIGHT = bool(os.environ.get('LIGHT'))
# mỗi lần file blend đổi hình dáng -> đặt tên mới (build.py MODEL), để bản cũ trong docs/vNN giữ mô hình + HERO_CONST của nó
NAME = os.environ.get('NAME', 'lon-dau-trang-4')
OUT = os.path.join(ROOT, 'src', 'models', NAME + ('-m' if LIGHT else '') + '.glb')
TEX = 1024 if LIGHT else 2048
LEAF_FACES = 40000 if LIGHT else 90000
BODY_H = float(os.environ.get('BODY_H', '1.3'))   # chiều cao thân lợn sau chuẩn hoá (three.js). 1.6 (v52-v54) to quá so với khung hình
FACE_RY = 1.943       # xoay sẵn quanh trục đứng: tối ưu cho mọi góc máy theo cuộn (đầu trang nhìn chéo ~40°, không góc nào nghiêng 90°)


def saved_pose(path, rig_name):
    """Tư thế ĐÃ LƯU trong file (đúng như người dùng thấy khi bấm Save).
    Mở file bình thường thì Blender chạy action POSE_ref_lon_dau_trang (keyframe frame 1 của bản dựng đầu tiên)
    và ghi đè mọi xương người dùng chỉnh tay mà chưa đặt keyframe -> phải đọc tư thế bằng append (chưa chạy animation)."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.objects = [rig_name]
    r = dst.objects[0]
    return {pb.name: (pb.rotation_mode, tuple(pb.rotation_quaternion), tuple(pb.rotation_euler),
                      tuple(pb.location), tuple(pb.scale)) for pb in r.pose.bones}


POSE = saved_pose(SRC, 'RIG_LON')
bpy.ops.wm.open_mainfile(filepath=SRC)
body = bpy.data.objects['LON_body']
rig = bpy.data.objects['RIG_LON']
leaf = bpy.data.objects['LA_ref']
if rig.animation_data and rig.animation_data.action:
    print('bỏ action', rig.animation_data.action.name, '-> dùng tư thế đã lưu trong file')
    rig.animation_data.action = None
changed = 0
for pb in rig.pose.bones:
    mode, q, e, loc, sc = POSE[pb.name]
    if max(abs(a - b) for a, b in zip(q, pb.rotation_quaternion)) > 1e-4 or max(abs(a - b) for a, b in zip(loc, pb.location)) > 1e-4:
        changed += 1
    pb.rotation_mode = mode; pb.rotation_quaternion = q; pb.rotation_euler = e; pb.location = loc; pb.scale = sc
print('xương khác với action cũ (giữ theo file):', changed)
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()

# ---- 1. mesh thân đã pose (toạ độ thế giới)
eb = body.evaluated_get(dg)
me_body = bpy.data.meshes.new_from_object(eb, preserve_all_data_layers=True, depsgraph=dg)
me_body.transform(body.matrix_world)
me_body.validate()

# trọng số đầu theo skin thật (xương head + jaw + 2 tai, thêm một phần cổ) -> màu đỉnh HEADW (COLOR_0) cho shader cử động đầu.
# Trước đây shader tự ước lượng vùng đầu dọc trục cổ: nhãn cầu quay hết theo đầu nhưng da quanh hốc mắt, tai chỉ quay một phần
# -> con ngươi trượt khỏi hốc mắt, tai méo.
HEAD_GROUPS = {'head': 1.0, 'jaw': 1.0, 'ear.L': 1.0, 'ear.R': 1.0, 'neck': 0.35}
gi = {g.index: g.name for g in body.vertex_groups}
hw = np.zeros(len(me_body.vertices), np.float32)
for v in me_body.vertices:
    tot = sum(g.weight for g in v.groups if g.group in gi)
    if tot > 0:
        hw[v.index] = sum(g.weight * HEAD_GROUPS.get(gi[g.group], 0.0) for g in v.groups if g.group in gi) / tot
for a_ in list(me_body.color_attributes):
    me_body.color_attributes.remove(a_)
ca = me_body.color_attributes.new('HEADW', 'FLOAT_COLOR', 'POINT')
ca.data.foreach_set('color', np.stack([hw, hw, hw, np.ones_like(hw)], 1).ravel())
me_body.color_attributes.active_color = ca
print('HEADW: đỉnh đầu (>0.99)', int((hw > 0.99).sum()), '/', len(hw), ' vùng chuyển', int(((hw > 0.01) & (hw < 0.99)).sum()))
me_leaf = leaf.data.copy()
me_leaf.transform(leaf.matrix_world)

# ---- 2. phép biến đổi chuẩn hoá: tâm khung thân -> gốc, xoay mặt trước, cao BODY_H
vs = np.empty(len(me_body.vertices) * 3); me_body.vertices.foreach_get('co', vs); vs = vs.reshape(-1, 3)
lo, hi = vs.min(0), vs.max(0)
center = Vector((lo + hi) / 2)
s = BODY_H / (hi[2] - lo[2])
T = Matrix.Scale(s, 4) @ Matrix.Rotation(FACE_RY, 4, 'Z') @ Matrix.Translation(-center)
me_body.transform(T); me_leaf.transform(T)


def three(v):          # Blender (z lên) -> three.js / glTF (y lên)
    v = T @ Vector(v)
    return [round(v.x, 4), round(v.z, 4), round(-v.y, 4)]


def three_dir(d):
    d = (T.to_3x3() @ Vector(d)).normalized()
    return [round(d.x, 4), round(d.z, 4), round(-d.y, 4)]


# ---- 3. hằng số cho shader cử động đầu (từ xương đã pose)
P = rig.pose.bones; M = rig.matrix_world
neck0 = M @ P['neck'].head
h0, h1 = M @ P['head'].head, M @ P['head'].tail
headc = (h0 + h1) / 2
axis = (headc - neck0); L = axis.length; axis.normalize()
fwd = (h1 - h0).normalized()                                   # hướng mõm
up = (M.to_3x3() @ P['head'].matrix.to_3x3() @ Vector((0, 0, 1))).normalized()   # đỉnh đầu
up = (up - fwd * up.dot(fwd)).normalized()
side = fwd.cross(up)
bvs = np.empty(len(me_body.vertices) * 3); me_body.vertices.foreach_get('co', bvs); bvs = bvs.reshape(-1, 3)
lvs = np.empty(len(me_leaf.vertices) * 3); me_leaf.vertices.foreach_get('co', lvs); lvs = lvs.reshape(-1, 3)
cent = bvs.mean(0)
ymin = float(min(bvs[:, 2].min(), lvs[:, 2].min()))
const = {
    'NECK': three(neck0 + axis * (0.35 * L)),          # tâm xoay đầu
    'NECK0': three(neck0),                              # gốc cổ (đo trọng số)
    'AXIS': three_dir(axis),                            # gốc cổ -> giữa đầu
    'SPAN': [round(0.22 * L * s, 4), round(0.62 * L * s, 4)],   # trọng số đầu từ 0 -> 1 dọc AXIS
    'FWD': three_dir(fwd), 'UP': three_dir(up), 'SIDE': three_dir(side),
    'PIVOT': [round(float(cent[0]), 4), round(float(cent[2]), 4), round(float(-cent[1]), 4)],
    'FADE': [round(ymin, 4), round(ymin + 0.3, 4)],
}
print('HERO_CONST', json.dumps(const))

if not LIGHT:   # ghi hằng số vào hero-boar.js
    JS = os.path.join(ROOT, 'src', 'assets', 'hero-boar.js')
    js = open(JS, encoding='utf-8').read()
    v3 = lambda k: 'new THREE.Vector3({}, {}, {})'.format(*const[k])
    F, U, Sd = const['FWD'], const['UP'], const['SIDE']
    rows = [
        '// HERO_CONST_BEGIN (tools/blender_lon_dau_trang.py tự ghi lại đoạn này)',
        f"const NECK = {v3('NECK')};",
        f"const NECK0 = {v3('NECK0')};",
        f"const AXIS = {v3('AXIS')};",
        f"const SPAN = new THREE.Vector2({const['SPAN'][0]}, {const['SPAN'][1]});",
        'const HEAD_BASIS = new THREE.Matrix3().set(   // cột = FWD, UP, SIDE',
        f'  {F[0]}, {U[0]}, {Sd[0]},',
        f'  {F[1]}, {U[1]}, {Sd[1]},',
        f'  {F[2]}, {U[2]}, {Sd[2]});',
        f"const FADE = new THREE.Vector2({const['FADE'][0]}, {const['FADE'][1]});   // mờ dần phần thấp nhất (ngọn dây leo)",
        '// Tâm quay = trọng tâm thân lợn (không lấy tâm khung bao, vì lá và dây leo trải rộng quanh)',
        f"const PIVOT = {v3('PIVOT')};",
        '// HERO_CONST_END']
    NL = chr(10)
    block = NL.join(rows) + NL
    a0 = js.index('// HERO_CONST_BEGIN'); a1 = js.index('// HERO_CONST_END'); a1 = js.index(NL, a1) + 1
    js = js[:a0] + block + js[a1:]
    open(JS, 'w', encoding='utf-8').write(js)
    print('patched', JS)

# ---- 4. vật thể xuất: boar_body + boar_branches (đặt tên như mô hình cũ để hero-boar.js nhận ra)
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
sc = bpy.context.scene
me_body.name = 'boar_body'; me_leaf.name = 'boar_branches'
ob_body = bpy.data.objects.new('boar_body', me_body); sc.collection.objects.link(ob_body)
ob_leaf = bpy.data.objects.new('boar_branches', me_leaf); sc.collection.objects.link(ob_leaf)
for o in (ob_body, ob_leaf):
    for p in o.data.polygons: p.use_smooth = True
bpy.context.view_layer.objects.active = ob_leaf
md = ob_leaf.modifiers.new('dec', 'DECIMATE'); md.ratio = min(1.0, LEAF_FACES / len(me_leaf.polygons))
bpy.ops.object.select_all(action='DESELECT'); ob_leaf.select_set(True)
bpy.ops.object.modifier_apply(modifier='dec')
print('faces body', len(me_body.polygons), 'leaves', len(ob_leaf.data.polygons))


# ---- 5. texture lông: nướng chỉnh màu của file blend (AO 60%, bão hoà 0.45, tương phản 0.15)
def find_img(mat, key):
    for n in mat.node_tree.nodes:
        if n.type == 'TEX_IMAGE' and n.image and key in n.image.name:
            return n.image
    return None


mat0 = me_body.materials[0]
col = find_img(mat0, 'RGB_Boar_cub_color'); ao = find_img(mat0, 'color_AO')
nrm = find_img(mat0, 'Normal'); rgh = find_img(mat0, 'roughness')
for im in (col, ao, rgh):
    im.scale(TEX, TEX)
NRM = 0           # normal map lông: webp rất nặng (nhiễu) -> bỏ, như mô hình cũ
if NRM: nrm.scale(NRM, NRM)
c = np.empty(TEX * TEX * 4, np.float32); col.pixels.foreach_get(c); c = c.reshape(-1, 4)
a = np.empty(TEX * TEX * 4, np.float32); ao.pixels.foreach_get(a); a = a.reshape(-1, 4)[:, :1]
lin = lambda x: np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)
srgb = lambda x: np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(np.clip(x, 0, None), 1 / 2.4) - 0.055)
rgb = lin(c[:, :3]) * (0.4 + 0.6 * lin(a))                    # Mix Multiply 0.6 với AO
gray = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32)
rgb = gray[:, None] + (rgb - gray[:, None]) * 0.45              # Hue/Saturation: S = 0.45
rgb = 1.15 * rgb - 0.075                                        # Bright/Contrast: contrast 0.15
c[:, :3] = np.clip(srgb(np.clip(rgb, 0, 1)), 0, 1)
baked = bpy.data.images.new('lon_fur', TEX, TEX, alpha=True)
baked.pixels.foreach_set(c.ravel())
baked.file_format = 'PNG'
baked.pack()

m = bpy.data.materials.new('boar_fur'); m.use_nodes = True
N = m.node_tree.nodes; Ln = m.node_tree.links
bs = N['Principled BSDF']
tc = N.new('ShaderNodeTexImage'); tc.image = baked
rd = N.new('ShaderNodeMath'); rd.operation = 'ROUND'          # glTF: alpha MASK (lông viền), không blend
tr = N.new('ShaderNodeTexImage'); tr.image = rgh; rgh.colorspace_settings.name = 'Non-Color'
tn = N.new('ShaderNodeTexImage'); tn.image = nrm; nrm.colorspace_settings.name = 'Non-Color'
nm = N.new('ShaderNodeNormalMap')
sep = N.new('ShaderNodeSeparateColor')
Ln.new(tc.outputs['Color'], bs.inputs['Base Color'])
Ln.new(tc.outputs['Alpha'], rd.inputs[0]); Ln.new(rd.outputs[0], bs.inputs['Alpha'])
Ln.new(tr.outputs['Color'], sep.inputs['Color']); Ln.new(sep.outputs['Green'], bs.inputs['Roughness'])
if NRM:
    Ln.new(tn.outputs['Color'], nm.inputs['Color']); Ln.new(nm.outputs['Normal'], bs.inputs['Normal'])
bs.inputs['Metallic'].default_value = 0.0
me_body.materials.clear(); me_body.materials.append(m)

for mt in ob_leaf.data.materials:
    for n in (mt.node_tree.nodes if mt and mt.use_nodes else []):
        if n.type == 'TEX_IMAGE' and n.image and max(n.image.size) > TEX:
            n.image.scale(TEX, TEX)

# ---- 6. xuất
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=OUT, use_selection=True, export_format='GLB',
                          export_image_format='WEBP', export_image_quality=80,
                          export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6,
                          export_draco_position_quantization=14, export_draco_normal_quantization=10,
                          export_draco_texcoord_quantization=12,
                          export_draco_color_quantization=10, export_vertex_color='ACTIVE',
                          export_yup=True, export_apply=True)
print('exported', OUT, os.path.getsize(OUT) // 1024, 'KB')
