"""Dựng lại từng trang đôi của bản dàn trang (PDF) thành HTML: chữ, ảnh, mảng màu nằm đúng vị trí.

Mỗi trang đôi là một <section class="spread"> có tỉ lệ đúng khổ sách; mọi phần tử định vị bằng %
(và cỡ chữ theo cqw = % bề ngang trang đôi), nên co giãn theo màn hình mà vẫn giữ bố cục.
Trên điện thoại (CSS), các phần tử thôi định vị tuyệt đối và xếp lần lượt theo từng trang:
hình của trang rồi chữ của trang đó, cỡ chữ dễ đọc.
"""
import html
import json
import math
import os
import numpy as np
import pymupdf

_ATLAS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'site', 'img', 'motion', 'atlas.json')
MOTION_ATLAS = json.load(open(_ATLAS)) if os.path.exists(_ATLAS) else {}   # tools/motion_maps.py
FONT_CLASS = (('aptima', 'f-ap'), ('aphrodite', 'f-aph'), ('lora', 'f-lo'), ('roboto', 'f-ro'), ('minion', 'f-mi'))


def _font_class(name):
    n = name.lower()
    return next((c for k, c in FONT_CLASS if k in n), 'f-ap')


def _hex(c):
    return '#%06x' % c


class SpreadBuilder:
    def __init__(self, pdf_path, placements, img_url, used):
        self.doc = pymupdf.open(pdf_path)
        self.by_xref = {}
        for p in placements:
            self.by_xref.setdefault(p['xref'], p)
        self.img_url = img_url      # hàm: tên file ảnh -> URL (tuỳ bản web / artifact / WordPress)
        self.used = used            # tập file ảnh đã dùng (để chép đi)
        # ảnh giấy nền = ảnh lặp lại trên rất nhiều trang (trang nền InDesign)
        cnt = {}
        for pg in self.doc:
            for x in {i['xref'] for i in pg.get_image_info(xrefs=True)}:
                cnt[x] = cnt.get(x, 0) + 1
        self.paper = {x for x, n in cnt.items() if n > 0.3 * self.doc.page_count}
        self.vec_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'site', 'img', 'vec')
        self.vec_seen = {}
        self.pdf_path = pdf_path
        self.notext = None          # bản PDF đã xoá hết chữ (để thử chữ có thật sự hiện không), mở khi cần
        self.notext_done = set()
        self.kept = 0               # số dòng giữ lại nhờ kiểm tra render (thống kê)

    def _visible(self, pno, bbox):
        """Dòng chữ có thật sự nhìn thấy trong PDF không: render vùng của dòng khi có chữ và khi đã xoá hết chữ,
        đếm điểm ảnh khác hẳn nhau. Ảnh vẽ sau có khung chữ nhật trùm lên chữ nhưng nền trong suốt (nhân vật tách nền)
        thì chữ vẫn hiện -> phải giữ; ảnh đặc che thật thì hai bản giống nhau -> bỏ."""
        if self.notext is None:
            self.notext = pymupdf.open(self.pdf_path)
        p2 = self.notext[pno]
        if pno not in self.notext_done:
            p2.add_redact_annot(p2.rect)
            p2.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                                text=pymupdf.PDF_REDACT_TEXT_REMOVE)
            self.notext_done.add(pno)
        clip = pymupdf.Rect(bbox) & self.doc[pno].rect
        if clip.is_empty:
            return False
        m = pymupdf.Matrix(3, 3)
        a = self.doc[pno].get_pixmap(matrix=m, clip=clip, alpha=False)
        b = p2.get_pixmap(matrix=m, clip=clip, alpha=False)
        if a.width != b.width or a.height != b.height or not a.width * a.height:
            return False
        sa = np.frombuffer(a.samples, np.uint8).reshape(a.height, a.width, a.n).astype(np.int16)
        sb_ = np.frombuffer(b.samples, np.uint8).reshape(b.height, b.width, b.n).astype(np.int16)
        return float((np.abs(sa - sb_).max(axis=2) > 50).mean()) > 0.02

    def _vector(self, d):
        """Hình vector nhỏ của PDF (icon chân trang...) -> file SVG dùng chung site/img/vec/<md5>.svg (chỉ hình,
        màu tô bằng CSS: background + mask), các trang có cùng hình dùng lại một file. Trả về URL hoặc None."""
        r = d['rect']
        f = lambda v: f'{v:.2f}'.rstrip('0').rstrip('.')
        P = lambda p: f'{f(p.x - r.x0)} {f(p.y - r.y0)}'
        out, cur = [], None
        for it in d['items']:
            k = it[0]
            if k == 'l':
                if cur is None or abs(it[1].x - cur.x) + abs(it[1].y - cur.y) > 1e-3:
                    out.append('M' + P(it[1]))
                out.append('L' + P(it[2]))
                cur = it[2]
            elif k == 'c':
                if cur is None or abs(it[1].x - cur.x) + abs(it[1].y - cur.y) > 1e-3:
                    out.append('M' + P(it[1]))
                out.append('C' + ' '.join(P(q) for q in it[2:5]))
                cur = it[4]
            elif k == 're':
                q = it[1]
                out.append(f'M{f(q.x0 - r.x0)} {f(q.y0 - r.y0)}H{f(q.x1 - r.x0)}V{f(q.y1 - r.y0)}H{f(q.x0 - r.x0)}Z')
                cur = None
            elif k == 'qu':
                q = it[1]
                out.append('M' + P(q.ul) + 'L' + P(q.ur) + 'L' + P(q.lr) + 'L' + P(q.ll) + 'Z')
                cur = None
        if not out:
            return None
        if d.get('closePath'):
            out.append('Z')
        rule = ' fill-rule="evenodd"' if d.get('even_odd') else ''
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {f(r.width)} {f(r.height)}" preserveAspectRatio="none">'
               f'<path{rule} d="{"".join(out)}"/></svg>')
        if svg not in self.vec_seen:
            import hashlib
            name = 'vec/' + hashlib.md5(svg.encode()).hexdigest()[:12] + '.svg'
            os.makedirs(self.vec_dir, exist_ok=True)
            fp = os.path.join(self.vec_dir, os.path.basename(name))
            if not os.path.exists(fp):
                open(fp, 'w', encoding='utf8').write(svg)
            self.vec_seen[svg] = name
        name = self.vec_seen[svg]
        self.used.add(name)
        return self.img_url(name)

    # ------------------------------------------------------------------
    def spread(self, pno):
        page = self.doc[pno]
        W, H = page.rect.width, page.rect.height
        half_w = W / 2
        X = lambda v: round(v / W * 100, 3)      # % theo chiều ngang
        Y = lambda v: round(v / H * 100, 3)      # % theo chiều dọc
        C = lambda v: round(v / W * 100, 4)      # cqw (cỡ chữ, chiều cao dòng)
        items = []   # (nửa trang, y, html)

        # thứ tự vẽ của PDF cho ảnh + mảng màu -> z-index (mảng màu có thể phủ lên ảnh giấy, vd trang tên chương)
        log = page.get_bboxlog()
        img_pi = [i for i, (t, _) in enumerate(log) if t in ('fill-image', 'fill-imgmask')]
        paths = [(i, r) for i, (t, r) in enumerate(log) if t == 'fill-path']
        infos = page.get_image_info(xrefs=True)
        if len(img_pi) != len(infos):
            img_pi = list(range(len(infos)))
        fills = []

        # mảng màu lớn (nền trang mở chương...) + hình vector nhỏ (icon lợn rừng / quạ ở chân trang)
        for d in page.get_drawings():
            fill, r = d.get('fill'), d['rect']
            if fill and r.width * r.height < 0.01 * W * H and r.width > 0.5 and r.height > 0.5:
                url = self._vector(d)
                if url:
                    rgb = '#%02x%02x%02x' % tuple(round(c * 255) for c in fill)
                    op = d.get('fill_opacity', 1) or 1
                    pi = next((k for k, (i, b) in enumerate(paths) if max(abs(b[0] - r.x0), abs(b[1] - r.y0),
                                                                           abs(b[2] - r.x1), abs(b[3] - r.y1)) < 1.5), None)
                    pi = paths.pop(pi)[0] if pi is not None else -1
                    m = f'url({url}) 0 0/100% 100% no-repeat'
                    fills.append((pi, f'<div class="sp-el sp-vec" style="--x:{X(r.x0)};--y:{Y(r.y0)};--w:{X(r.width)};'
                                      f'--h:{Y(r.height)};background:{rgb};opacity:{op:.3f};-webkit-mask:{m};mask:{m};'
                                      f'z-index:{{z}}"></div>'))
                continue
            if not fill or r.width * r.height < 0.01 * W * H:
                continue
            if min(fill) > 0.97:   # nền trắng = giấy, bỏ
                continue
            rgb = '#%02x%02x%02x' % tuple(round(c * 255) for c in fill)
            op = d.get('fill_opacity', 1) or 1
            pi = next((k for k, (i, b) in enumerate(paths) if max(abs(b[0] - r.x0), abs(b[1] - r.y0),
                                                                   abs(b[2] - r.x1), abs(b[3] - r.y1)) < 1.5), None)
            pi = paths.pop(pi)[0] if pi is not None else -1
            fills.append((pi, f'<div class="sp-el sp-fill" style="--x:{X(r.x0)};--y:{Y(r.y0)};--w:{X(r.width)};'
                              f'--h:{Y(r.height)};background:{rgb};opacity:{op:.3f};z-index:{{z}}"></div>'))
        order = sorted(set([pi for pi, _ in fills] + img_pi))
        rank = {pi: k + 1 for k, pi in enumerate(order)}   # < 100: chữ (.sp-ln z 100) luôn ở trên
        for pi, h in fills:
            items.append((0, -1, h.replace('{z}', str(rank[pi]))))

        # ảnh (thứ tự vẽ trong PDF = thứ tự chồng lớp)
        for z, info in enumerate(infos):
            p = self.by_xref.get(info['xref'])
            if not p or not p.get('pageimg'):
                continue
            # transform (a,b,c,d,e,f): trục ngang của ảnh -> (a,b), trục dọc -> (c,d), góc ảnh -> (e,f).
            # Khung = ảnh chưa xoay đặt quanh tâm, rồi xoay bằng CSS; bbox của PDF chỉ là hình bao sau khi xoay
            # (đặt ảnh xoay vào bbox thì ảnh bị kéo giãn, tràn đè lên chữ).
            a, b, c, d, e, f = info['transform']
            x0, y0, x1, y1 = info['bbox']
            iw_pt, ih_pt = math.hypot(a, b), math.hypot(c, d)
            ang = math.degrees(math.atan2(b, a))
            mirror = a * d - b * c < 0        # một trục bị lật
            if abs(ang) < 0.05:
                ang, flip = 0.0, ['scaleY(-1)'] if d < 0 else []
            elif abs(abs(ang) - 180) < 0.05:  # a < 0: lật ngang (thêm lật dọc nếu d < 0, như trước)
                ang, flip = 0.0, ['scaleX(-1)'] + (['scaleY(-1)'] if d < 0 else [])
            else:
                flip = ['scaleY(-1)'] if mirror else []
            cx, cy = e + (a + c) / 2, f + (b + d) / 2
            x0, y0, x1, y1 = cx - iw_pt / 2, cy - ih_pt / 2, cx + iw_pt / 2, cy + ih_pt / 2
            # transform-origin ghi thẳng: chế độ Đọc đặt gốc 50% 100% cho ảnh tách nền "thở" -> ảnh xoay lệch khỏi chỗ
            rot = f';transform:rotate({ang:.3f}deg);transform-origin:50% 50%' if ang else ''
            fn, iw, ih = p['pageimg']
            self.used.add(fn)
            tf = f' style="transform:{" ".join(flip)}"' if flip else ''
            half = 0 if cx < half_w else 1
            # loại ảnh cho chuyển động ở chế độ Đọc: ảnh tách nền nổi theo chuột, ảnh lớn phóng chậm
            kind = ' cut' if p.get('kind') == 'cutout' else (' big' if (x1 - x0) * (y1 - y0) > 0.15 * half_w * H else '')
            # bản đồ chuyển động (tools/motion_maps.py): ảnh "sống" nhẹ ở chế độ Đọc
            motion = ''
            at = MOTION_ATLAS.get(os.path.basename(fn)) if kind == ' big' else None
            if at:   # [file atlas, y, cao, cao atlas]: vùng bản đồ của ảnh này trong atlas
                self.used.add('motion/' + at[0])
                motion = f' data-motion="{self.img_url("motion/" + at[0])}" data-mrect="{at[1] / at[3]:.5f},{at[2] / at[3]:.5f}"'
            items.append((half, y0, f'<div class="sp-el sp-img{kind}"{motion} style="--x:{X(x0)};--y:{Y(y0)};--w:{X(x1 - x0)};'
                                    f'--h:{Y(y1 - y0)};z-index:{rank[img_pi[z]]}{rot}"><img src="{self.img_url(fn)}" width="{iw}" '
                                    f'height="{ih}" alt="" loading="lazy" decoding="async"{tf}></div>'))

        # chữ bị ảnh / mảng màu vẽ SAU che kín thì PDF không hiện (vd tên tác giả chữ trắng ở trang nền) -> bỏ
        texts = [(i, pymupdf.Rect(r)) for i, (t, r) in enumerate(log) if t.endswith('text')]
        covers = [(i, pymupdf.Rect(r)) for i, (t, r) in enumerate(log) if t in ('fill-image', 'fill-imgmask', 'fill-path')]

        paper_pi = {img_pi[k] for k, info in enumerate(infos) if info['xref'] in self.paper}

        def hidden(bbox, white=False):
            lb = pymupdf.Rect(bbox)
            mine = [i for i, r in texts if (r & lb).get_area() > 0.5 * min(r.get_area(), lb.get_area()) > 0]
            if not mine:
                return False
            last = max(mine)
            # chữ trắng vẽ ngay trên giấy nền (chưa có gì khác bên dưới): trắng trên giấy = vô hình (tên tác giả ở trang nền)
            if white and all(i in paper_pi or log[i][0].endswith('text') for i in range(min(mine))):
                return True
            # chữ trắng nằm dưới ảnh vẽ sau (dù chỉ che một phần): trên giấy gần như vô hình, web lại đặt chữ lên trên ảnh
            if not any(i > last and (r.contains(lb + (2, 2, -2, -2)) or (white and r.intersects(lb))) for i, r in covers):
                return False
            if white:
                return True
            # chữ thường nằm trong khung chữ nhật của ảnh / mảng vẽ sau: khung đó có thể trong suốt (nhân vật tách nền
            # đặt cạnh cột chữ) -> chỉ bỏ khi render PDF cho thấy chữ thật sự bị che
            if self._visible(pno, bbox):
                self.kept += 1
                return False
            return True

        # chữ: từng dòng đúng vị trí; trên điện thoại các dòng nối lại thành đoạn
        for blk in page.get_text('dict')['blocks']:
            if blk.get('type') != 0:
                continue
            lines = [l for l in blk['lines'] if ''.join(s['text'] for s in l['spans']).strip()
                     and abs(l['dir'][0] - 1) < 0.01 and not hidden(l['bbox'], all(s['color'] == 0xffffff for s in l['spans'] if s['text'].strip()))]
            if not lines:
                continue
            bx0 = min(l['bbox'][0] for l in lines)
            bx1 = max(l['bbox'][2] for l in lines)
            bw = bx1 - bx0
            out = []
            for i, l in enumerate(lines):
                x0, y0, x1, y1 = l['bbox']
                spans = [s for s in l['spans'] if s['text']]
                main = max(spans, key=lambda s: len(s['text']))
                size = main['size']
                nxt = lines[i + 1] if i + 1 < len(lines) else None
                full = (x1 - x0) >= 0.96 * bw
                cont = nxt is not None and abs(nxt['bbox'][0] - x0) < 3 and full
                cls = ['sp-ln', _font_class(main['font'])]
                if cont:
                    cls.append('j')         # dòng giữa đoạn: căn đều hai bên như bản in
                else:
                    cls.append('pe')        # cuối đoạn (xuống dòng khi đọc trên điện thoại)
                if main['flags'] & 2:
                    cls.append('it')
                if main['flags'] & 16:
                    cls.append('bd')
                parts = []
                for s in spans:
                    t = html.escape(s['text'])
                    st = []
                    if abs(s['size'] - size) > 0.3:
                        st.append(f'font-size:calc({C(s["size"])}cqw*var(--k,1))')   # --k: dòng dàn ở cỡ lớn rồi thu nhỏ (style.css)
                    if s['color'] != main['color']:
                        st.append(f'color:{_hex(s["color"])}')
                    sc = []
                    if _font_class(s['font']) != _font_class(main['font']):
                        sc.append(_font_class(s['font']))
                    if (s['flags'] & 2) != (main['flags'] & 2):
                        sc.append('it' if s['flags'] & 2 else 'nit')
                    if st or sc:
                        t = f'<span class="{" ".join(sc)}" style="{";".join(st)}">{t}</span>'
                    parts.append(t)
                color = '' if main['color'] in (0, 0x231f20, 0x1d1d1b) else f';color:{_hex(main["color"])}'
                out.append(f'<span class="{" ".join(cls)}" style="--x:{X(x0)};--y:{Y(y0)};--w:{X(x1 - x0)};'
                           f'--h:{Y(y1 - y0)};--s:{C(size)};--lh:{C(y1 - y0)}{color}">{"".join(parts)} </span>')
            bx = blk['bbox']
            half = 0 if (bx[0] + bx[2]) / 2 < half_w else 1
            items.append((half, bx[1], f'<div class="sp-blk">{"".join(out)}</div>'))

        # thứ tự trong HTML: trang trái rồi trang phải, trên xuống dưới (thứ tự đọc trên điện thoại)
        items.sort(key=lambda t: (t[0], t[1]))
        body, cur = [], 0
        for half, _, h in items:
            if half != cur:
                body.append('<div class="sp-break"></div>')
                cur = half
            body.append(h)
        return (f'<section class="spread" data-page="{pno + 1}" style="--ar:{W:.2f}/{H:.2f}">'
                + ''.join(body) + '</section>')

    def chapter(self, first_page, last_page):
        return '\n'.join(self.spread(p) for p in range(first_page, last_page + 1))
