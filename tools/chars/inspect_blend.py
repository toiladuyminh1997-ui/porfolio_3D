"""In ra cấu trúc một file .blend nhân vật (đối tượng hiện, số tam giác, modifier, vật liệu, ảnh).
blender -b --factory-startup <file.blend> -P inspect_blend.py -- out.json"""
import bpy, json, sys, ctypes
try:
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x40)
except Exception:
    pass
out = sys.argv[sys.argv.index('--') + 1]
sc = bpy.context.scene
vl = bpy.context.view_layer
res = {'file': bpy.data.filepath, 'scenes': [s.name for s in bpy.data.scenes], 'objects': [], 'images': []}
for o in sc.objects:
    vis = o.visible_get(view_layer=vl)
    d = {'name': o.name, 'type': o.type, 'vis': vis, 'hide_render': o.hide_render,
         'parent': o.parent.name if o.parent else None,
         'colls': [c.name for c in o.users_collection],
         'dims': [round(x, 3) for x in o.dimensions], 'loc': [round(x, 3) for x in o.matrix_world.translation]}
    if o.type == 'MESH':
        me = o.data
        me.calc_loop_triangles()
        d['tris'] = len(me.loop_triangles)
        d['uv'] = len(me.uv_layers)
        d['mods'] = [(m.type, getattr(m, 'levels', None), getattr(m, 'render_levels', None), m.show_render) for m in o.modifiers]
        mats = []
        for s in o.material_slots:
            m = s.material
            if not m:
                continue
            info = {'name': m.name}
            if m.use_nodes:
                info['nodes'] = sorted({n.type for n in m.node_tree.nodes})
                info['imgs'] = [(n.image.name, list(n.image.size), n.image.colorspace_settings.name) for n in m.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image]
            mats.append(info)
        d['mats'] = mats
    elif o.type == 'CURVES':
        d['curves'] = len(o.data.curves)
    res['objects'].append(d)
for im in bpy.data.images:
    res['images'].append((im.name, list(im.size), bool(im.packed_file), im.filepath))
json.dump(res, open(out, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
print('DONE', out)
