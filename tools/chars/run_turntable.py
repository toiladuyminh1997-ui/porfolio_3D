"""Render ảnh xoay cho từng nhân vật, lần lượt một Blender (ưu tiên thấp, CPU), file tạm của Blender đặt trên ổ E:.
    python tools/chars/run_turntable.py [key ...] [N=36 W=900 H=1200 SPP=128 ONLY=0,9]"""
import json, os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
BL = r'C:/Program Files/Blender Foundation/Blender 5.1/blender.exe'
opts = [a for a in sys.argv[1:] if '=' in a]
keys = [a for a in sys.argv[1:] if '=' not in a]
cs = json.load(open(os.path.join(HERE, 'characters.json'), encoding='utf8'))['characters']
keys = keys or [c['key'] for c in cs]
tmp = os.path.join(HERE, '_work', 'tmp')
os.makedirs(tmp, exist_ok=True)
os.makedirs(os.path.join(HERE, 'logs'), exist_ok=True)
env = dict(os.environ, TEMP=tmp, TMP=tmp)
import glob
for k in keys:
    # đọc lại cấu hình mỗi lượt (có thể sửa characters.json khi hàng đợi đang chạy)
    cs = json.load(open(os.path.join(HERE, 'characters.json'), encoding='utf8'))['characters']
    c = next(c for c in cs if c['key'] == k)
    src = c['src']
    if c.get('src_prefer') and os.path.exists(os.path.join(ROOT, c['src_prefer'])):   # bản người dùng vừa lưu
        src = c['src_prefer']
    if not any(o.startswith(('ONLY=', 'OUT=')) for o in opts):   # render cả vòng: xoá khung cũ (khác số góc / cỡ)
        for f in glob.glob(os.path.join(HERE, '_work', 'frames', k, 'f_*.png')):
            os.remove(f)
    t = time.time()
    with open(os.path.join(HERE, 'logs', f'tt_{k}.log'), 'w', encoding='utf8') as lf:
        lf.write(f'[tt] nguồn {src}' + chr(10))
        lf.flush()
        subprocess.run([BL, '-b', '--factory-startup', os.path.join(ROOT, src), '-P', os.path.join(HERE, 'render_turntable.py'),
                        '--', k] + opts, stdout=lf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env)
    lines = [l for l in open(os.path.join(HERE, 'logs', f'tt_{k}.log'), encoding='utf8', errors='replace') if '[tt]' in l or 'Error' in l or 'Traceback' in l]
    print(k, round(time.time() - t), 's |', ' | '.join(l.strip() for l in lines[-3:]), flush=True)
