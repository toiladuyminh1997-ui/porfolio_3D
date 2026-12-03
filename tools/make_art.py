# -*- coding: utf-8 -*-
"""Tranh trong E:\\Profolio 3D\\art -> web/art_web/ (ảnh nhỏ cho lưới + ảnh lớn khi mở) + art.json cho trang Art.

    python tools/make_art.py            # chỉ chuyển ảnh mới / đã sửa
Thứ tự = số cuối tên file (IMG_20261203142240<N>.JPG), tức thứ tự tác giả xếp.
Ảnh gốc rất lớn (tới 11467 px, 1,1 GB) -> WebP: lưới 640 px, xem lớn tối đa 2200 px cạnh dài.
"""
import json
import os
import re
import sys

from PIL import Image, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.dirname(HERE)
SRC = os.path.join(os.path.dirname(WEB), 'art')
OUT = os.path.join(WEB, 'art_web')
THUMB_W, FULL = 640, 2200
Image.MAX_IMAGE_PIXELS = None

try:
    import ctypes
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)   # BELOW_NORMAL
except Exception:
    pass


def order(f):
    m = re.search(r'(\d+)\.\w+$', f)
    n = m.group(1) if m else '0'
    m2 = re.search(r'142240(\d+)\.\w+$', f)      # IMG_<ngày giờ><số thứ tự>
    return (int(m2.group(1)) if m2 else int(n[-4:]), f)


def main():
    files = sorted((f for f in os.listdir(SRC) if f.lower().endswith(('.jpg', '.jpeg', '.png', '.webp'))), key=order)
    os.makedirs(os.path.join(OUT, 't'), exist_ok=True)
    os.makedirs(os.path.join(OUT, 'f'), exist_ok=True)
    items = []
    for k, f in enumerate(files):
        src = os.path.join(SRC, f)
        name = f'{k + 1:03d}.webp'
        t, full = os.path.join(OUT, 't', name), os.path.join(OUT, 'f', name)
        stamp = os.path.getmtime(src)
        if not (os.path.exists(t) and os.path.exists(full) and os.path.getmtime(full) >= stamp):
            im = ImageOps.exif_transpose(Image.open(src)).convert('RGB')
            big = im.copy()
            big.thumbnail((FULL, FULL), Image.LANCZOS)
            big.save(full, 'WEBP', quality=82, method=5)
            sm = im.copy()
            sm.thumbnail((THUMB_W, THUMB_W * 3), Image.LANCZOS)
            sm.save(t, 'WEBP', quality=78, method=5)
            print(f'{k + 1:3d}/{len(files)} {f} {im.size} -> {big.size}', flush=True)
        with Image.open(full) as b:
            w, h = b.size
        items.append({'f': name, 'w': w, 'h': h, 'src': f})
    # bỏ ảnh của file gốc đã xoá
    keep = {i['f'] for i in items}
    for d in ('t', 'f'):
        for x in os.listdir(os.path.join(OUT, d)):
            if x not in keep:
                os.remove(os.path.join(OUT, d, x))
    json.dump({'items': items}, open(os.path.join(OUT, 'art.json'), 'w', encoding='utf8'), ensure_ascii=False)
    tot = sum(os.path.getsize(os.path.join(OUT, d, x)) for d in ('t', 'f') for x in os.listdir(os.path.join(OUT, d)))
    print('xong:', len(items), 'tranh,', round(tot / 2 ** 20), 'MB')


if __name__ == '__main__':
    main()
