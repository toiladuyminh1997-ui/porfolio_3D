"""In ra World / đèn / camera / thiết lập render của file nhân vật. blender -b f.blend -P inspect_world.py -- out.json"""
import bpy, json, sys, ctypes
try:
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x40)
except Exception:
    pass
out = sys.argv[sys.argv.index('--') + 1]
sc = bpy.context.scene
r = {'engine': sc.render.engine, 'res': [sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage],
     'transparent': sc.render.film_transparent, 'view': sc.view_settings.view_transform, 'look': sc.view_settings.look,
     'exposure': sc.view_settings.exposure, 'samples': getattr(sc.cycles, 'samples', None), 'world': None, 'lights': [], 'cams': []}
w = sc.world
if w:
    d = {'name': w.name, 'nodes': []}
    if w.use_nodes:
        for n in w.node_tree.nodes:
            e = {'type': n.type, 'name': n.name}
            if n.type == 'TEX_ENVIRONMENT' and n.image:
                e['image'] = n.image.filepath or n.image.name
            if n.type == 'BACKGROUND':
                e['color'] = list(n.inputs['Color'].default_value)[:3]
                e['strength'] = n.inputs['Strength'].default_value
                e['linked'] = n.inputs['Color'].is_linked
            if n.type == 'MAPPING':
                e['rot'] = list(n.inputs['Rotation'].default_value)
            if n.type == 'LIGHT_PATH':
                e['lightpath'] = True
            d['nodes'].append(e)
    r['world'] = d
for o in sc.objects:
    if o.type == 'LIGHT':
        L = o.data
        r['lights'].append({'name': o.name, 'type': L.type, 'energy': L.energy, 'color': list(L.color), 'size': getattr(L, 'size', None),
                            'loc': [round(x, 2) for x in o.matrix_world.translation], 'rot': [round(x, 2) for x in o.rotation_euler],
                            'hide_render': o.hide_render, 'vis': o.visible_get()})
    if o.type == 'CAMERA':
        r['cams'].append({'name': o.name, 'lens': o.data.lens, 'type': o.data.type, 'loc': [round(x, 2) for x in o.matrix_world.translation],
                          'rot': [round(x, 2) for x in o.rotation_euler], 'active': sc.camera == o})
json.dump(r, open(out, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
print('DONE')
