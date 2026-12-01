"""Đóng gói ảnh xoay (render_turntable.py) cho web:
    python tools/chars/pack_turntable.py [key ...]

_work/frames/<key>/f_XX.png (RGBA) -> src/models/chars/<key>/
    d_XX.webp   ảnh xoay cho máy tính (vừa khung 1200x1100), tải hết khi mở nhân vật
    m_XX.webp   ảnh xoay cho điện thoại (vừa khung 760x760) -> nhẹ, mượt trên máy yếu
    z_XX.webp   bản nét đầy đủ, chỉ tải góc đang xem khi người xem phóng to
    meta.json   {n, w, h, d: [w, h], m: [w, h]}
(s_XX / l_XX là bộ 36 góc cũ của v43 — giữ lại cho bản lưu docs/v43.)
và ảnh đại diện src/models/chars/<key>.webp (240x320, cắt quanh nhân vật ở góc chính diện).
Nền ghép sẵn màu đen như ảnh render mẫu (WebP không cần kênh alpha -> nhẹ hơn).
"""
import json, os, sys, glob
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.dirname(os.path.dirname(HERE))
SRC = os.path.join(HERE, '_work', 'frames')
OUT = os.path.join(WEB, 'src', 'models', 'chars')
BG = (0, 0, 0, 255)
QD, QM, QZ = 76, 74, 82
BOX_D, BOX_M = (1200, 1100), (760, 760)


def on_black(p):
    im = Image.open(p).convert('RGBA')
    bg = Image.new('RGBA', im.size, BG)
    bg.alpha_composite(im)
    return im, bg.convert('RGB')


def pack(key):
    fs = sorted(glob.glob(os.path.join(SRC, key, 'f_*.png')))
    meta = json.load(open(os.path.join(SRC, key, 'meta.json')))
    n = meta['n']
    if len(fs) < n:
        print(key, 'thiếu ảnh', len(fs), '/', n)
        return
    d = os.path.join(OUT, key)
    os.makedirs(d, exist_ok=True)
    # vùng nhân vật chiếm trong CẢ vòng xoay (hợp các hộp alpha) + lề 4% -> cắt bỏ nền đen thừa, các góc vẫn khớp nhau
    sizes = {Image.open(f).size for f in fs[:n]}
    assert len(sizes) == 1, f'{key}: ảnh khác cỡ {sizes} (render lại cả vòng)'
    ux0 = uy0 = 10 ** 9
    ux1 = uy1 = 0
    for f in fs[:n]:
        b = Image.open(f).getchannel('A').point(lambda a: 255 if a > 8 else 0).getbbox()
        if b:
            ux0, uy0, ux1, uy1 = min(ux0, b[0]), min(uy0, b[1]), max(ux1, b[2]), max(uy1, b[3])
    FW, FH = sizes.pop()
    pad = round(0.04 * max(ux1 - ux0, uy1 - uy0))
    crop_box = (max(0, ux0 - pad), max(0, uy0 - pad), min(FW, ux1 + pad), min(FH, uy1 + pad))
    def fitbox(w, h, box):
        k = min(1, box[0] / w, box[1] / h)
        return max(1, round(w * k)), max(1, round(h * k))
    tot = {'d': 0, 'm': 0, 'z': 0}
    box0 = None
    for i, f in enumerate(fs[:n]):
        rgba, rgb = on_black(f)
        rgba, rgb = rgba.crop(crop_box), rgb.crop(crop_box)
        w, h = rgb.size
        dw, dh = fitbox(w, h, BOX_D)
        mw, mh = fitbox(w, h, BOX_M)
        outs = {'z': (rgb, QZ), 'd': (rgb.resize((dw, dh), Image.LANCZOS) if (dw, dh) != (w, h) else rgb, QD),
                'm': (rgb.resize((mw, mh), Image.LANCZOS), QM)}
        for kind, (im, q) in outs.items():
            fp = os.path.join(d, f'{kind}_{i:02d}.webp')
            im.save(fp, 'WEBP', quality=q, method=6)
            tot[kind] += os.path.getsize(fp)
        if i == 0:
            box0 = rgba.getchannel('A').point(lambda a: 255 if a > 8 else 0).getbbox()
            first = rgb
    json.dump({'n': n, 'w': w, 'h': h, 'd': [dw, dh], 'm': [mw, mh]}, open(os.path.join(d, 'meta.json'), 'w'))
    # ảnh đại diện: khung 3:4 quanh nhân vật ở góc 0
    x0, y0, x1, y1 = box0 or (0, 0, w, h)
    bh = (y1 - y0) * 1.06
    bw = bh * 3 / 4
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if (x1 - x0) * 1.06 > bw:   # nhân vật rộng (cưỡi thú, dang cánh)
        bw = (x1 - x0) * 1.06
        bh = bw * 4 / 3
    crop = first.crop((round(cx - bw / 2), round(cy - bh / 2), round(cx + bw / 2), round(cy + bh / 2)))
    crop.resize((240, 320), Image.LANCZOS).save(os.path.join(OUT, key + '.webp'), 'WEBP', quality=82, method=6)
    print(f'{key}: {n} góc {w}x{h} | máy tính {dw}x{dh} {tot["d"] / 1e6:.2f} MB, điện thoại {mw}x{mh} {tot["m"] / 1e6:.2f} MB, '
          f'phóng to {tot["z"] / 1e6:.2f} MB')


if __name__ == '__main__':
    keys = sys.argv[1:] or sorted(os.path.basename(p) for p in glob.glob(os.path.join(SRC, '*')) if os.path.isdir(p))
    for k in keys:
        pack(k)
