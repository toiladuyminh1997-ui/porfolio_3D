# -*- coding: utf-8 -*-
"""Bộ slide "Giải mã" — Dwarf in Wonderland.

Nội dung: giai_ma_slide/noi_dung.json  (sửa chữ ở đó rồi chạy lại script)
Kết quả:  giai_ma_slide/index.html  + img/ + fonts/   (thư mục tự chứa, chép nguyên lên web được)
          giai_ma_slide/Giai-ma-Dwarf-in-Wonderland.pdf   (khổ 32 x 22 cm, mỗi slide một trang)

Chạy (từ thư mục web/):
    python tools/build_giai_ma_slide.py          # HTML + PDF
    python tools/build_giai_ma_slide.py --no-pdf # chỉ HTML

Ảnh trong JSON ghi đường dẫn tính từ web/, ví dụ "docs/img/page/x45-f8edf3-1774.webp".
Ảnh nhân vật: "char:modir" (lấy khung hình chính diện từ tools/chars/_work/frames/<tên>/f_00.png).
"""
import html
import json
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.dirname(HERE)
OUT = os.path.join(WEB, 'giai_ma_slide')
IMG = os.path.join(OUT, 'img')
FONTS_SRC = os.path.join(WEB, 'docs', 'assets', 'fonts')
FRAMES = os.path.join(HERE, 'chars', '_work', 'frames')
SRC = os.path.join(OUT, '_src')   # ảnh trích từ file PDF giải mã (tools: xem _src/README)
REAL = os.path.join(os.path.dirname(WEB), 'giải mã')   # album ảnh người thật (nguyên mẫu) tác giả để cạnh file PDF giải mã
PDF_NAME = 'Giai-ma-Dwarf-in-Wonderland.pdf'

E = html.escape
_img_cache = {}


def _crop(im, opt):
    """Tuỳ chọn cắt ảnh sau dấu '#':
    sq / sq45  : cắt vuông chính giữa (lệch dọc 20% / 45%)
    f          : khung mặt cho ảnh chân dung vuông (giữa, hơi lệch trên)
    c80,190,330: cắt vuông tại x,y cạnh 330 px
    b10,20,300,400: cắt hình chữ nhật x0,y0,x1,y1"""
    w, h = im.size
    if opt.startswith('sq'):
        m = min(w, h); x0 = (w - m) // 2; y0 = int((h - m) * (int(opt[2:]) / 100 if opt[2:] else 0.2))
        return im.crop((x0, y0, x0 + m, y0 + m)).resize((360, 360), Image.LANCZOS)
    if opt == 'f':
        m = int(min(w, h) * 0.58); x0 = (w - m) // 2; y0 = int(h * 0.12)
        return im.crop((x0, y0, x0 + m, y0 + m)).resize((360, 360), Image.LANCZOS)
    if opt.startswith('c'):
        x0, y0, m = (int(v) for v in opt[1:].split(','))
        return im.crop((x0, y0, x0 + m, y0 + m)).resize((360, 360), Image.LANCZOS)
    if opt == 'trim':   # cắt bỏ nền đen thừa quanh nhân vật (không cắt vào nhân vật)
        g = (im.getchannel('A').point(lambda v: 255 if v > 8 else 0) if im.mode == 'RGBA'   # ảnh tách nền: theo độ trong suốt
             else im.convert('L').point(lambda v: 255 if v > 18 else 0))
        bb = g.getbbox()
        if bb:
            pw, ph = int((bb[2] - bb[0]) * 0.08) + 6, int((bb[3] - bb[1]) * 0.05) + 6
            return im.crop((max(0, bb[0] - pw), max(0, bb[1] - ph), min(w, bb[2] + pw), min(h, bb[3] + ph)))
        return im
    if opt.startswith('b'):
        x0, y0, x1, y1 = (int(v) for v in opt[1:].split(','))
        return im.crop((x0, y0, x1, y1))
    return im


def _safe(name):
    import re, unicodedata
    n = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode()
    return re.sub(r'[^A-Za-z0-9_.-]+', '_', n).strip('_') or 'img'


def img(ref):
    """Chép/chuyển ảnh vào giai_ma_slide/img, trả về (đường dẫn tương đối, có nền trong suốt?).
    ref: 'char:<tên>' | 'src:<file>' (ảnh trích từ PDF giải mã) | 'alice:<file>' (tranh Tenniel) | đường dẫn tính từ web/
    thêm '#<tuỳ chọn>' để cắt (xem _crop)."""
    if not ref:
        return None, False
    if ref in _img_cache:
        return _img_cache[ref]
    os.makedirs(IMG, exist_ok=True)
    if ref.startswith('char:'):
        name = ref[5:]
        src = os.path.join(FRAMES, name, 'f_00.png')
        dst_name = f'char-{name}.webp'
        dst = os.path.join(IMG, dst_name)
        if not os.path.exists(dst) or os.path.getmtime(dst) < os.path.getmtime(src):
            im = Image.open(src).convert('RGBA')
            bbox = im.getchannel('A').point(lambda a: 255 if a > 8 else 0).getbbox()
            if bbox:
                pad = 12
                bbox = (max(0, bbox[0] - pad), max(0, bbox[1] - pad),
                        min(im.width, bbox[2] + pad), min(im.height, bbox[3] + pad))
                im = im.crop(bbox)
            if im.height > 1100:
                im = im.resize((round(im.width * 1100 / im.height), 1100), Image.LANCZOS)
            im.save(dst, 'WEBP', quality=86, method=6)
        res = (f'img/{dst_name}', True)
        _img_cache[ref] = res
        return res
    path, _, opt = ref.partition('#')
    if path.startswith('src:'):
        src = os.path.join(SRC, path[4:]); stem = 'src-' + path[4:]
    elif path.startswith('tt:'):   # ảnh render góc chính diện của trang Nhân vật (khung 00, bản lớn z_)
        key, _, ang = path[3:].partition('@')
        src = os.path.join(WEB, 'src', 'models', 'chars', key, f'z_{int(ang or 0):02d}.webp'); stem = 'tt-' + key + (('-' + ang) if ang else '')
    elif path.startswith('real:'):
        src = os.path.join(REAL, path[5:]); stem = 'real-' + path[5:]
    elif path.startswith('alice:'):
        src = os.path.join(OUT, '_alice', path[6:]); stem = 'alice-' + path[6:]
    else:
        src = os.path.normpath(os.path.join(WEB, path)); stem = os.path.basename(src)
    with Image.open(src) as im0:
        alpha = im0.mode in ('RGBA', 'LA', 'P') and im0.convert('RGBA').getchannel('A').getextrema()[0] < 200
        big = max(im0.size) > 1800
    plain_webp = src.lower().endswith('.webp') and not opt and not big and not path.startswith('tt:')
    if plain_webp:
        dst_name = os.path.basename(src)
        dst = os.path.join(IMG, dst_name)
        if not os.path.exists(dst): shutil.copy2(src, dst)
    else:
        dst_name = _safe(os.path.splitext(stem)[0] + (('-' + opt) if opt else '')) + '.webp'
        dst = os.path.join(IMG, dst_name)
        if not os.path.exists(dst) or os.path.getmtime(dst) < os.path.getmtime(src):
            im = ImageOps.exif_transpose(Image.open(src)).convert('RGBA' if alpha else 'RGB')
            im = _crop(im, opt) if opt else im
            if max(im.size) > 1800: im.thumbnail((1800, 1800), Image.LANCZOS)
            im.save(dst, 'WEBP', quality=86, method=6)
    res = (f'img/{dst_name}', alpha)
    _img_cache[ref] = res
    return res


def para(text):
    """Chuỗi hoặc danh sách chuỗi -> các thẻ <p>. **đậm** được hỗ trợ."""
    if not text:
        return ''
    if isinstance(text, str):
        text = [text]
    out = []
    for t in text:
        t = E(t)
        parts = t.split('**')
        t = ''.join(f'<strong>{p}</strong>' if i % 2 else p for i, p in enumerate(parts))
        out.append(f'<p>{t}</p>')
    return ''.join(out)


def bg_layer(ref, dim=0.62, pos='center'):
    if not ref:
        return ''
    src, _ = img(ref)
    return (f'<div class="bg" style="background-image:url(\'{src}\');background-position:{pos}"></div>'
            f'<div class="shade" style="--dim:{dim}"></div>')


def head(s):
    k = s.get('kicker', '')
    t = s.get('title', '')
    return (f'<header class="sh">{f"<div class=kicker>{E(k)}</div>" if k else ""}'
            f'<h2>{E(t)}</h2></header>')


def figure(ref, cls=''):
    if not ref:
        return ''
    src, cut = img(ref)
    return f'<div class="fig {"cut" if cut else "photo"} {cls}"><img src="{src}" alt="" loading="lazy"></div>'


# ---------------------------------------------------------------- slide types

def s_cover(s):
    return (bg_layer(s.get('bg'), s.get('dim', .45), s.get('bg_pos', 'center')) +
            '<div class="cover">'
            f'<div class="kicker">{E(s.get("kicker", ""))}</div>'
            f'<h1>{E(s["title"])}</h1>'
            f'<div class="sub">{E(s.get("subtitle", ""))}</div>'
            f'<div class="rule"></div>'
            f'<div class="by">{E(s.get("author", ""))}</div>'
            f'{para(s.get("note"))}'
            '</div>')


def s_intro(s):
    cards = ''.join(
        f'<div class="card">{figure(c.get("img"), "card-img")}'
        f'<div class="num">{E(c.get("n", ""))}</div><h3>{E(c["h"])}</h3>{para(c.get("t"))}</div>'
        for c in s.get('cards', []))
    return (bg_layer(s.get('bg'), s.get('dim', .78)) + head(s) +
            f'<div class="lead">{para(s.get("lead"))}</div>'
            f'<div class="cards n{len(s.get("cards", []))}">{cards}</div>'
            + (f'<div class="foot">{para(s.get("foot"))}</div>' if s.get('foot') else ''))


def s_table(s):
    cols = ''.join(f'<th>{E(c)}</th>' for c in s['cols'])
    rows = ''
    for r in s['rows']:
        tds = ''.join(f'<td>{E(c)}</td>' for c in r)
        rows += f'<tr>{tds}</tr>'
    return (bg_layer(s.get('bg'), s.get('dim', .86)) + head(s) +
            (f'<div class="lead">{para(s.get("lead"))}</div>' if s.get('lead') else '') +
            f'<table class="map {s.get("cls", "")}"><thead><tr>{cols}</tr></thead><tbody>{rows}</tbody></table>')


def s_divider(s):
    tap = figure(s.get('tapestry'), 'tapestry') if s.get('tapestry') else ''
    return (bg_layer(s.get('bg'), s.get('dim', .5), s.get('bg_pos', 'center')) +
            '<div class="divider">'
            f'<div class="dv-left">{tap}</div>'
            '<div class="dv-right">'
            f'<div class="label">{E(s.get("label", ""))}</div>'
            f'<h1>{E(s["title"])}</h1>'
            f'<div class="en">{E(s.get("title_en", ""))}</div>'
            f'<div class="realm"><span>Cõi giới ẩn</span>{E(s.get("realm", ""))}</div>'
            f'<div class="teaser">{para(s.get("summary"))}</div>'
            '</div></div>')


def _aspect(ref):
    """tỉ lệ rộng/cao của ảnh sau khi chuyển (đã cắt viền đen nếu có #trim)."""
    src, _ = img(ref)
    with Image.open(os.path.join(OUT, src)) as im:
        return im.width / im.height


def _fit(ref, bw, bh):
    a = _aspect(ref)
    w = min(bw, bh * a)
    return round(w), round(w / a)


# khung ảnh tối đa (rộng, cao) theo số nhân vật trên slide: (render, ảnh thật, render khi thẻ không có ảnh thật)
PIC_BOX = {1: ((460, 640), (340, 640), (460, 640)),
           2: ((340, 280), (300, 280), (640, 280)),
           3: ((200, 300), (200, 300), (300, 300)),
           6: ((200, 150), (200, 150), (400, 150))}
PIC_BOX_NOPH = {2: (300, 520)}   # slide không có ảnh thật nào (Odin & đôi quạ): ảnh render to như cũ


def pic_pair(c, n, anyph=True, pic_h=None, box=None):
    rb, pb, solo = PIC_BOX.get(n, PIC_BOX[3])
    if box:     # "pic_box": {"r": [rộng, cao], "p": [rộng, cao]} trong noi_dung.json
        rb = tuple(box.get('r', rb)); pb = tuple(box.get('p', pb)); solo = rb
    if pic_h:   # slide ít chữ: phóng khung ảnh cao hơn ("pic_h" trong noi_dung.json)
        rb, pb, solo = ((w, pic_h) for w, _ in (rb, pb, solo))
    if not c.get('photo'):
        rb = solo if anyph else PIC_BOX_NOPH.get(n, solo)
    out = ''
    if c.get('img'):
        src, _ = img(c['img'])
        w, h = _fit(c['img'], *rb)
        cap = '<figcaption>Render 3D</figcaption>' if c.get('photo') else ''
        out += (f'<figure class="pf rd"><div class="fr" style="width:{w}px;height:{h}px">'
                f'<img src="{src}" alt="" loading="lazy"></div>{cap}</figure>')
    ph = c.get('photo') or []
    if isinstance(ph, str):
        ph = [ph]
    ph = [p if isinstance(p, list) else [p, ''] for p in ph]
    if ph and c.get('photo_row'):   # ảnh thật nhỏ, xếp thành một hàng dưới ảnh render
        gap = 10
        H = pb[1]
        tot = sum(H * _aspect(r) for r, _ in ph) + gap * (len(ph) - 1)
        if tot > pb[0]:
            H = H * (pb[0] - gap * (len(ph) - 1)) / (tot - gap * (len(ph) - 1))
        frames = ''
        for r, lab in ph:
            src, _ = img(r)
            frames += (f'<div class="cell"><div class="fr ph" style="width:{round(H * _aspect(r))}px;height:{round(H)}px">'
                       f'<img src="{src}" alt="" loading="lazy"></div>' + (f'<div class="ph-l">{E(lab)}</div>' if lab else '') + '</div>')
        out += f'<figure class="pf rl"><div class="row">{frames}</div><figcaption>Ngoài đời</figcaption></figure>'
        return f'<div class="ch-pic pair under">{out}</div>'
    if ph:
        gap = 10
        inv = sum(1 / _aspect(r) for r, _ in ph)
        W = min(pb[0], (pb[1] - gap * (len(ph) - 1) - (18 * sum(1 for _, l in ph if l))) / inv)
        frames = ''
        for r, lab in ph:
            src, _ = img(r)
            h = W / _aspect(r)
            frames += (f'<div class="fr ph" style="width:{round(W)}px;height:{round(h)}px"><img src="{src}" alt="" loading="lazy"></div>'
                       + (f'<div class="ph-l">{E(lab)}</div>' if lab else ''))
        out += (f'<figure class="pf rl"><div class="col">{frames}</div>'
                f'<figcaption>Ngoài đời</figcaption></figure>')
    st = f' style="height:{pic_h + 24}px"' if pic_h and anyph and n > 1 else ''
    return f'<div class="ch-pic pair"{st}>{out}</div>'


def s_chars(s):
    chars = s['chars']
    n = len(chars)
    anyph = any(c.get('photo') for c in chars)
    cards = ''
    for c in chars:
        pts = ''.join(f'<li><b>{E(k)}</b><span>{E(v)}</span></li>' for k, v in c.get('points', []))
        real = f'<div class="real"><span>Nguyên mẫu</span>{E(c["real"])}</div>' if c.get('real') else ''
        pron = f'<span class="pron">{E(c["pron"])}</span>' if c.get('pron') else ''
        nm = f'<div class="nm"><span>Ý nghĩa tên</span>{E(c["nm"])}</div>' if c.get('nm') else ''
        cards += (f'<div class="ch {"mid" if c.get("valign") == "center" else ""} {"has-ph" if c.get("photo") else ""}">'
                  f'{pic_pair(c, n, anyph, s.get("pic_h"), s.get("pic_box"))}'
                  f'<div class="ch-txt"><h3>{E(c["name"])}{pron}</h3>'
                  f'<div class="role">{E(c.get("role", ""))}</div>{real}{nm}'
                  f'{f"<ul>{pts}</ul>" if pts else ""}{para(c.get("t"))}</div></div>')
    return (bg_layer(s.get('bg'), s.get('dim', .86)) + head(s) +
            f'<div class="chars n{n}">{cards}</div>' +
            (f'<div class="note">{para(s.get("note"))}</div>' if s.get('note') else ''))


def s_gallery(s):
    items = s['items']
    cols = s.get('cols', 3 if len(items) <= 6 else 4)
    cells = ''.join(
        f'<div class="it">{figure(i.get("img"), "it-img " + ("contain" if i.get("fit") == "contain" else "")) if i.get("img") else "<div class=it-noimg></div>"}'
        f'<div class="it-txt"><h3>{E(i["h"])}</h3>{para(i.get("t"))}</div></div>'
        for i in items)
    return (bg_layer(s.get('bg'), s.get('dim', .88)) + head(s) +
            (f'<div class="lead">{para(s.get("lead"))}</div>' if s.get('lead') else '') +
            f'<div class="gallery c{cols} {"noimg" if not any(i.get("img") for i in items) else ""} {"one-row" if len(items) <= cols else ""}">{cells}</div>')


def s_feature(s):
    """Một ảnh lớn + khối chữ (thần thoại, bối cảnh)."""
    side = s.get('side', 'left')
    pts = ''.join(f'<li><b>{E(k)}</b><span>{E(v)}</span></li>' for k, v in s.get('points', []))
    return (bg_layer(s.get('bg'), s.get('dim', .9)) + head(s) +
            f'<div class="feature {side}" style="--ftw:{s.get("img_w", 760)}px">{figure(s.get("img"), "ft-img")}'
            f'<div class="ft-txt">{para(s.get("text"))}{f"<ul>{pts}</ul>" if pts else ""}'
            + (f'<figure class="inset">{figure(s["inset"][0], "in-img")}<figcaption>{E(s["inset"][1])}</figcaption></figure>'
               if s.get('inset') else '') + '</div></div>')


def s_meaning(s):
    return (bg_layer(s.get('bg'), s.get('dim', .72), s.get('bg_pos', 'center')) +
            '<div class="meaning">'
            f'<div class="kicker">{E(s.get("kicker", ""))}</div>'
            f'<h2>{E(s.get("title", "Ý nghĩa chương"))}</h2>'
            f'<div class="mtext">{para(s.get("text"))}</div>'
            + (f'<div class="lesson"><span>Bài học</span>{E(s["lesson"])}</div>' if s.get('lesson') else '')
            + (f'<blockquote>{E(s["quote"])}</blockquote>' if s.get('quote') else '')
            + '</div>')


def s_lessons(s):
    cells = ''.join(f'<div class="ls"><div class="ls-n">{E(i["n"])}</div><div class="ls-h">{E(i["h"])}</div>'
                    f'<div class="ls-t">{E(i["t"])}</div></div>' for i in s['items'])
    return (bg_layer(s.get('bg'), s.get('dim', .82)) + head(s) +
            (f'<div class="lead">{para(s.get("lead"))}</div>' if s.get('lead') else '') +
            f'<div class="lessons">{cells}</div>')


def s_thanks(s):
    groups = ''.join(f'<div class="tg"><h3>{E(g["h"])}</h3><p>{" · ".join(E(x) for x in g["names"])}</p></div>'
                     for g in s.get('groups', []))
    return (bg_layer(s.get('bg'), s.get('dim', .6)) +
            '<div class="thanks">'
            f'<div class="kicker">{E(s.get("kicker", ""))}</div>'
            f'<h1>{E(s["title"])}</h1>{para(s.get("text"))}<div class="groups">{groups}</div>'
            f'<div class="sign">{E(s.get("sign", ""))}</div></div>')


def s_people(s):
    groups = ''
    for g in s['groups']:
        cells = ''.join(
            f'<div class="pp">{figure(p["img"], "pp-img")}<div class="pp-n">{E(p["name"])}</div>'
            f'<div class="pp-r">{E(p.get("role", ""))}</div></div>' for p in g['people'])
        groups += f'<div class="pg"><h3>{E(g["h"])}</h3><div class="pp-row">{cells}</div></div>'
    return (bg_layer(s.get('bg'), s.get('dim', .9)) + head(s) +
            f'<div class="people">{figure(s.get("img"), "pl-img")}'
            f'<div class="pl-txt">{para(s.get("text"))}</div></div><div class="pgroups">{groups}</div>')


def s_people_map(s):
    """Ảnh đoàn người + chân dung xung quanh, mũi tên chỉ đúng vị trí mặt (như trang 4 file giải mã)."""
    X, Y, W_, H_ = s['box']
    src, _ = img(s['img'])
    svg = ['<svg class="pm-svg" viewBox="0 0 1600 1100"><defs><marker id="ah" viewBox="0 0 10 10" refX="8" refY="5" '
           'markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="currentColor"/></marker></defs>']
    faces = ''
    R = s.get('r', 50)
    for p in s['people']:
        fx, fy = X + p['face'][0] * W_, Y + p['face'][1] * H_
        cx, cy = p['pos']
        dx, dy = fx - cx, fy - cy; L = (dx * dx + dy * dy) ** 0.5 or 1
        sx, sy = cx + dx / L * (R + 4), cy + dy / L * (R + 4)
        ex, ey = fx - dx / L * 9, fy - dy / L * 9
        svg.append(f'<line x1="{sx:.0f}" y1="{sy:.0f}" x2="{ex:.0f}" y2="{ey:.0f}" marker-end="url(#ah)"/>'
                   f'<circle cx="{fx:.0f}" cy="{fy:.0f}" r="7"/>')
        ps, _ = img(p['img'])
        lab_below = p.get('label', 'below') == 'below'
        faces += (f'<div class="pm-p {"lb" if lab_below else "la"}" style="left:{cx - R}px;top:{cy - R}px;width:{2 * R}px">'
                  f'<img src="{ps}" style="width:{2 * R}px;height:{2 * R}px" alt="">'
                  f'<div class="pm-n">{E(p["name"])}</div><div class="pm-r">{E(p.get("role", ""))}</div></div>')
    svg.append('</svg>')
    return (bg_layer(s.get('bg'), s.get('dim', .9)) + head(s) +
            f'<div class="pm"><img class="pm-img" src="{src}" style="left:{X}px;top:{Y}px;width:{W_}px;height:{H_}px" alt="">'
            + ''.join(svg) + faces + '</div>')


def s_alice(s):
    """Hình ảnh nhân vật trong Alice (tranh Tenniel) đối chiếu với truyện."""
    imgs = ''.join(f'<figure class="al-fig"><img src="{img(r)[0]}" alt=""><figcaption>{E(c)}</figcaption></figure>'
                   for r, c in s['imgs'])
    rows = ''.join(f'<div class="al-row"><div class="al-k">{E(k)}</div><div class="al-v">{para(v)}</div></div>'
                   for k, v in s.get('rows', []))
    return (bg_layer(s.get('bg'), s.get('dim', .9)) + head(s) +
            f'<div class="alice n{len(s["imgs"])}"><div class="al-imgs">{imgs}</div><div class="al-txt">{rows}'
            f'<div class="al-src">Tranh minh hoạ: John Tenniel (1865, 1871) — phạm vi công cộng</div></div></div>')


TYPES = dict(people_map=s_people_map, alice=s_alice, people=s_people, cover=s_cover, intro=s_intro, table=s_table, divider=s_divider, chars=s_chars,
             gallery=s_gallery, feature=s_feature, meaning=s_meaning, lessons=s_lessons, thanks=s_thanks)


def build(no_pdf=False):
    data = json.load(open(os.path.join(OUT, 'noi_dung.json'), encoding='utf-8'))
    themes = data['themes']
    os.makedirs(os.path.join(OUT, 'fonts'), exist_ok=True)
    for f in ('aptima-regular.woff2', 'aptima-italic.woff2', 'aptima-bold.woff2', 'aphrodite.woff2',
              'lora-regular.woff2', 'lora-italic.woff2'):
        shutil.copy2(os.path.join(FONTS_SRC, f), os.path.join(OUT, 'fonts', f))

    slides = data['slides']
    total = len(slides)
    pages = []
    toc = []
    for i, s in enumerate(slides, 1):
        th = themes.get(str(s.get('ch', 'x')), themes['x'])
        body = TYPES[s['type']](s)
        foot = ('' if s['type'] == 'cover' else
                f'<div class="pfoot"><span>Dwarf in Wonderland · Giải mã</span>'
                f'<span>{E(th.get("name", ""))}</span><span>{i:02d} / {total:02d}</span></div>')
        pages.append(f'<section class="page" id="s{i}" data-ch="{E(str(s.get("ch", "x")))}"><div class="slide t-{s["type"]}" '
                     f'style="--accent:{th["accent"]};--chbg:{th["bg"]}">{body}{foot}</div></section>')
        if s['type'] in ('cover', 'divider', 'lessons', 'thanks', 'table'):
            toc.append((i, s.get('label') or s.get('title')))

    toc_html = ''.join(f'<a href="#s{i}">{E(t)}</a>' for i, t in toc)
    page = TEMPLATE.replace('{{TITLE}}', E(data['meta']['title'])) \
                   .replace('{{CSS}}', CSS).replace('{{JS}}', JS) \
                   .replace('{{TOC}}', toc_html).replace('{{PDF}}', PDF_NAME) \
                   .replace('{{SLIDES}}', '\n'.join(pages))
    out = os.path.join(OUT, 'index.html')
    open(out, 'w', encoding='utf-8').write(page)
    print('HTML:', out, f'({total} slide)')

    # xoá ảnh không còn dùng
    used = {os.path.basename(v[0]) for v in _img_cache.values()}
    for f in os.listdir(IMG):
        if f not in used:
            os.remove(os.path.join(IMG, f))

    if not no_pdf:
        make_pdf(out)


def find_browser():
    for p in (r'C:\Program Files\Google\Chrome\Application\chrome.exe',
              r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
              r'C:\Program Files\Microsoft\Edge\Application\msedge.exe'):
        if os.path.exists(p):
            return p
    return shutil.which('chrome') or shutil.which('msedge')


def compress_pdf(pdf, max_px=1800, quality=85):
    import io
    import pymupdf
    d = pymupdf.open(pdf)
    for xref in range(1, d.xref_length()):
        if d.xref_get_key(xref, 'Subtype')[1] != '/Image' or d.xref_get_key(xref, 'Filter')[1] != '/FlateDecode':
            continue
        cs = d.xref_get_key(xref, 'ColorSpace')[1]
        if cs != '/DeviceRGB' and 'ICCBased' not in cs:
            continue
        w, h = int(d.xref_get_key(xref, 'Width')[1]), int(d.xref_get_key(xref, 'Height')[1])
        if max(w, h) < 500:
            continue
        pix = pymupdf.Pixmap(d, xref)
        if pix.alpha:
            pix = pymupdf.Pixmap(pix, 0)
        if pix.n != 3:
            continue
        im = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
        im.thumbnail((max_px, max_px), Image.LANCZOS)
        b = io.BytesIO()
        im.save(b, 'JPEG', quality=quality, optimize=True)
        d.update_stream(xref, b.getvalue(), compress=False)
        d.xref_set_key(xref, 'Filter', '/DCTDecode')
        d.xref_set_key(xref, 'DecodeParms', 'null')
        d.xref_set_key(xref, 'Width', str(im.width))
        d.xref_set_key(xref, 'Height', str(im.height))
    tmp = pdf + '.tmp'
    d.save(tmp, garbage=3, deflate=True)
    d.close()
    os.replace(tmp, pdf)


def make_pdf(html_path):
    b = find_browser()
    if not b:
        print('Không tìm thấy Chrome/Edge — bỏ qua PDF.')
        return
    pdf = os.path.join(OUT, PDF_NAME)
    url = 'file:///' + html_path.replace('\\', '/') + '?print'
    prof = os.path.join(OUT, '.chrome-profile')
    cmd = [b, '--headless=new', '--disable-gpu', '--no-pdf-header-footer', f'--user-data-dir={prof}',
           '--run-all-compositor-stages-before-draw', '--virtual-time-budget=20000',
           f'--print-to-pdf={pdf}', url]
    subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300)
    shutil.rmtree(prof, ignore_errors=True)
    if os.path.exists(pdf):
        try:   # nén ảnh trong PDF: Chrome nhúng ảnh gốc dạng Flate (rất nặng) -> JPEG, giữ nguyên mask/gradient
            compress_pdf(pdf)
        except Exception as e:
            print('  (không nén được PDF:', e, ')')
    print('PDF :', pdf if os.path.exists(pdf) else '(lỗi — không tạo được)')


# ---------------------------------------------------------------- template

TEMPLATE = r'''<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{TITLE}}</title>
<style>{{CSS}}</style>
</head>
<body>
<nav class="bar">
  <span class="brand">Dwarf in Wonderland · <b>Giải mã</b></span>
  <div class="toc">{{TOC}}</div>
  <a class="btn" href="{{PDF}}" download>Tải PDF</a>
  <button class="btn" id="present" title="Phím P">Trình chiếu</button>
</nav>
<main id="deck">
{{SLIDES}}
</main>
<script>{{JS}}</script>
</body>
</html>'''

CSS = r'''
@font-face{font-family:"Aptima";src:url(fonts/aptima-regular.woff2) format("woff2");font-weight:400}
@font-face{font-family:"Aptima";src:url(fonts/aptima-italic.woff2) format("woff2");font-weight:400;font-style:italic}
@font-face{font-family:"Aptima";src:url(fonts/aptima-bold.woff2) format("woff2");font-weight:500 700}
@font-face{font-family:"Aphrodite";src:url(fonts/aphrodite.woff2) format("woff2")}
@font-face{font-family:"Lora";src:url(fonts/lora-regular.woff2) format("woff2")}
@font-face{font-family:"Lora";src:url(fonts/lora-italic.woff2) format("woff2");font-style:italic}
:root{--fg:#ece5d8;--muted:#a59d8f;--line:rgba(236,229,216,.16);--sans:"Aptima","Optima","Segoe UI",sans-serif;
  --deco:"Aphrodite","Aptima",serif;--quote:"Lora",Georgia,serif;--s:1}
*{box-sizing:border-box;margin:0;padding:0}
html,body{background:#07080b;color:var(--fg);font-family:var(--sans)}
body{padding-top:56px}
/* ---- thanh điều hướng ---- */
.bar{position:fixed;inset:0 0 auto 0;height:56px;z-index:9;display:flex;align-items:center;gap:18px;padding:0 20px;
  background:rgba(7,8,11,.86);backdrop-filter:blur(10px);border-bottom:1px solid var(--line);font-size:14px}
.brand{white-space:nowrap;color:var(--muted)}.brand b{color:#d9c49a;font-weight:600}
.toc{display:flex;gap:4px;overflow-x:auto;flex:1;scrollbar-width:none}.toc::-webkit-scrollbar{display:none}
.toc a{color:var(--muted);text-decoration:none;padding:6px 10px;border-radius:99px;white-space:nowrap}
.toc a:hover{color:var(--fg);background:rgba(255,255,255,.06)}
.btn{font:inherit;color:#0b0b0b;background:#d9c49a;border:0;border-radius:99px;padding:7px 14px;cursor:pointer;text-decoration:none;white-space:nowrap}
/* ---- trang = khung giữ tỉ lệ 32:22 ---- */
#deck{display:flex;flex-direction:column;align-items:center;gap:28px;padding:28px 0 60px}
.page{width:calc(1600px*var(--s));height:calc(1100px*var(--s));position:relative;flex:none;
  box-shadow:0 20px 60px rgba(0,0,0,.55);border-radius:6px;overflow:hidden}
.slide{position:absolute;left:0;top:0;width:1600px;height:1100px;transform:scale(var(--s));transform-origin:0 0;
  overflow:hidden;background:radial-gradient(120% 90% at 70% 10%,color-mix(in srgb,var(--chbg) 70%,#1a1d24) 0%,var(--chbg) 60%,#050608 100%);
  padding:86px 96px 92px;font-size:22px;line-height:1.55}
.bg{position:absolute;inset:0;background-size:cover;z-index:0}
.shade{position:absolute;inset:0;z-index:0;background:
  linear-gradient(90deg,rgba(5,6,9,calc(var(--dim) + .12)) 0%,rgba(5,6,9,var(--dim)) 55%,rgba(5,6,9,calc(var(--dim) - .12)) 100%),
  linear-gradient(0deg,rgba(5,6,9,.55),transparent 40%)}
.slide>*:not(.bg):not(.shade){position:relative;z-index:1}
.pfoot{position:absolute!important;left:96px;right:96px;bottom:34px;display:flex;justify-content:space-between;
  font-size:15px;letter-spacing:.08em;text-transform:uppercase;color:rgba(236,229,216,.5)}
.pfoot span:nth-child(2){color:var(--accent);opacity:.8}
/* ---- chữ chung ---- */
.kicker{font-size:17px;letter-spacing:.32em;text-transform:uppercase;color:var(--accent);margin-bottom:14px}
.sh{margin-bottom:34px}
.sh h2,.meaning h2{font-size:56px;line-height:1.12;font-weight:500;letter-spacing:-.005em}
.lead{max-width:1180px;color:#d8d1c3;font-size:24px;margin:-10px 0 34px}
.lead p+p{margin-top:10px}
strong{color:var(--accent);font-weight:600}
h3{font-weight:600;color:var(--fg)}
ul{list-style:none}
/* ---- bìa ---- */
.t-cover{padding:0}
.cover{position:absolute!important;left:110px;bottom:130px;max-width:900px}
.cover h1{font-family:var(--deco);font-weight:400;font-size:150px;line-height:.95;color:#f1e6cf;
  text-shadow:0 4px 40px rgba(0,0,0,.6)}
.cover .kicker{font-size:22px;letter-spacing:.5em;margin-bottom:64px}
.cover .sub{font-size:34px;margin-top:22px;color:#e3d9c5}
.cover .rule{width:120px;height:2px;background:var(--accent);margin:34px 0 22px}
.cover .by{font-size:20px;letter-spacing:.3em;text-transform:uppercase;color:var(--muted)}
.cover p{margin-top:24px;max-width:720px;color:#cfc6b6;font-size:21px}
/* ---- intro cards ---- */
.cards{display:grid;gap:28px}
.cards.n2{grid-template-columns:1fr 1fr}.cards.n3{grid-template-columns:repeat(3,1fr)}.cards.n4{grid-template-columns:repeat(4,1fr)}
.card{background:rgba(255,255,255,.045);border:1px solid var(--line);border-radius:14px;padding:30px 30px 34px;backdrop-filter:blur(4px)}
.card .num{font-family:var(--quote);font-style:italic;color:var(--accent);font-size:42px;line-height:1;margin-bottom:12px}
.card h3{font-size:28px;margin-bottom:12px}
.card p{font-size:20px;color:#d2cbbd}
.card .fig{height:210px;margin:-30px -30px 22px;border-radius:14px 14px 0 0;overflow:hidden}
.cards.n0{display:none}
.t-intro .lead{max-width:1250px;font-size:25px;line-height:1.6;margin-top:10px}.t-intro .lead p+p{margin-top:18px}
.map.quotes td:last-child{font-family:var(--quote);font-style:italic;font-size:17px;color:#e8dfcd}
.map.quotes td{padding:9px 14px}
.foot{margin-top:30px;font-size:20px;color:var(--muted);max-width:1300px}
/* ---- bảng hành trình ---- */
table.map{width:100%;border-collapse:collapse;font-size:19.5px}
.map th{text-align:left;font-weight:500;font-size:14px;letter-spacing:.2em;text-transform:uppercase;color:var(--accent);
  padding:0 16px 12px;border-bottom:1px solid var(--accent)}
.map td{padding:11px 16px;border-bottom:1px solid var(--line);vertical-align:top;line-height:1.35}
.map td:first-child{color:var(--accent);white-space:nowrap}
.map td:nth-child(2){font-weight:600}
.map td:nth-child(3){color:#e9d9b4;white-space:nowrap}
.map tr:nth-child(odd) td{background:rgba(255,255,255,.025)}
/* ---- trang mở chương ---- */
.t-divider{padding:0}
.divider{position:absolute!important;inset:0;display:flex;align-items:center;gap:70px;padding:80px 100px 100px}
.dv-left{flex:0 0 390px}
.tapestry img{width:100%;border-radius:6px;box-shadow:0 30px 70px rgba(0,0,0,.7);outline:1px solid rgba(255,255,255,.15);outline-offset:10px}
.dv-right{flex:1}
.divider .label{font-size:20px;letter-spacing:.4em;text-transform:uppercase;color:var(--accent)}
.divider h1{font-size:82px;line-height:1.02;font-weight:500;margin:14px 0 8px;text-shadow:0 4px 30px rgba(0,0,0,.5)}
.divider .en{font-family:var(--quote);font-style:italic;font-size:30px;color:#d9cfbd}
.realm{display:inline-flex;align-items:center;gap:14px;margin:30px 0 26px;padding:10px 20px 10px 10px;border-radius:99px;
  background:rgba(0,0,0,.35);border:1px solid var(--line);font-size:22px}
.realm span{background:var(--accent);color:#111;border-radius:99px;padding:4px 14px;font-size:14px;letter-spacing:.15em;text-transform:uppercase;font-weight:600}
.sum{max-width:860px;background:rgba(5,6,9,.55);border-left:3px solid var(--accent);padding:22px 28px;border-radius:0 12px 12px 0;
  font-size:21px;line-height:1.6;color:#e2dacb;backdrop-filter:blur(6px)}
.sum .tag{font-size:14px;letter-spacing:.3em;text-transform:uppercase;color:var(--accent);margin-bottom:8px}
/* ---- nhân vật ---- */
.chars{display:grid;gap:40px}
.chars.n1{grid-template-columns:1fr}.chars.n2{grid-template-columns:1fr 1fr}
.chars.n3{grid-template-columns:repeat(3,1fr)}.chars.n6{grid-template-columns:repeat(3,1fr);gap:22px 34px}
.ch{display:flex;gap:30px;align-items:flex-start}
.ch-img{flex:0 0 auto;display:flex;align-items:flex-end;justify-content:center}
.chars.n1 .ch-img{width:440px;height:690px}
.chars.n2 .ch-img{width:250px;height:620px}
.chars.n2 .ch{gap:22px}.chars.n2 .ch li{grid-template-columns:128px 1fr;font-size:17px;gap:12px;padding:7px 0;line-height:1.4}
.chars.n2 .ch h3{font-size:34px}
.chars.n3 .ch-img{width:180px;height:420px}
.chars.n6 .ch-img{width:170px;height:300px}
.ch-img img{max-width:100%;max-height:100%;object-fit:contain;filter:drop-shadow(0 18px 30px rgba(0,0,0,.6))}
.ch-img.photo{border-radius:12px;overflow:hidden}.ch-img.photo img{width:100%;height:100%;max-width:none;max-height:none;object-fit:cover;filter:none}
.ch-txt{flex:1;min-width:0}
.ch h3{font-size:40px;line-height:1.1}
.chars.n6 .ch h3{font-size:30px}
.chars.n6{gap:40px 34px}
.role{color:var(--accent);font-size:18px;letter-spacing:.12em;text-transform:uppercase;margin:6px 0 18px}
.chars.n6 .role{font-size:14px;margin:4px 0 8px}
.ch li{display:grid;grid-template-columns:170px 1fr;gap:16px;padding:9px 0;border-top:1px solid var(--line);font-size:19px;line-height:1.45}
.chars.n1 .ch li{grid-template-columns:200px 1fr;font-size:20px;padding:9px 0}
.ch li b{color:#e9d9b4;font-weight:600}
.ch li span{color:#d6cfc1}
.ch-txt p{font-size:18px;color:#d6cfc1}
.chars.n6 .ch-txt p{font-size:19px;line-height:1.45}
.note{margin-top:26px;font-size:19px;color:var(--muted);border-top:1px solid var(--line);padding-top:16px;max-width:1350px}
.real{display:inline-flex;align-items:center;gap:10px;margin:-6px 0 14px;font-size:20px;color:#f3e7cc;font-weight:600}
.real span{font-size:12px;letter-spacing:.22em;text-transform:uppercase;color:#111;background:var(--accent);border-radius:99px;padding:4px 10px;font-weight:600}
.chars.n6 .real{font-size:16px;margin:-2px 0 6px}.chars.n6 .real span{font-size:10px;padding:3px 8px}
/* ---- gương mặt thật ---- */
.people{display:flex;gap:40px;align-items:stretch}
.pl-img{flex:0 0 700px;height:330px;border-radius:12px;overflow:hidden}
.pl-img img{width:100%;height:100%;object-fit:cover}
.pl-txt{flex:1;font-size:21px;color:#d8d1c3;align-self:center}
.pl-txt p+p{margin-top:12px}
.pgroups{display:flex;flex-direction:column;gap:22px;margin-top:26px}
.pg h3{font-size:14px;letter-spacing:.28em;text-transform:uppercase;color:var(--accent);margin-bottom:14px}
.pp-row{display:flex;gap:22px}
.pp{width:128px;text-align:center}
.pp-img{width:118px;height:118px;margin-left:auto;margin-right:auto;border-radius:50%;overflow:hidden;border:2px solid var(--accent);margin-bottom:8px}
.pp-img img{width:100%;height:100%;object-fit:cover}
.pp-n{font-size:18px;font-weight:600;color:#f0e4c8;line-height:1.2}
.pp-r{font-size:14px;color:var(--muted);line-height:1.25;margin-top:2px}
/* ---- thẻ nhân vật: ảnh 3D + mặt thật + ý nghĩa tên ---- */
.ch-pic{flex:0 0 auto;display:flex;flex-direction:column;align-items:center;gap:14px}
.ch.mid .ch-img{align-items:center}
.face{display:flex;align-items:center;gap:12px}
.face img{width:104px;height:104px;border-radius:50%;object-fit:cover;border:3px solid var(--accent);box-shadow:0 10px 26px rgba(0,0,0,.6);flex:none}
.face-l{font-size:12px;letter-spacing:.18em;text-transform:uppercase;color:var(--muted);line-height:1.3}
.face-l b{display:block;letter-spacing:0;text-transform:none;font-size:19px;color:#f3e7cc}
.chars.n1 .face img{width:130px;height:130px}
.chars.n1 .ch-img{width:440px;height:560px}
.chars.n2 .ch-img{width:270px;height:470px}
.chars.n6 .ch-img{width:150px;height:200px}
.chars.n6 .face img{width:64px;height:64px;border-width:2px}.chars.n6 .face{gap:8px}
.chars.n6 .face-l{font-size:9.5px}.chars.n6 .face-l b{font-size:14px}
.ch-img.photo{border-radius:12px;overflow:hidden}.ch-img.photo img{width:100%;height:100%;object-fit:cover}
.pron{font-family:var(--quote);font-style:italic;font-weight:400;font-size:.55em;color:var(--muted);margin-left:12px}
.nm{margin:2px 0 14px;padding:10px 14px;border-left:3px solid var(--accent);background:rgba(255,255,255,.04);border-radius:0 8px 8px 0;font-size:17px;line-height:1.45;color:#e7dfcf}
.nm span{display:block;font-size:11.5px;letter-spacing:.22em;text-transform:uppercase;color:var(--accent);margin-bottom:3px}
.chars.n1 .nm{font-size:19px}
.chars.n6 .nm{font-size:14px;padding:6px 10px;margin:0 0 6px}.chars.n6 .nm span{font-size:10px}
.teaser{max-width:820px;font-family:var(--quote);font-style:italic;font-size:27px;line-height:1.5;color:#efe6d4;text-shadow:0 2px 16px rgba(0,0,0,.7)}
/* ---- gương mặt thật có mũi tên ---- */
.t-people_map .sh h2{font-size:44px}
.pm{position:absolute!important;inset:0}
.pm-img{position:absolute;object-fit:cover;border-radius:10px;box-shadow:0 20px 50px rgba(0,0,0,.6)}
.pm-svg{position:absolute;inset:0;width:1600px;height:1100px;color:var(--accent)}
.pm-svg line{stroke:var(--accent);stroke-width:2.2;opacity:.95}
.pm-svg circle{fill:none;stroke:var(--accent);stroke-width:2.5}
.pm-p{position:absolute;text-align:center}
.pm-p img{border-radius:50%;object-fit:cover;border:3px solid var(--accent);box-shadow:0 8px 20px rgba(0,0,0,.6);display:block}
.pm-n{font-size:16px;font-weight:600;color:#f0e4c8;white-space:nowrap;margin-top:6px;margin-left:-50px;margin-right:-50px}
.pm-r{font-size:13px;color:var(--muted);white-space:nowrap;margin-left:-50px;margin-right:-50px}
/* ---- Alice ---- */
.alice{display:flex;gap:48px;align-items:center}
.al-imgs{flex:0 0 auto;display:flex;gap:22px}
.al-fig{background:#f3ecdc;padding:18px 18px 10px;border-radius:4px;box-shadow:0 20px 50px rgba(0,0,0,.6);margin:0}
.al-fig img{display:block;width:560px;height:600px;object-fit:contain;filter:sepia(.25) contrast(1.05)}
.alice.n2 .al-fig img{width:380px;height:540px}
.al-fig figcaption{font-family:var(--quote);font-style:italic;font-size:15px;color:#4a3d2c;text-align:center;margin-top:8px}
.al-txt{flex:1;min-width:0}
.al-row{display:grid;grid-template-columns:150px 1fr;gap:18px;padding:14px 0;border-top:1px solid var(--line)}
.al-k{font-size:13px;letter-spacing:.22em;text-transform:uppercase;color:var(--accent);padding-top:4px}
.al-v{font-size:20px;line-height:1.55;color:#ddd5c6}
.al-v p+p{margin-top:8px}
.al-src{margin-top:16px;font-size:13px;color:var(--muted)}
/* ---- ảnh nội dung: luôn hiện đủ, đặt giữa, không cắt ---- */
.it-img.photo,.ft-img.photo,.ch-img.photo{background:#060608;display:flex;align-items:center;justify-content:center}
.it-img.photo img,.ft-img.photo img,.ch-img.photo img{width:100%!important;height:100%!important;object-fit:contain!important;object-position:50% 50%}
.ch-img{align-items:center!important;justify-content:center}
/* cặp ảnh: render 3D + ảnh ngoài đời, khung đúng tỉ lệ ảnh -> không cắt */
.ch-pic.pair{flex-direction:row;align-items:flex-end;gap:16px}
.pf{margin:0;display:flex;flex-direction:column;align-items:center;gap:8px}
.pf .col{display:flex;flex-direction:column;align-items:center;gap:10px}
.pf .fr{border-radius:12px;overflow:hidden;background:#060608;box-shadow:0 16px 34px rgba(0,0,0,.55)}
.pf .fr img{display:block;width:100%;height:100%;object-fit:contain}
.pf .fr.ph{outline:2px solid var(--accent);outline-offset:3px}
.pf figcaption{font-size:12px;letter-spacing:.2em;text-transform:uppercase;color:var(--muted)}
.pf.rl figcaption{color:var(--accent)}
.ph-l{font-size:13px;color:#d6cfc1;margin:-4px 0 0}
/* 2 hoặc 6 nhân vật: ảnh nằm trên, chữ ở dưới */
.chars.n2 .ch,.chars.n6 .ch{flex-direction:column;align-items:stretch;gap:16px}
.chars.n2 .ch-pic.pair,.chars.n6 .ch-pic.pair{justify-content:flex-start;align-self:flex-start}
.chars.n6 .ch-pic.pair{gap:10px}.chars.n6 .pf figcaption{font-size:9.5px}.chars.n6 .pf{gap:5px}
.chars.n6 .pf .fr.ph{outline-width:1.5px;outline-offset:2px}
.chars.n1 .ch li{grid-template-columns:150px 1fr}
.ch-pic.pair.under{flex-direction:column;align-items:flex-start;gap:14px}
.pf .row{display:flex;gap:10px;align-items:flex-end}.pf .row .cell{display:flex;flex-direction:column;align-items:center;gap:6px}
.chars.n2.ph .ch-pic.pair{height:304px}.chars.n6.ph .ch-pic.pair{height:168px}
.chars.n6{gap:26px 34px}

.ft-img.photo{height:auto!important;background:none}.ft-img.photo img{height:auto!important;max-height:640px;border-radius:12px}
.inset{margin-top:22px;display:flex;gap:16px;align-items:center}
.inset .in-img{flex:0 0 340px;height:210px;border-radius:10px;overflow:hidden;border:1px solid var(--line)}
.inset figcaption{font-size:16px;color:var(--muted);line-height:1.45}
/* ---- lưới biểu tượng ---- */
.gallery{display:grid;gap:26px 30px}
.gallery.c2{grid-template-columns:repeat(2,1fr)}.gallery.c3{grid-template-columns:repeat(3,1fr)}.gallery.c4{grid-template-columns:repeat(4,1fr)}
.it{background:rgba(255,255,255,.04);border:1px solid var(--line);border-radius:14px;overflow:hidden;display:flex;flex-direction:column}
.it-img{height:230px;background:radial-gradient(closest-side,rgba(255,255,255,.07),transparent)}
.gallery.c4 .it-img{height:190px}
.gallery.one-row .it-img{height:400px}
.lead + .gallery .it-img{height:165px}
.it-img.contain{background:#15130f}.it-img.contain img{object-fit:contain!important}.gallery.one-row .it p{font-size:19px}
.it-img.photo img{width:100%;height:100%;object-fit:cover}
.it-img.cut{display:flex;align-items:center;justify-content:center;padding:14px}
.it-img.cut img{max-width:100%;max-height:100%;object-fit:contain;filter:drop-shadow(0 10px 18px rgba(0,0,0,.6))}
.it-txt{padding:16px 22px 20px}
.it h3{font-size:23px;margin-bottom:6px;color:#f0e4c8}
.it p{font-size:17.5px;line-height:1.48;color:#d0c9bb}
.gallery.noimg .it-txt{padding:24px 26px}
.it-noimg{display:none}
/* ---- ảnh lớn + chữ ---- */
.feature{display:flex;gap:50px;align-items:center}
.feature.right{flex-direction:row-reverse}
.ft-img{flex:0 0 var(--ftw,760px);height:640px;border-radius:12px;overflow:hidden}
.ft-img.photo img{width:100%;height:100%;object-fit:cover}
.ft-img.cut{display:flex;align-items:center;justify-content:center}
.ft-img.cut img{max-width:100%;max-height:100%;object-fit:contain;filter:drop-shadow(0 20px 30px rgba(0,0,0,.6))}
.ft-txt{flex:1;font-size:21px;color:#d8d1c3}
.ft-txt p+p{margin-top:14px}
.ft-txt ul{margin-top:18px}
.ft-txt li{display:grid;grid-template-columns:190px 1fr;gap:14px;padding:10px 0;border-top:1px solid var(--line);font-size:19px;line-height:1.45}
.ft-txt li b{color:#e9d9b4}
/* ---- ý nghĩa chương ---- */
.t-meaning{padding:0}
.meaning{position:absolute!important;left:110px;top:100px;bottom:110px;width:900px;display:flex;flex-direction:column;justify-content:center}
.mtext{font-size:23px;line-height:1.62;color:#e4dccd;margin-top:24px}
.mtext p+p{margin-top:14px}
.lesson{margin-top:30px;display:flex;align-items:center;gap:18px;font-size:28px;font-weight:600;color:#f3e7cc}
.lesson span{font-size:14px;letter-spacing:.3em;text-transform:uppercase;font-weight:600;color:#111;background:var(--accent);border-radius:99px;padding:6px 14px}
blockquote{margin-top:34px;font-family:var(--quote);font-style:italic;font-size:27px;line-height:1.5;color:#efe6d4;
  padding-left:28px;border-left:2px solid var(--accent)}
/* ---- tổng kết bài học ---- */
.lessons{display:grid;grid-template-columns:repeat(5,1fr);gap:20px}
.ls{background:rgba(255,255,255,.05);border:1px solid var(--line);border-radius:14px;padding:22px 22px 26px;min-height:250px}
.ls-n{font-size:14px;letter-spacing:.22em;text-transform:uppercase;color:#c9b48a}
.ls-h{font-size:27px;font-weight:600;margin:10px 0 10px;line-height:1.15;color:#f0e4c8}
.ls-t{font-size:17px;line-height:1.45;color:#cfc8ba}
/* ---- cảm ơn ---- */
.t-thanks{padding:0}
.thanks{position:absolute!important;left:110px;right:110px;top:110px;bottom:120px;display:flex;flex-direction:column;justify-content:center;max-width:1100px}
.thanks h1{font-size:84px;font-weight:500;line-height:1.05;margin-bottom:24px}
.thanks>p{font-size:23px;color:#e0d8c9;max-width:960px}
.thanks>p+p{margin-top:12px}
.groups{margin-top:36px;display:grid;gap:22px}
.tg h3{font-size:15px;letter-spacing:.28em;text-transform:uppercase;color:var(--accent);font-weight:600;margin-bottom:6px}
.tg p{font-size:22px;color:#efe6d4}
.sign{margin-top:40px;font-family:var(--quote);font-style:italic;font-size:26px;color:#d9c49a}
.fig img{display:block}
/* ---- chế độ trình chiếu ---- */
body.present{padding:0;overflow:hidden;background:#000}
body.present .bar{display:none}
body.present #deck{padding:0;gap:0;height:100vh;justify-content:center}
body.present .page{display:none;box-shadow:none;border-radius:0}
body.present .page.on{display:block}
body.embed{background:transparent}body.embed .page{background:#07080b}
body.single{padding:0;background:#000}body.single .bar{display:none}body.single #deck{padding:0}
body.single .page{box-shadow:none;border-radius:0}
/* ---- in / PDF: đúng khổ 32 x 22 cm ---- */
@page{size:320mm 220mm;margin:0}
@media print{
  html,body{background:#000;padding:0}
  .bar{display:none}
  #deck{display:block;padding:0}
  .page{width:320mm;height:220mm;box-shadow:none;border-radius:0;break-after:page;page-break-after:always;overflow:hidden}
  .page:last-child{break-after:auto;page-break-after:auto}
  .slide{transform:none;zoom:.755906}   /* zoom (không phải transform) để Chrome không cắt trang theo khổ chưa thu nhỏ */
  .page{break-inside:avoid}
  *{-webkit-print-color-adjust:exact;print-color-adjust:exact}
  .shade,.card,.sum,.it{backdrop-filter:none!important}
}
'''

JS = r'''
(function(){
  var pages=[].slice.call(document.querySelectorAll('.page'));
  var printing=location.search.indexOf('print')>=0;
  var one=/[?&]s=(\d+)/.exec(location.search);   // ?s=5 : chỉ hiện slide 5 (để nhúng / chụp ảnh)
  if(one){document.body.classList.add('single');pages.forEach(function(p,k){if(k!==+one[1]-1)p.remove()});
    pages=[].slice.call(document.querySelectorAll('.page'));}
  // ?ch=K : chỉ các slide của chương K, trình chiếu vừa khung (nhúng trong trang Giải mã của web)
  var chm=/[?&]ch=([\w-]+)/.exec(location.search), embed=!!chm;
  if(embed){document.body.classList.add('present','embed');pages.forEach(function(p){if(p.getAttribute('data-ch')!==chm[1])p.remove()});
    pages=[].slice.call(document.querySelectorAll('.page'));}
  function fit(){
    if(printing) return;
    var pres=document.body.classList.contains('present');
    var w=innerWidth*(pres?1:.94), h=(innerHeight-(pres?0:56))*(pres?1:.9);
    var s=Math.min(w/1600,h/1100);
    if(!pres) s=Math.min(s*1.25,w/1600);   // khi cuộn thì ưu tiên chiều ngang
    document.documentElement.style.setProperty('--s',s.toFixed(4));
  }
  fit(); addEventListener('resize',fit);
  if(printing){ document.querySelectorAll('img').forEach(function(i){i.loading='eager'}); return; }
  var cur=0;
  function show(i){cur=Math.max(0,Math.min(pages.length-1,i));
    pages.forEach(function(p,k){p.classList.toggle('on',k===cur)});
    if(embed&&parent!==window) parent.postMessage({gm:'pos',i:cur,n:pages.length},'*');}
  if(embed){
    show(0);
    addEventListener('message',function(e){var d=e.data||{}; if(d.gm==='go')show(cur+d.d); if(d.gm==='to')show(d.i);});
    addEventListener('keydown',function(e){
      if(['ArrowRight','ArrowDown','PageDown',' '].indexOf(e.key)>=0){show(cur+1);e.preventDefault()}
      if(['ArrowLeft','ArrowUp','PageUp'].indexOf(e.key)>=0){show(cur-1);e.preventDefault()}
      if(e.key==='Escape'&&parent!==window) parent.postMessage({gm:'close'},'*');
    });
    document.getElementById('deck').addEventListener('click',function(e){show(cur+(e.clientX>innerWidth/2?1:-1));});
    var tx=null;
    addEventListener('touchstart',function(e){tx=e.touches[0].clientX},{passive:true});
    addEventListener('touchend',function(e){if(tx==null)return;var d=e.changedTouches[0].clientX-tx;tx=null;if(Math.abs(d)>40)show(cur+(d<0?1:-1));},{passive:true});
    return;
  }
  function visible(){var best=0,bd=1e9;pages.forEach(function(p,k){var d=Math.abs(p.getBoundingClientRect().top-60);if(d<bd){bd=d;best=k}});return best}
  function toggle(){
    var on=!document.body.classList.contains('present');
    if(on){cur=visible();document.body.classList.add('present');show(cur);
      if(document.documentElement.requestFullscreen) document.documentElement.requestFullscreen().catch(function(){});}
    else{document.body.classList.remove('present');pages.forEach(function(p){p.classList.remove('on')});
      if(document.fullscreenElement) document.exitFullscreen();
      setTimeout(function(){pages[cur].scrollIntoView()},50);}
    fit();
  }
  document.getElementById('present').onclick=toggle;
  document.addEventListener('fullscreenchange',function(){ if(!document.fullscreenElement&&document.body.classList.contains('present')) toggle(); });
  addEventListener('keydown',function(e){
    if(e.key==='p'||e.key==='P'){toggle();return}
    if(!document.body.classList.contains('present')) return;
    if(['ArrowRight','ArrowDown','PageDown',' '].indexOf(e.key)>=0){show(cur+1);e.preventDefault()}
    if(['ArrowLeft','ArrowUp','PageUp'].indexOf(e.key)>=0){show(cur-1);e.preventDefault()}
    if(e.key==='Home')show(0); if(e.key==='End')show(pages.length-1);
    if(e.key==='Escape')toggle();
  });
  document.getElementById('deck').addEventListener('click',function(e){
    if(!document.body.classList.contains('present'))return;
    show(cur+(e.clientX>innerWidth/2?1:-1));
  });
})();
'''

if __name__ == '__main__':
    build(no_pdf='--no-pdf' in sys.argv)
