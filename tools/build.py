"""Dựng trang web tĩnh của sách từ các file chương .docx + manifest ảnh.

    python tools/extract_book.py   # (khi dàn trang có ảnh mới)
    python tools/build.py          # tạo lại site/
    python -m http.server 8000 -d site   # xem thử: http://localhost:8000

Thêm chương mới: thêm một dòng vào tools/chapters.json rồi chạy lại build.
"""
import html, json, os, re, shutil, time, unicodedata
import docx

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.dirname(HERE)
SITE = os.path.join(WEB, 'site')
CFG = json.load(open(os.path.join(HERE, 'chapters.json'), encoding='utf8'))
BOOK = CFG['book']
MANIFEST = os.path.join(HERE, '.cache', 'manifest.json')
# 'web' = site/ cho hosting thường (URL gọn /chuong/1/);
# 'artifact' = artifact/ để đăng lên claude.ai (đường dẫn tương đối, mỗi ảnh một cỡ)
TARGET = 'web'
OUT = SITE
USED = set()
ART_MAX_W = 1600


def u_img(f):
    if TARGET == 'wp':   # công cụ "Nhập sách" của theme thay bằng địa chỉ ảnh trong Thư viện Media
        return '{{img:%s}}' % f
    return ('/img/' if TARGET == 'web' else 'img/') + f


def u_ch(n):
    return f'/chuong/{n}/' if TARGET == 'web' else f'chuong-{n}.html'


def u_home(anchor=''):
    return '/' + anchor if TARGET == 'web' else 'index.html' + anchor


def u_asset(f):
    return ('/assets/' if TARGET == 'web' else 'assets/') + f


ASSET_V = time.strftime('%y%m%d%H%M')   # gắn vào JS/CSS để trình duyệt (nhất là điện thoại) không dùng bản cũ trong bộ nhớ đệm


def u_assetv(f):
    return u_asset(f) + '?v=' + ASSET_V


def u_model(f):
    return ('/models/' if TARGET == 'web' else 'models/') + f


def u_page(name):
    """Trang phụ: doc-thu (đọc thử 5 phút), nhan-vat (thiết kế nhân vật), giai-ma (giải mã)."""
    return f'/{name}/' if TARGET == 'web' else f'{name}.html'


def site_nav(home=False):
    """Thanh điều hướng chung của trang chủ và các trang phụ."""
    a = (lambda x: x) if home else (lambda x: u_home(x))
    return (f'<nav><a href="{a("#muc-luc")}">Mục lục</a><a href="{u_page("doc-thu")}">Đọc thử</a>'
            f'<a href="{u_page("nhan-vat")}">Nhân vật</a><a href="{u_page("giai-ma")}">Giải mã</a>'
            f'<a href="{u_page("art")}">Art</a><a href="{a("#lien-he")}">Liên hệ</a>'
            + ('<a href="#" id="continue-link" hidden>Đọc tiếp</a>' if home else '') + '</nav>')


DECODE_CFG = os.path.join(HERE, 'giai_ma.json')


def decode_data():
    """Nội dung mục Giải mã (tools/giai_ma.json) — tác giả cập nhật dần; trống thì hiện 'Đang cập nhật'."""
    d = json.load(open(DECODE_CFG, encoding='utf8')) if os.path.exists(DECODE_CFG) else {}
    d.setdefault('lead', '')
    d.setdefault('note', 'Nội dung đang được cập nhật.')
    d['items'] = [it for it in d.get('items', []) if it.get('title') or it.get('text')]
    return d


def decode_html():
    """Trang chủ: mục Giải mã (dẫn tới giai-ma.html)."""
    d = decode_data()
    meta = 'Ẩn ý · biểu tượng · nguyên mẫu'
    d['lead'] = d['lead'] or 'Ẩn ý, biểu tượng và những con người thật phía sau từng chương của Dwarf in Wonderland.'
    return (f'<section class="decode" id="giai-ma"><div class="sec-head"><h2>Giải mã</h2><span>{meta}</span></div>'
            f'<p class="dc-lead">{html.escape(d["lead"])}</p>'
            f'<a class="btn" href="{u_page("giai-ma")}">Vào mục Giải mã</a></section>')


GM_DIR = os.path.join(WEB, 'giai_ma_slide')   # bộ slide giải mã (tools/build_giai_ma_slide.py)


def u_gm(f=''):
    return ('/giai-ma-slide/' if TARGET == 'web' else 'giai-ma-slide/') + f


def build_decode(chapters=(), info=None, placements=()):
    """Trang "Giải mã": cây Yggdrasil bằng hạt sáng ở giữa, các chương là những tấm kính bay quanh
    (tranh bìa chương); bấm một tấm -> các slide giải mã của chương đó (bộ slide giai_ma_slide, chế độ ?ch=K)."""
    deck = os.path.join(GM_DIR, 'index.html')
    if not os.path.exists(deck):
        print('Giải mã: chưa có giai_ma_slide/index.html')
        return
    dst = os.path.join(OUT, 'giai-ma-slide')
    shutil.rmtree(dst, ignore_errors=True)
    os.makedirs(dst)
    for f in ('index.html', 'img', 'fonts', 'Giai-ma-Dwarf-in-Wonderland.pdf'):
        src = os.path.join(GM_DIR, f)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(dst, f))
        elif os.path.exists(src):
            shutil.copy2(src, os.path.join(dst, f))
    data = json.load(open(os.path.join(GM_DIR, 'noi_dung.json'), encoding='utf8'))
    themes = data['themes']
    count = {}
    for sl in data['slides']:
        k = str(sl.get('ch', 'x'))
        count[k] = count.get(k, 0) + 1

    def pick(im):
        if not im:
            return ''
        fs = img_files(im)
        f = next((x for x in fs if x[1] >= 1000), fs[-1])
        USED.update(x[0] for x in fs)
        return u_img(f[0])

    items = []
    front = [p for p in placements if p.get('chapter') is None and p.get('kind') in ('full', 'inline')]
    if count.get('x'):
        items.append({'key': 'x', 'slug': 'tong-quan', 'label': 'Tổng quan', 'title': 'Bức tranh toàn cảnh',
                      'en': 'The whole picture', 'realm': 'Giải mã · Tổng quan', 'accent': themes['x']['accent'],
                      'bg': themes['x']['bg'], 'img': pick(front[0] if front else None), 'n': count['x']})
    for ch in chapters:
        k = str(ch['n'])
        if k not in themes or not count.get(k):
            continue
        cv = chapter_cover(ch, placements, (info or {}).get(ch['n'], {}).get('hero'))
        items.append({'key': k, 'slug': f'chuong-{k}', 'label': ch['label'], 'title': ch['title'],
                      'en': ch.get('title_en', ''), 'realm': themes[k]['name'], 'accent': themes[k]['accent'],
                      'bg': themes[k]['bg'], 'img': pick(cv), 'n': count[k]})
    gm = {'deck': u_gm('index.html'), 'pdf': u_gm('Giai-ma-Dwarf-in-Wonderland.pdf'), 'items': items}
    body = f'''
<canvas id="gm-gl" aria-hidden="true"></canvas>
<header class="bar bar-home-page gm-bar">
  <a class="brand" href="{u_home()}">{html.escape(BOOK['title'])}</a>
  {site_nav()}
</header>
<div class="gm-head">
  <p class="gm-k">{html.escape(BOOK['title'])} · Giải mã</p>
  <h1>Giải mã</h1>
  <p class="gm-lead">Ẩn ý, biểu tượng và những con người thật phía sau từng chương — xoay quanh cây thế giới Yggdrasil.</p>
</div>
<div class="gm-pager"><button id="gm-prev" aria-label="Chương trước">&lt;&lt;</button><span id="gm-pager-t">—</span><button id="gm-next" aria-label="Chương sau">&gt;&gt;</button></div>
<aside class="gm-index">
  <p class="gm-index-h">Chín cõi của Yggdrasil</p>
  <ol id="gm-list"></ol>
  <p class="gm-hint">Kéo · lăn chuột · ← → để xoay · bấm tấm kính để mở giải mã</p>
  <a class="gm-pdf" href="{gm['pdf']}" download>Tải bản PDF (32 × 22 cm)</a>
</aside>
<div class="gm-cap"><span id="gm-cap-k"></span><span id="gm-cap-t"></span></div>
<section class="gm-view" id="gm-view" hidden>
  <div class="gm-v-bar">
    <div class="gm-v-h"><span id="gm-v-k"></span><b id="gm-v-t"></b></div>
    <div class="gm-v-nav"><span id="gm-v-n"></span><span class="gm-v-hint">cuộn để đọc</span></div>
    <button class="gm-v-x" id="gm-v-x" aria-label="Đóng">Đóng ✕</button>
  </div>
  <iframe id="gm-frame" title="Slide giải mã" src="about:blank"></iframe>
</section>
<noscript><p class="gm-nojs">Trang cần JavaScript và WebGL — <a href="{gm['deck']}">xem bộ slide giải mã</a>.</p></noscript>
'''
    rel = '' if TARGET == 'web' else './'
    imports = {'three': rel + u_asset('vendor/three/build/three.module.min.js'),
               'three/addons/': rel + u_asset('vendor/three/examples/jsm/')}
    scripts = (f'<script>window.GM={json.dumps(gm, ensure_ascii=False)};</script>'
               f'<script type="importmap">{json.dumps({"imports": imports})}</script>'
               f'<script type="module" src="{u_assetv("giai-ma.js")}"></script>')
    head = f'<link rel="stylesheet" href="{u_assetv("giai-ma.css")}">'
    out = page(f'Giải mã — {BOOK["title"]}', body, 'gm-page gm-loading', head, scripts)
    write_page('giai-ma', u_page('giai-ma'), out)
    print('Giải mã:', len(items), 'tấm kính,', sum(count.values()), 'slide')


ART_DIR = os.path.join(WEB, 'art_web')   # tools/make_art.py


def build_art():
    """Trang "Art": toàn bộ tranh trong thư mục art (lưới ảnh, bấm để xem lớn)."""
    meta = os.path.join(ART_DIR, 'art.json')
    if not os.path.exists(meta):
        print('Art: chưa có art_web/art.json (chạy tools/make_art.py)')
        return
    items = json.load(open(meta, encoding='utf8'))['items']
    dst = os.path.join(OUT, 'art')
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(ART_DIR, dst, ignore=shutil.ignore_patterns('art.json'))
    base = '/art/' if TARGET == 'web' else 'art/'
    tiles = ''.join(
        f'<a class="art-it" href="{base}f/{it["f"]}" data-i="{k}" data-w="{it["w"]}" data-h="{it["h"]}" style="--r:{it["w"] / it["h"]:.4f}">'
        f'<img src="{base}t/{it["f"]}" width="{it["w"]}" height="{it["h"]}" alt="Tranh {k + 1}" loading="{"eager" if k < 8 else "lazy"}" decoding="async"></a>'
        for k, it in enumerate(items))
    body = f'''
<header class="bar bar-home-page solid">
  <a class="brand" href="{u_home()}">{html.escape(BOOK['title'])}</a>
  {site_nav()}
</header>
<main class="art-page-in">
  <div class="art-head">
    <div class="dc-kicker">{html.escape(BOOK['title'])}</div>
    <h1>Art</h1>
    <p class="art-lead">{len(items)} bức tranh minh hoạ 3D của truyện, theo thứ tự từ Prologue tới Hồi Kết. Bấm vào một bức để xem lớn.</p>
  </div>
  <div class="art-grid" id="art-grid">{tiles}</div>
</main>
<div class="art-lb" id="art-lb" hidden>
  <img id="art-lb-img" alt="">
  <button class="art-lb-b prev" id="art-prev" aria-label="Tranh trước">‹</button>
  <button class="art-lb-b next" id="art-next" aria-label="Tranh sau">›</button>
  <div class="art-lb-bar"><span id="art-lb-n"></span><button id="art-lb-x" aria-label="Đóng">Đóng ✕</button></div>
</div>
'''
    head = f'<link rel="stylesheet" href="{u_assetv("art.css")}">'
    out = page(f'Art — {BOOK["title"]}', body, 'art-page', head, f'<script src="{u_assetv("art.js")}" defer></script>')
    write_page('art', u_page('art'), out)
    print('Art:', len(items), 'tranh')


CHARS_CFG = os.path.join(HERE, 'chars', 'characters.json')
CHARS_DIR = os.path.join(WEB, 'src', 'models', 'chars')


def characters():
    """Nhân vật đã có ảnh xoay 360° (tools/chars/render_turntable.py + pack_turntable.py -> src/models/chars/<key>/),
    kèm màu chương và ảnh đại diện."""
    if not os.path.exists(CHARS_CFG):
        return []
    acc = {str(c['n']): c['accent'] for c in CFG['chapters']}
    out = []
    for c in json.load(open(CHARS_CFG, encoding='utf8'))['characters']:
        meta = os.path.join(CHARS_DIR, c['key'], 'meta.json')
        if not os.path.exists(meta):
            continue
        m = json.load(open(meta))
        v = 2 if 'd' in m else 1   # 2: bộ 72 góc d_/m_/z_ (camera quay quanh); 1: bộ 36 góc cũ s_/l_ (v43)
        if v == 1:
            print('  còn dùng ảnh xoay cũ (36 góc):', c['key'])
        thumb =os.path.exists(os.path.join(CHARS_DIR, c['key'] + '.webp'))
        out.append({'key': c['key'], 'name': c['name'], 'sub': c.get('sub', ''), 'chapter': c['chapter'],
                    'desc': c.get('desc', ''), 'accent': acc.get(str(c.get('ch')), '#c9b48a'),
                    'base': u_model(f'chars/{c["key"]}/'), 'n': m['n'], 'w': m['w'], 'h': m['h'], 'v': v,
                    'thumb': u_model(f'chars/{c["key"]}.webp') if thumb else ''})
    return out


SVG_FB = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 8h3V4h-3a4 4 0 0 0-4 4v2H8v4h2v8h4v-8h3l1-4h-4V8.5c0-.3.2-.5.5-.5z"/></svg>'
SVG_IG = ('<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8">'
          '<rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4.2"/><circle cx="17.4" cy="6.6" r="1" fill="currentColor" stroke="none"/></svg>')
SVG_TEL = ('<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round">'
           '<path d="M5 3h3.5l2 5-2.5 1.5a11 11 0 0 0 6.5 6.5L16 13.5l5 2V19a2 2 0 0 1-2 2A16 16 0 0 1 3 5a2 2 0 0 1 2-2z"/></svg>')


def contact_html():
    """Mục "Liên hệ": Facebook, Instagram, điện thoại (chapters.json book.contact)."""
    c = BOOK.get('contact') or {}
    if not c:
        return ''
    items = []
    if c.get('facebook'):
        items.append(f'<a class="ct-item" href="{html.escape(c["facebook"])}" target="_blank" rel="noopener">'
                     f'<span class="ct-ic">{SVG_FB}</span><span class="ct-k">Facebook</span>'
                     f'<span class="ct-v">{html.escape(BOOK.get("author", "Facebook"))}</span><span class="ct-go">↗</span></a>')
    if c.get('instagram'):
        handle = '@' + c['instagram'].rstrip('/').rsplit('/', 1)[-1].split('?')[0]
        items.append(f'<a class="ct-item" href="{html.escape(c["instagram"])}" target="_blank" rel="noopener">'
                     f'<span class="ct-ic">{SVG_IG}</span><span class="ct-k">Instagram</span>'
                     f'<span class="ct-v">{html.escape(handle)}</span><span class="ct-go">↗</span></a>')
    if c.get('phone'):
        tel = '+84' + re.sub(r'\D', '', c['phone']).lstrip('0')
        items.append(f'<a class="ct-item" href="tel:{tel}"><span class="ct-ic">{SVG_TEL}</span>'
                     f'<span class="ct-k">Điện thoại</span><span class="ct-v">{html.escape(c["phone"])}</span>'
                     f'<span class="ct-go">↗</span></a>')
    who = f'<p class="ct-who">Tác giả · {html.escape(BOOK["author"])}</p>' if BOOK.get('author') else ''
    # ảnh chân dung tác giả dưới danh sách liên hệ: src/assets/img/minh-chan-dung-720.webp (720x900)
    # + minh-chan-dung-1080.webp (864x1080), cắt 4:5 từ "chân dung Nguyễn Duy Minh.jfif"
    por = ''
    if os.path.exists(os.path.join(WEB, 'src', 'assets', 'img', 'minh-chan-dung-720.webp')):
        a, b = u_asset('img/minh-chan-dung-720.webp'), u_asset('img/minh-chan-dung-1080.webp')
        por = (f'<figure class="ct-portrait"><img src="{a}" srcset="{a} 720w, {b} 864w" sizes="(max-width: 640px) 86vw, 360px" '
               f'width="720" height="900" alt="Chân dung {html.escape(BOOK.get("author", ""))}" loading="lazy" decoding="async">'
               f'<figcaption>{html.escape(BOOK.get("author", ""))}</figcaption></figure>')
    return (f'<section class="contact" id="lien-he"><div class="sec-head"><h2>Liên hệ</h2>'
            f'<span>Trò chuyện, góp ý, hợp tác</span></div>{who}<div class="ct-list">{"".join(items)}</div>{por}</section>')


MODEL = 'lon-dau-trang-5'   # tools/blender_lon_dau_trang.py (v56+; v55 = '-4'; v54 = '-3', v53 = '-2', v52 = 'lon-dau-trang'). Mô hình cũ 'boar' giữ lại cho các phiên bản cũ trong docs/vNN


def model_file(light=False):
    """Mô hình con lợn đầu trang; light = bản nhẹ cho điện thoại (-m)."""
    name = MODEL + ('-m' if light else '')
    return name + ('.wasm' if TARGET == 'artifact' else '.glb')


# Phông chữ = đúng bộ phông của bản dàn trang (tools/make_fonts.py -> assets/fonts/*.woff2, tự host):
# Aptima (chữ thân, tiêu đề chương), #9Slide05 Aphrodite Pro (tên truyện, tiêu đề trang trí),
# Lora (trích dẫn), Roboto Flex (một số đoạn), Minion -> serif hệ thống (số trang). Không còn gọi Google Fonts.
FONT_PRELOAD = ('aptima-regular.woff2', 'aphrodite.woff2')


def font_links():
    return ''.join(f'<link rel="preload" href="{u_asset("fonts/" + f)}" as="font" type="font/woff2" crossorigin>'
                   for f in FONT_PRELOAD)


# ------------------------------------------------------------------ text
def norm(s):
    s = unicodedata.normalize('NFC', s).lower()
    return re.sub(r'[\W_]+', '', s)


def smart(s):
    s = s.replace('...', '…')
    out, open_q = [], True
    for ch in s:
        if ch == '"':
            out.append('“' if open_q else '”')
            open_q = not open_q
        else:
            out.append(ch)
    s = ''.join(out)
    return s.replace("'", '’')


def para_html(p, bold_ok):
    parts = []
    for r in p.runs:
        t = html.escape(r.text)
        if not t:
            continue
        if r.italic:
            t = f'<em>{t}</em>'
        if bold_ok and r.bold:
            t = f'<strong>{t}</strong>'
        parts.append(t)
    s = ''.join(parts).replace('</em><em>', '').replace('</strong><strong>', '')
    return smart(re.sub(r'\s+', ' ', s).strip())


def pdf_paras(ch):
    """Chữ của phần không có .docx (Lời mở đầu): lấy thẳng các khối chữ của PDF theo thứ tự đọc,
    bỏ tiêu đề và dòng chân trang (số trang + DWARF IN WONDERLAND)."""
    import pymupdf
    doc = pymupdf.open(os.path.normpath(os.path.join(WEB, BOOK['pdf'])))
    nxt = [c['page'] for c in CFG['chapters'] if c['page'] > ch['page']]
    last = ch.get("end", (min(nxt) - 1) if nxt else doc.page_count - 1)
    blocks = []
    skip = {norm(ch['title']), norm(ch['label']), norm(ch['title_en']), norm(f'({ch["title_en"]})'),
            norm(f'{ch["label"]}: {ch["title"]}'), norm(BOOK['title']), 'dwarfinwonderland', 'nguyễnduyminh'}
    for pno in range(ch['page'], last + 1):
        h = doc[pno].rect.height
        for blk in doc[pno].get_text('dict')['blocks']:
            if blk.get('type') != 0:
                continue
            # bỏ chữ trắng (tên tác giả ở trang nền, bị che trong PDF), đầu trang, số trang
            lines = []
            for l in blk.get('lines', []):
                s = ''.join(sp['text'] for sp in l['spans'] if sp['color'] != 0xffffff)
                if s.strip() and norm(s) not in skip and not s.strip().isdigit():
                    lines.append(s)
            x0, y0, x1, y1 = blk['bbox']
            t = ' '.join(' '.join(lines).split())
            if not t or y0 > h * .92 or norm(t) in skip:
                continue
            blocks.append(((pno, 0 if (x0 + x1) / 2 < PAGE_W else 1, y0), t))
    blocks.sort(key=lambda b: b[0])
    # khối chữ PDF có khi chỉ là một dòng: nối lại thành đoạn khi câu trước chưa dứt
    paras = []
    for _, t in blocks:
        if paras and (not re.search(r'[.!?…:”"’»)\]]$', paras[-1]) or re.match(r'[a-zà-ỹđ]', t)):
            paras[-1] += ' ' + t
        else:
            paras.append(t)
    out = [{'html': html.escape(smart(t)), 'n': norm(t)} for t in paras]
    return out, sum(len(t.split()) for t in paras)


def docx_path(ch):
    return os.path.normpath(os.path.join(WEB, BOOK['docx_pattern'].format(n=ch['n'])))


def read_chapter(ch):
    # bản dàn trang (PDF) là bản mới nhất: dùng chữ của PDF khi không có / không dùng .docx
    if ch.get('docx') is False or BOOK.get('text') == 'pdf' or not os.path.exists(docx_path(ch)):
        return pdf_paras(ch)
    path = docx_path(ch)
    d = docx.Document(path)
    paras = [p for p in d.paragraphs if p.text.strip()]
    # bỏ các dòng tiêu đề lặp lại ở đầu file
    heads = {norm(x) for x in (BOOK['title'], BOOK.get('subtitle', ''), 'Gã Thợ Rèn Ở Xứ Sở Thần Kỳ', '(Full Edition)', ch['title'], ch['title_en'])}
    while paras and (norm(paras[0].text) in heads or norm(paras[0].text).startswith(norm(ch['label']))
                     or norm(paras[0].text) in {norm(f'({ch["title_en"]})')} or
                     re.match(r'^(chương\s*\d+|prologue)\b', paras[0].text.strip(), re.I)):
        paras.pop(0)
    full_bold = sum(1 for p in paras if p.runs and all(r.bold for r in p.runs if r.text.strip()))
    bold_ok = full_bold < 0.2 * max(1, len(paras))
    out = []
    for p in paras:
        t = p.text.strip()
        if re.fullmatch(r'[\*\s~•⁂—–\-#◆◇❖✦]+', t):
            out.append({'hr': True, 'n': ''})
        else:
            out.append({'html': para_html(p, bold_ok), 'n': norm(t)})
    words = sum(len(p.text.split()) for p in paras)
    return out, words


# ------------------------------------------------------------------ images
PDF_SEQ = None
PAGE_W = 907.0   # một trang đơn trong file dàn trang (spread = 2 trang)


def pdf_sequence():
    """Thứ tự đọc của bản dàn trang: khối chữ và ảnh theo (trang, nửa trái/phải, y)."""
    global PDF_SEQ
    if PDF_SEQ is None:
        import pymupdf
        doc = pymupdf.open(os.path.normpath(os.path.join(WEB, BOOK['pdf'])))
        seq = []
        for pno, page in enumerate(doc):
            for x0, y0, x1, y1, text, _, typ in page.get_text('blocks'):
                t = norm(text)
                if typ == 0 and len(t) >= 6:
                    seq.append(((pno, 0 if (x0 + x1) / 2 < PAGE_W else 1, y0), 'text', t))
            for info in page.get_image_info(xrefs=True):
                if info['xref']:
                    r = info['bbox']
                    seq.append(((pno, 0 if (r[0] + r[2]) / 2 < PAGE_W else 1, (r[1] + r[3]) / 2), 'img', info['xref']))
        seq.sort(key=lambda s: s[0])
        PDF_SEQ = seq
    return PDF_SEQ


def place_images(ch, paras, placements, anchors=None):
    """Xếp ảnh đúng như bản dàn trang. Dò toàn bộ chữ của PDF với chữ trong .docx theo thứ tự
    (chỉ tiến, không lùi), nên mỗi ảnh nằm ngay sau đoạn chữ đứng trước nó trên trang/nửa trang.
    Trả về {chỉ số đoạn: [ảnh...]} (chèn SAU đoạn đó; -1 = trước đoạn đầu).
    anchors (list): nếu có, ghi thêm (vị trí trong chữ .docx, trang PDF) của từng khối chữ dò được."""
    by_xref = {}
    for p in placements:
        if p.get('chapter') == ch['n'] and p['kind'] != 'ornament':
            by_xref.setdefault(p['xref'], p)
    pages = range(ch['page'], ch['end'] + 1 if 'end' in ch else next((c['page'] for c in CFG['chapters'] if c['page'] > ch['page']), 10 ** 6))
    seq = [s for s in pdf_sequence() if s[0][0] in pages]

    starts, buf = [], ''
    for p in paras:
        starts.append(len(buf))
        buf += p['n']
    import bisect

    def para_at(pos):
        return max(0, bisect.bisect_right(starts, pos) - 1)

    out, uniq, misses = {}, [], 0
    cursor, last_end, placed = 0, None, set()
    for key, kind, val in seq:
        if kind == 'text':
            head = val[:40]
            pos = buf.find(head, cursor, cursor + 30000) if len(head) >= 12 else -1
            if pos < 0 and len(val) >= 30:          # đầu khối bị sửa: thử bằng đuôi khối
                tail = val[-30:]
                p2 = buf.find(tail, cursor, cursor + 30000)
                pos = p2 - (len(val) - 30) if p2 >= 0 else -1
            if pos < 0:
                continue                             # tiêu đề / chữ trang trí không có trong .docx
            end = pos + len(val)
            tail = val[-24:]
            p3 = buf.find(tail, max(pos, end - len(val) // 2 - 200), end + 400)
            if p3 >= 0:
                end = p3 + len(tail)
            cursor = max(cursor, pos + len(head))
            last_end = max(last_end or 0, min(end, len(buf)))
            if anchors is not None:
                anchors.append((pos, key[0]))
        else:
            im = by_xref.get(val)
            if im is None or val in placed:
                continue
            placed.add(val)
            uniq.append(im)
            idx = -1 if last_end is None else para_at(last_end - 1)
            if last_end is None and im['page'] > ch['page'] + 1:
                misses += 1
            out.setdefault(idx, []).append(im)
    return out, uniq, misses


def img_files(im):
    if TARGET == 'web':
        return im['files']
    # gói một cỡ ảnh: nếu ảnh trang dàn trang chính là ảnh gốc (không bị cắt khung) thì dùng chung file đó
    pi = im.get('pageimg')
    if pi and im['files'] and im['kind'] == 'full':   # (ảnh tách nền giữ bản đã xoá nền trắng)
        f, w, h = im['files'][-1]
        if abs(pi[1] / pi[2] - w / h) < .03 * w / h:
            return [tuple(pi)]
    one = [f for f in im['files'] if f[1] <= ART_MAX_W] or im['files'][:1]
    return one[-1:]


def img_src(im, i=0):
    fs = img_files(im)
    f = fs[min(i, len(fs) - 1)][0]
    USED.add(f)
    return u_img(f)


def img_tag(im, sizes, cls='', eager=False):
    fs = img_files(im)
    f, w, h = fs[-1]
    for x in fs:
        USED.add(x[0])
    srcset = ', '.join(f'{u_img(x[0])} {x[1]}w' for x in fs)
    return (f'<img class="{cls}" src="{u_img(fs[0][0])}" srcset="{srcset}" sizes="{sizes}" '
            f'width="{w}" height="{h}" alt="" decoding="async" '
            f'{"fetchpriority=high" if eager else "loading=lazy"} style="background:{im["avg"]}">')


def figure(im, side):
    k = im['kind']
    if k == 'full':
        return f'<figure class="fig fig-full" data-reveal>{img_tag(im, "100vw")}</figure>'
    if k == 'cutout':
        return f'<figure class="fig fig-cutout fig-{side}" data-reveal>{img_tag(im, "(max-width: 700px) 70vw, 420px")}</figure>'
    return f'<figure class="fig fig-inline" data-reveal>{img_tag(im, "(max-width: 900px) 100vw, 860px")}</figure>'


# ------------------------------------------------------------------ pages
def page(title, body, cls, extra_head='', scripts='', bare=False):
    """bare=True: trang chính của Artifact — nền tảng tự bọc doctype/head/body."""
    if bare:
        return f'''<title>{html.escape(title)}</title>
{font_links()}
<link rel="stylesheet" href="{u_assetv('style.css')}">
{extra_head}
<script>document.documentElement.lang = 'vi'; document.body && (document.body.className = '{cls}');</script>
{body}
{scripts}
'''
    return f'''<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(BOOK['title'])} — {html.escape(BOOK['subtitle'])}. Tiểu thuyết giả tưởng minh hoạ 3D của {html.escape(BOOK.get('author', ''))}.">
<meta name="theme-color" content="#0b0d12">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='6' fill='%230b0d12'/%3E%3Ctext x='16' y='23' font-size='20' text-anchor='middle' fill='%23c9b48a' font-family='serif'%3E%E2%9C%A6%3C/text%3E%3C/svg%3E">
{font_links()}
<link rel="stylesheet" href="{u_assetv('style.css')}">
{extra_head}
</head>
<body class="{cls}">
{body}
{scripts}
</body>
</html>
'''


def chapter_content(ch, placements):
    """Nội dung một chương: (danh sách khối HTML, ảnh bìa, số chữ, số ảnh, số ảnh không neo được)."""
    paras, words = read_chapter(ch)
    by_idx, imgs, misses = place_images(ch, paras, placements)
    hero = next((i for i in imgs if i['kind'] == 'full'), None)
    flow = []
    side = 0
    for im in by_idx.get(-1, []):
        if im is not hero:
            flow.append(figure(im, 'r'))
    for i, p in enumerate(paras):
        if p.get('hr'):
            flow.append('<hr class="scene">')
        else:
            first = ' class="first"' if i == 0 else ''
            flow.append(f'<p{first}>{p["html"]}</p>')
        for im in by_idx.get(i, []):
            if im is hero:
                continue
            side ^= 1
            flow.append(figure(im, 'l' if side else 'r'))
    return flow, hero, words, imgs, misses


SPREADS = None   # SpreadBuilder (tools/spreads.py), tạo trong main


def chapter_pages(ch):
    """Các trang (trang đôi) của chương trong PDF: từ trang tiêu đề tới trước chương sau."""
    nxt = [c['page'] for c in CFG['chapters'] if c['page'] > ch['page']]
    last = ch.get("end", (min(nxt) - 1) if nxt else SPREADS.doc.page_count - 1)
    return ch['page'], last


def chapter_spreads(ch):
    return SPREADS.chapter(*chapter_pages(ch))


def get_spreads(placements):
    global SPREADS
    if SPREADS is None:
        from spreads import SpreadBuilder
        SPREADS = SpreadBuilder(os.path.normpath(os.path.join(WEB, BOOK['pdf'])), placements, u_img, USED)
    return SPREADS


# ------------------------------------------------------------------ hai cách đọc
# "Đọc": cuộn kiểu phim — mỗi trang đôi là một cảnh, ảnh lớn của trang phủ kín màn hình làm nền,
#        chữ của chính trang đó (lấy từ .docx) trượt lên trong khung mờ, nhân vật tách nền nổi bên cạnh.
# "Dàn trang": lật từng trang đôi dựng lại đúng bản InDesign (tools/spreads.py).
def page_layout(pno):
    """Một trang đôi của PDF: (các ảnh lớn theo diện tích giảm dần, ảnh tách nền, hoa văn nhỏ,
    nửa trang có chữ 'l'/'r')."""
    page = SPREADS.doc[pno]
    W, H = page.rect.width, page.rect.height
    full, cuts, orns, seen = [], [], [], set()
    for info in page.get_image_info(xrefs=True):
        p = SPREADS.by_xref.get(info['xref'])
        if not p or not p.get('files') or info['xref'] in seen:
            continue
        seen.add(info['xref'])
        x0, y0, x1, y1 = info['bbox']
        area = max(0, min(x1, W) - max(x0, 0)) * max(0, min(y1, H) - max(y0, 0))
        if p['kind'] in ('full', 'inline'):
            full.append((area, p))
        elif p['kind'] == 'cutout':
            # ảnh tách nền rất nhỏ (< 8% một trang) là hoa văn trang trí, không phải nhân vật
            (orns if area < .08 * W / 2 * H else cuts).append(p)
    chars = [0, 0]
    for x0, y0, x1, y1, text, _, typ in page.get_text('blocks'):
        if typ == 0:
            chars[0 if (x0 + x1) / 2 < W / 2 else 1] += len(text.strip())
    full.sort(key=lambda t: -t[0])
    return [p for _, p in full], cuts, orns, 'l' if chars[0] >= chars[1] else 'r'


def motion_spreads(p0, p1):
    """"Đọc" trên máy tính: trang đôi chuyển động — mỗi trang đôi đúng bản dàn phủ một màn hình,
    nền là ảnh lớn của chính trang đó làm mờ. reader.js nhân bản trang đôi từ <template id="bv-tpl">
    khi sắp cuộn tới, rồi thêm chuyển động (ảnh phóng chậm, nhân vật nổi theo chuột, chữ hiện từng dòng)."""
    out = []
    for pno in range(p0, p1 + 1):
        full = page_layout(pno)[0]
        amb = ''
        if full:
            f = img_files(full[0])[0][0]
            USED.add(f)
            amb = f' data-amb="{u_img(f)}"'
        r = SPREADS.doc[pno].rect
        out.append(f'<section class="mv" data-page="{pno + 1}" style="--ar:{r.width:.2f}/{r.height:.2f}"{amb}>'
                   f'<div class="mv-amb"></div><div class="mv-sp"></div></section>')
    return f'<main class="mvs" id="mvs">{"".join(out)}</main>'


def para_pages(ch, paras, placements):
    """Trang đôi (chỉ số trang PDF) nơi mỗi đoạn .docx bắt đầu — cùng phép dò chữ với place_images."""
    import bisect
    anchors = []
    place_images(ch, paras, placements, anchors)
    anchors.sort()
    apos = [a[0] for a in anchors]
    p0, p1 = chapter_pages(ch)
    out, pos, last = [], 0, p0
    for p in paras:
        i = bisect.bisect_right(apos, pos) - 1
        pno = anchors[i][1] if i >= 0 else p0
        last = max(last, min(max(pno, p0), p1))     # không lùi trang
        out.append(last)
        pos += len(p['n'])
    return out


def bg_tag(im):
    """Ảnh của cảnh (khung ảnh đứng yên): tải trễ bằng JS (data-src) vì cả lớp ảnh nằm cố định trong khung nhìn.
    .amb = cùng ảnh, cỡ nhỏ nhất, làm mờ để lấp phần trống quanh ảnh chính (ảnh chính hiện trọn, không cắt)."""
    fs = img_files(im)
    for x in fs:
        USED.add(x[0])
    f, w, h = fs[-1]
    srcset = ', '.join(f'{u_img(x[0])} {x[1]}w' for x in fs)
    return (f'<div class="cbg" style="background:{im["avg"]}"><img class="amb" data-src="{u_img(fs[0][0])}" alt="">'
            f'<img class="main" data-src="{u_img(f)}" data-srcset="{srcset}" '
            f'sizes="(orientation: portrait) 100vw, 56vw" width="{w}" height="{h}" alt="" decoding="async"></div>')


def cut_tag(im):
    return f'<figure class="cs-cut">{img_tag(im, "(max-width: 1000px) 46vw, 26rem")}</figure>'


def chapter_reader(ch, placements, words, rng=None, label=None):
    """HTML của cả hai cách đọc cho một chương (dùng chung cho bản web, Artifact và WordPress).
    rng = (trang đầu, trang cuối) để chỉ dựng một đoạn của chương (trang Đọc thử)."""
    paras, _ = read_chapter(ch)
    pages = para_pages(ch, paras, placements)
    p0, p1 = rng or chapter_pages(ch)
    by_page = {}
    for p, pno in zip(paras, pages):
        by_page.setdefault(pno, []).append(p)
    bgs, scenes, first = [], [], True

    def bg_index(im):
        for i, b in enumerate(bgs):
            if b is im:
                return i
        bgs.append(im)
        return len(bgs) - 1

    for pno in range(p0, p1 + 1):
        full, cuts, orns, side = page_layout(pno)
        ps = by_page.get(pno, [])
        if not full and not ps and not cuts:
            continue
        bi = bg_index(full[0]) if full else -1
        cls = ['cs', 'side-' + side]
        if bi < 0:
            cls.append('nobg')
        if not ps:
            cls.append('solo')
        h = [f'<section class="{" ".join(cls)}" data-bg="{bi}" data-page="{pno + 1}">',
             f'<div class="cs-head"><span>Trang đôi {pno - p0 + 1}</span>'
             f'<button class="cs-pg" data-goto="{pno + 1}">Xem bản dàn trang</button></div>']
        if not ps and not cuts:   # trang chỉ có hình: chừa khoảng cuộn để người đọc ngắm ảnh bên cạnh
            h.append('<div class="cs-solo">Hình minh hoạ</div>')
        gallery = cuts if (len(cuts) > 2 or bi < 0 or not ps) else []
        if gallery:
            h.append('<div class="cs-cuts">' + ''.join(cut_tag(c) for c in gallery) + '</div>')
        if ps:
            h.append('<div class="cs-text" data-reveal>')
            if orns:
                h.append(f'<div class="cs-orn">{img_tag(orns[0], "10rem")}</div>')
            if not gallery:
                h.extend(cut_tag(c) for c in cuts)
            h.extend(f'<figure class="cs-fig">{img_tag(im, "(max-width: 700px) 100vw, 38rem")}</figure>' for im in full[1:])
            for p in ps:
                if p.get('hr'):
                    h.append('<hr class="scene">')
                else:
                    h.append(('<p class="first">' if first else '<p>') + p['html'] + '</p>')
                    first = False
            h.append('</div>')
        h.append('</section>')
        scenes.append(''.join(h))
    if scenes:   # dấu kết chương trong khung chữ cuối
        k = scenes[-1].rfind('</div></section>')
        if k >= 0:
            scenes[-1] = scenes[-1][:k] + '<div class="end-mark">✦</div>' + scenes[-1][k:]

    mins = max(1, round(words / 200))
    open_bg = 0 if bgs else -1   # mở chương trên ảnh lớn đầu tiên của chương
    letters = ' '.join('<span class="word">' + ''.join(
        f'<span class="ch" style="--i:{i}">{html.escape(c)}</span>' for i, c in enumerate(w)) + '</span>'
        for w in unicodedata.normalize('NFC', ch['title']).split())
    opener = (f'<section class="cs cs-open side-l" data-bg="{open_bg}" data-page="{p0 + 1}">'
              f'<div class="cs-open-text"><div class="ch-label">{label or ch["label"]}</div>'
              f'<h1 class="ch-title">{letters}</h1><div class="ch-en">{html.escape(ch["title_en"])}</div>'
              f'<div class="ch-meta">{mins} phút đọc · {p1 - p0 + 1} trang đôi</div></div>'
              f'<div class="scroll-cue">Cuộn để đọc</div></section>')
    # điện thoại / màn dọc: ảnh đứng yên trên + chữ chảy (.cine); máy tính: trang đôi chuyển động (.mvs)
    cine = (f'<div class="cine-bg" aria-hidden="true">{"".join(bg_tag(b) for b in bgs)}</div>'
            f'<main class="cine" id="prose">{opener}{"".join(scenes)}</main>' + motion_spreads(p0, p1))
    # bản dàn trang nằm trong <template>: trình duyệt không dựng hàng nghìn phần tử này
    # cho tới khi người đọc bấm "Dàn trang" (reader.js lấy ra lúc đó)
    book = (f'<div class="book" id="book" hidden><div class="bv-stage" id="bv-stage"></div>'
            f'<template id="bv-tpl">{SPREADS.chapter(p0, p1)}</template>'
            '<button class="bv-nav bv-prev" aria-label="Trang trước">‹</button>'
            '<button class="bv-nav bv-next" aria-label="Trang sau">›</button>'
            '<div class="bv-foot"><span id="bv-count"></span><input type="range" id="bv-range" min="0" value="0" '
            'aria-label="Chọn trang"><button id="bv-zoom">Phóng to</button></div></div>')
    return cine + '\n' + book


MODE_SWITCH = ('<div class="mode" role="group" aria-label="Cách đọc"><button data-mode="read" class="on">Đọc</button>'
               '<button data-mode="page">Từng trang</button><button data-mode="book">Dàn trang</button></div>')


def ch_pages_attr(c):
    """data-first / data-last: trang đầu / cuối của chương (số trang PDF, 1-based) để mở đúng chỗ khi chuyển chương."""
    p0, p1 = chapter_pages(c)
    return f'data-n="{c["n"]}" data-first="{p0 + 1}" data-last="{p1 + 1}"'


def chapter_menu(cur_n):
    """Bảng chọn chương ở thanh trên: mọi chương + vạch tiến độ đã đọc (reader.js tô theo gtr:pos)."""
    rows = []
    for c in [c for c in CFG['chapters'] if c.get('published')]:
        on = ' on' if c['n'] == cur_n else ''
        rows.append(f'<a class="cm-row{on}" href="{u_ch(c["n"])}" {ch_pages_attr(c)}>'
                    f'<span class="cm-l">{c["label"]}</span><span class="cm-t">{html.escape(c["title"])}</span><i></i></a>')
    return (f'<div class="chap-menu" id="chap-menu" hidden><div class="cm-head"><span>Chọn chương</span>'
            f'<a href="{u_home("#muc-luc")}">Trang chủ</a></div><div class="cm-list">{"".join(rows)}</div>'
            f'<div class="cm-more"><a href="{u_page("doc-thu")}">Đọc thử 5 phút</a><a href="{u_page("nhan-vat")}">Nhân vật</a>'
            f'<a href="{u_page("giai-ma")}">Giải mã</a><a href="{u_page("art")}">Art</a>'
            f'<a href="{u_home("#lien-he")}">Liên hệ</a></div></div>')


def reader_bar(title, cur_n, prev=None, nxt=None):
    arrows = ('<div class="ch-arrows">'
              + (f'<a class="cha prev" href="{u_ch(prev["n"])}" {ch_pages_attr(prev)} aria-label="Chương trước: {html.escape(prev["title"])}">‹</a>'
                 if prev else '<span class="cha off">‹</span>')
              + (f'<a class="cha next" href="{u_ch(nxt["n"])}" {ch_pages_attr(nxt)} aria-label="Chương sau: {html.escape(nxt["title"])}">›</a>'
                 if nxt else '<span class="cha off">›</span>') + '</div>')
    return f'''<div class="progress"><i></i></div>
<header class="bar">
  <button class="bar-home bar-chap" id="chap-btn" aria-expanded="false" aria-controls="chap-menu">☰ <span>Chương</span></button>
  <div class="bar-title">{title}</div>
  <div class="bar-r">{arrows}{MODE_SWITCH}<button class="bar-btn" id="settings-btn" aria-label="Tuỳ chỉnh chữ">Aa</button></div>
</header>
{chapter_menu(cur_n)}
<div class="settings" id="settings" hidden>
  <div class="row"><span>Cỡ chữ</span><button data-size="-1">A−</button><button data-size="1">A+</button></div>
  <div class="row"><span>Nền</span><button data-theme="night">Đêm</button><button data-theme="paper">Giấy</button></div>
</div>'''


def speculation(urls):
    """Chrome: tải sẵn (prerender) chương kề bên khi người đọc rê chuột / chạm vào liên kết -> mở gần như tức thì."""
    urls = [u for u in urls if u]
    if not urls:
        return ''
    return ('<script type="speculationrules">' + json.dumps({
        'prerender': [{'source': 'list', 'urls': urls, 'eagerness': 'moderate'}],
        'prefetch': [{'source': 'list', 'urls': urls[:1], 'eagerness': 'eager'}]}) + '</script>')


def write_page(rel_web, rel_flat, out):
    if TARGET == 'web':
        d = os.path.join(OUT, *rel_web.strip('/').split('/'))
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, 'index.html')
    else:
        path = os.path.join(OUT, rel_flat)
    open(path, 'w', encoding='utf8').write(out)


def build_chapter(ch, prev, nxt, placements):
    paras, words = read_chapter(ch)
    by_idx, imgs, misses = place_images(ch, paras, placements)
    hero = next((i for i in imgs if i['kind'] == 'full'), None)
    mins = max(1, round(words / 200))
    nav = '<nav class="ch-nav">'
    nav += (f'<a class="prev" href="{u_ch(prev["n"])}" {ch_pages_attr(prev)}><span>← {prev["label"]}</span>{prev["title"]}</a>'
            if prev else '<span></span>')
    nav += (f'<a class="next" href="{u_ch(nxt["n"])}" {ch_pages_attr(nxt)}><span>{nxt["label"]} →</span>{nxt["title"]}</a>'
            if nxt else f'<a class="next" href="{u_home("#muc-luc")}"><span>Hết · trọn bộ</span>Quay về mục lục</a>')
    nav += '</nav>'
    title = f"{ch['label']} · {html.escape(ch['title'])}"
    body = f'''
{reader_bar(title, ch['n'], prev, nxt)}
{chapter_reader(ch, placements, words)}
{nav}
<div class="resume" id="resume" hidden><span>Đọc tiếp từ chỗ bạn dừng lại?</span><button id="resume-yes">Đọc tiếp</button><button id="resume-no" aria-label="Đóng">✕</button></div>
'''
    style = f'<style>:root{{--ch-bg:{ch["bg"]};--accent:{ch["accent"]}}}</style>'
    style += speculation([u_ch(nxt['n']) if nxt else None, u_ch(prev['n']) if prev else None])
    out = page(f'{ch["label"]}: {ch["title"]} — {BOOK["title"]}', body, 'reader',
               style, f'<script>window.CHAPTER={json.dumps(ch["n"])};</script><script src="{u_assetv("reader.js")}" defer></script>')
    write_page(f'chuong/{ch["n"]}', u_ch(ch['n']), out)
    return {'words': words, 'mins': mins, 'hero': hero, 'imgs': len(imgs), 'misses': misses}


TRIAL_MIN = 5


def build_trial(chapters, placements):
    """"Đọc thử 5 phút": các trang đôi đầu tiên của Prologue, đủ ~TRIAL_MIN phút đọc (200 chữ / phút),
    cùng trình đọc của chương (Đọc / Từng trang / Dàn trang); cuối trang mời đọc tiếp đúng chỗ dừng."""
    reading = [c for c in chapters if not c.get('front')]
    ch = reading[0]
    nxt = reading[1] if len(reading) > 1 else None
    paras, _ = read_chapter(ch)
    pages = para_pages(ch, paras, placements)
    p0, p1 = chapter_pages(ch)
    target = BOOK.get('trial_words', TRIAL_MIN * 200)
    words, cut = 0, p1
    for p, pno in zip(paras, pages):
        words += len(re.sub('<[^>]+>', '', p.get('html', '')).split())
        if words >= target:
            cut = pno
            break
    cut = min(cut, p1)
    nsp = cut - p0 + 1
    if cut < p1:
        more = f'<a class="btn" href="{u_ch(ch["n"])}#doc-{cut + 2}">Đọc tiếp {ch["label"]}</a>'
    else:
        more = f'<a class="btn" href="{u_ch(nxt["n"])}">Đọc tiếp {nxt["label"]}</a>' if nxt else ''
    end = (f'<section class="trial-end" id="trial-end"><div class="te-k">Hết {TRIAL_MIN} phút đọc thử</div>'
           f'<h2>Câu chuyện vẫn còn ở phía trước…</h2>'
           f'<p>Bạn vừa đọc {nsp} trang đôi đầu tiên của {ch["label"]} · {html.escape(ch["title"])}. '
           f'Trọn bộ {len(reading)} chương đều đọc miễn phí trên web.</p>'
           f'<div class="te-btns">{more}<a class="btn btn-ghost" href="{u_home("#muc-luc")}">Mục lục</a>'
           f'<a class="btn btn-ghost" href="{u_page("nhan-vat")}">Gặp các nhân vật</a></div></section>')
    clock = (f'<div class="trial-clock" id="trial-clock"><svg viewBox="0 0 36 36" aria-hidden="true">'
             f'<circle cx="18" cy="18" r="15.5"/><circle class="tc-p" cx="18" cy="18" r="15.5" pathLength="100"/></svg>'
             f'<span>còn <b id="trial-left">{TRIAL_MIN}</b> phút</span></div>')
    label = f'Đọc thử {TRIAL_MIN} phút · {ch["label"]}'
    body = f'''
{reader_bar(label, ch['n'], None, None)}
{clock}
{chapter_reader(ch, placements, target, rng=(p0, cut), label=label)}
{end}
<div class="resume" id="resume" hidden><span>Đọc tiếp từ chỗ bạn dừng lại?</span><button id="resume-yes">Đọc tiếp</button><button id="resume-no" aria-label="Đóng">✕</button></div>
'''
    style = f'<style>:root{{--ch-bg:{ch["bg"]};--accent:{ch["accent"]}}}</style>' + speculation([u_ch(ch['n'])])
    out = page(f'Đọc thử {TRIAL_MIN} phút — {BOOK["title"]}', body, 'reader trial', style,
               f'<script>window.CHAPTER="doc-thu";window.NO_LAST=true;window.TRIAL_MIN={TRIAL_MIN};</script>'
               f'<script src="{u_assetv("reader.js")}" defer></script>')
    write_page('doc-thu', u_page('doc-thu'), out)
    print(f'Đọc thử: {nsp} trang đôi (trang {p0 + 1}-{cut + 1}), ~{words} chữ')
    first = next((p['html'] for p in paras if p.get('html')), '')
    return {'spreads': nsp, 'words': words, 'ch': ch, 'first': first}


def three_imports():
    rel = '' if TARGET == 'web' else './'   # importmap cần ./ hoặc / ở đầu đường dẫn
    return {'three': rel + u_asset('vendor/three/build/three.module.min.js'),
            'three/addons/': rel + u_asset('vendor/three/examples/jsm/')}


def build_characters(chars):
    """Trang "Thiết kế nhân vật": danh sách tên + một khung 3D xoay / phóng to (assets/chars.js)."""
    if not chars:
        return
    items = []
    for c in chars:
        img = (f'<img src="{c["thumb"]}" alt="" loading="lazy" width="120" height="160">' if c['thumb'] else '<i></i>')
        tag = html.escape(c['sub'] or c['chapter'].split(' · ')[0])
        items.append(f'<button data-key="{c["key"]}" style="--c:{c["accent"]}">{img}'
                     f'<span class="n">{html.escape(c["name"])}</span><span class="c">{tag}</span></button>')
    body = f'''
<header class="bar bar-home-page solid">
  <a class="brand" href="{u_home()}">{html.escape(BOOK['title'])}</a>
  {site_nav()}
</header>
<main class="cv" id="cv">
  <div class="cv-stage">
    <canvas id="cv-canvas" aria-label="Ảnh xoay 360° của nhân vật — kéo để xoay, cuộn để phóng to"></canvas>
    <div class="cv-load" id="cv-load"><span>Đang tải ảnh xoay…</span></div>
    <div class="cv-hint"><span class="h-mouse">Kéo để xoay · Cuộn để phóng to</span><span class="h-touch">Vuốt để xoay · Chụm hai ngón để phóng to</span><span class="h-zoom">Kéo để xem quanh · Bấm đúp để thu nhỏ</span></div>
    <div class="cv-tools" role="group" aria-label="Điều khiển">
      <button data-act="zin" aria-label="Phóng to">+</button><button data-act="zout" aria-label="Thu nhỏ">−</button>
      <button data-act="reset" aria-label="Về góc nhìn ban đầu">⟲</button>
    </div>
  </div>
  <aside class="cv-side">
    <div class="cv-info">
      <div class="cv-kicker">Thiết kế nhân vật · {len(chars)} nhân vật · xoay 360°</div>
      <h1 id="cv-name">{html.escape(chars[0]["name"])}</h1>
      <div class="cv-sub" id="cv-sub">{html.escape(chars[0]["chapter"])}</div>
      <p class="cv-desc" id="cv-desc">{html.escape(chars[0]["desc"])}</p>
    </div>
    <nav class="cv-list" id="cv-list" aria-label="Danh sách nhân vật">{"".join(items)}</nav>
  </aside>
</main>
'''
    data = [{k: c[k] for k in ('key', 'name', 'chapter', 'desc', 'accent', 'base', 'n', 'w', 'h', 'v')} for c in chars]
    first = chars[0]
    # ảnh góc đầu: bộ điện thoại (m_) / máy tính (d_) — cùng điều kiện PHONE trong chars.js
    pre = ((f'<link rel="preload" as="image" href="{first["base"]}m_00.webp" media="(max-width: 860px), (orientation: portrait)">'
            f'<link rel="preload" as="image" href="{first["base"]}d_00.webp" media="(min-width: 861px) and (orientation: landscape)">')
           if first['v'] == 2 else f'<link rel="preload" as="image" href="{first["base"]}s_00.webp">')
    scripts = (pre +
               f'<script>window.CHARS={json.dumps(data, ensure_ascii=False)};</script>'
               f'<script src="{u_assetv("chars.js")}" defer></script>')
    out = page(f'Thiết kế nhân vật — {BOOK["title"]}', body, 'chars-page', '', scripts)
    write_page('nhan-vat', u_page('nhan-vat'), out)
    print('Nhân vật:', len(chars))


def chapter_cover(ch, placements, fallback=None):
    """Tranh bìa chương = ảnh lớn nhất trên trang tên chương (trang ch['page'] của PDF, nửa trái trang đôi)."""
    cands = [p for p in placements if p['page'] == ch['page'] and p.get('files')
             and p.get('kind') in ('full', 'inline')]
    if not cands:
        return fallback
    return max(cands, key=lambda p: (p['rect'][2] - p['rect'][0]) * (p['rect'][3] - p['rect'][1]))


def toc_covers(chapters, info, placements):
    """Lớp nền mục lục: mỗi chương một tranh bìa, home.js bật tranh của chương đang chọn.
    Ảnh chỉ tải (data-src -> src) khi mục lục sắp hiện, để không tranh băng thông với đầu trang."""
    out = []
    for ch in chapters:
        cv = chapter_cover(ch, placements, info[ch['n']]['hero'])
        if not cv:
            continue
        fs = img_files(cv)
        USED.update(f for f, _, _ in fs)
        srcset = ', '.join(f'{u_img(f)} {w}w' for f, w, _ in fs)
        out.append(f'<img data-n="{ch["n"]}" data-src="{u_img(fs[-1][0])}" data-srcset="{srcset}" sizes="100vw" '
                   f'alt="" decoding="async" style="background:{cv["avg"]}">')
    return f'<div class="toc-cover" id="toc-cover" aria-hidden="true">{"".join(out)}</div>' if out else ''


def build_index(chapters, info, placements, trial=None, chars=()):
    front = [p for p in placements if p.get('chapter') is None and p['kind'] in ('full', 'inline')]
    cover = front[0] if front else info[chapters[0]['n']]['hero']
    rows = []
    for ch in chapters:
        h = info[ch['n']]['hero']
        thumb = img_src(h, 1) if h else ''
        rows.append(f'''<a class="toc-row" href="{u_ch(ch['n'])}" data-n="{ch['n']}" data-bg="{ch['bg']}" data-accent="{ch['accent']}" data-img="{thumb}">
  <span class="toc-n">{ch['label']}</span>
  <span class="toc-t">{html.escape(ch['title'])}<em>{html.escape(ch['title_en'])}</em></span>
  <span class="toc-m">{info[ch['n']]['mins']} phút</span>
  {f'<img class="toc-thumb" src="{thumb}" alt="" loading="lazy">' if thumb else ''}
</a>''')
    for up in CFG.get('upcoming', []):
        rows.append(f'''<div class="toc-row toc-soon"><span class="toc-n">{up['label']}</span>
  <span class="toc-t">{html.escape(up['title'])}</span><span class="toc-m">Sắp ra mắt</span></div>''')
    words = sum(i['words'] for i in info.values())
    title_letters = ' '.join('<span class="word">' + ''.join(f'<span class="ch">{html.escape(c)}</span>' for c in w)
                             + '</span>' for w in unicodedata.normalize('NFC', BOOK['title']).split())
    tagline = ' '.join(f'<span class="w">{html.escape(w)}</span>' for w in BOOK['tagline'].split())
    body = body_index(chapters, info, cover, rows, words, title_letters, tagline,
                      toc_covers(chapters, info, placements), trial, chars)
    scripts = ('<script src="https://cdnjs.cloudflare.com/ajax/libs/gsap/3.12.5/gsap.min.js"></script>'
               '<script src="https://cdnjs.cloudflare.com/ajax/libs/gsap/3.12.5/ScrollTrigger.min.js"></script>'
               '<script src="https://unpkg.com/lenis@1.1.13/dist/lenis.min.js"></script>'
               f'<script>window.CH_URL = {json.dumps(u_ch("{n}"))}; window.MODEL_URL = {json.dumps(u_model(model_file()))}; '
               f'window.MODEL_URL_M = {json.dumps(u_model(model_file(True)))};</script>'
               f'<script src="{u_assetv("home.js")}" defer></script>')
    mode = hero_mode()
    if mode in ('3d', 'boar'):
        # three.js (0.160.0) đi kèm trang trong assets/vendor — không phụ thuộc CDN bên ngoài
        rel = '' if TARGET == 'web' else './'   # importmap cần ./ hoặc / ở đầu đường dẫn
        imports = {'three': rel + u_asset('vendor/three/build/three.module.min.js'),
                   'three/addons/': rel + u_asset('vendor/three/examples/jsm/')}
        scripts += (f'<script type="importmap">{json.dumps({"imports": imports})}</script>'
                    f'<link rel="modulepreload" href="{imports["three"]}">'
                    f'<script type="module" src="{u_assetv("hero3d.js" if mode == "3d" else "hero-boar.js")}"></script>')
    title = BOOK['title'] if TARGET == 'artifact' else f'{BOOK["title"]} — {BOOK["subtitle"]}'
    cls = {'3d': 'home home-3d', 'boar': 'home home-boar'}.get(mode, 'home')
    open(os.path.join(OUT, 'index.html'), 'w', encoding='utf8').write(
        page(title, body, cls, '', scripts, bare=TARGET == 'artifact'))


def hero_mode():
    """'image' = ảnh bìa + sương; 'boar' = đầu lợn 3D trên nền đen; '3d' = đầu lợn + đàn quạ (bản thử 1)."""
    return BOOK.get('hero', 'image')


def hero_3d():
    return hero_mode() == '3d'


def hero_html(cover, title_letters):
    img = f'<div class="hero-img">{img_tag(cover, "100vw", eager=True) if cover else ""}</div>'
    # ẩn tiêu đề tới khi phông tải xong (home.js thêm .fonts-ok; tự hiện sau 2,5s nếu script lỗi)
    img = ("<script>document.documentElement.classList.add('wf');"
           "setTimeout(function(){document.documentElement.classList.add('fonts-ok')},2500)</script>") + img
    kicker = '<div class="hero-kicker">Tiểu thuyết giả tưởng · Minh hoạ 3D</div>'
    title = (f'<h1 class="hero-title">{title_letters}</h1>'
             f'<div class="hero-en">{html.escape(BOOK["subtitle"])}</div>')
    cue = '<div class="scroll-cue">Cuộn để bước vào</div>'
    if hero_mode() == 'boar':   # kiểu Dogstudio: lợn rừng 3D cố định suốt trang, đổi góc máy theo phần (hero-boar.js)
        n = len([c for c in CFG['chapters'] if c.get('published') and not c.get('front')])
        intro = (f'<p class="hero-intro">Một tiểu thuyết giả tưởng phương Bắc, minh hoạ hoàn toàn bằng 3D. '
                 f'Đã hoàn thành trọn bộ {n} chương, đọc trực tuyến từ đầu tới kết.</p>')
        return (f'<div class="aurora" aria-hidden="true"></div>'
                f'<canvas id="boar" aria-label="Lợn rừng 3D"></canvas>'
                f'<section class="hero" id="hero">{img}'
                f'<div class="hero-text">{kicker}{title}</div>{intro}{cue}</section>')
    if hero_3d():   # đầu lợn 3D + đàn quạ (hero3d.js)
        return (f'<div class="haze" aria-hidden="true"></div><canvas id="scene" aria-hidden="true"></canvas>\n'
                f'<section class="hero" id="hero">{img}{kicker}<div class="hero-text">{title}</div>{cue}</section>')
    # ảnh bìa + sương trôi
    return (f'<section class="hero" id="hero">{img}<canvas id="fog"></canvas>'
            f'<div class="hero-text">{kicker}{title}</div>{cue}</section>')


def trial_html(trial):
    """Trang chủ: mời "Đọc thử 5 phút" (đoạn mở đầu Prologue)."""
    if not trial:
        return ''
    ch = trial['ch']
    first = re.sub('<[^>]+>', '', trial['first'])
    if len(first) > 300:
        first = first[:300].rsplit(' ', 1)[0] + '…'
    return (f'<section class="trial" id="doc-thu"><div class="sec-head"><h2>Đọc thử {TRIAL_MIN} phút</h2>'
            f'<span>{ch["label"]} · {html.escape(ch["title"])} · {trial["spreads"]} trang đôi</span></div>'
            f'<blockquote class="trial-q">{html.escape(first)}</blockquote>'
            f'<a class="btn" href="{u_page("doc-thu")}">Bắt đầu đọc thử</a></section>')


def cast_html(chars):
    """Trang chủ: dải nhân vật (ảnh chụp từ mô hình 3D) dẫn tới trang Thiết kế nhân vật."""
    if not chars:
        return ''
    cards = ''.join(
        f'<a class="cast-card" href="{u_page("nhan-vat")}#{c["key"]}" style="--c:{c["accent"]}">'
        + (f'<img src="{c["thumb"]}" alt="{html.escape(c["name"])}" loading="lazy" width="240" height="320">' if c['thumb'] else '<i></i>')
        + f'<span class="n">{html.escape(c["name"])}</span><span class="c">{html.escape(c["chapter"].split(" · ")[0])}</span></a>'
        for c in chars)
    return (f'<section class="cast" id="nhan-vat"><div class="sec-head"><h2>Thiết kế nhân vật</h2>'
            f'<span>{len(chars)} nhân vật · xoay 360° &amp; phóng to</span></div>'
            f'<div class="cast-row">{cards}</div>'
            f'<a class="btn" href="{u_page("nhan-vat")}">Xem nhân vật</a></section>')


def body_index(chapters, info, cover, rows, words, title_letters, tagline, covers='', trial=None, chars=()):
    words_s = f'{words:,}'.replace(',', '.')
    return f'''
<div class="cursor-img" id="cursor-img"><img alt=""></div>
<header class="bar bar-home-page">
  <a class="brand" href="{u_home()}">{html.escape(BOOK['title'])}</a>
  {site_nav(home=True)}
</header>
{hero_html(cover, title_letters)}
<section class="quote">
  <p class="quote-text">{tagline}</p>
  <a class="btn" href="{u_ch(chapters[0]['n'])}">Bắt đầu đọc</a>
</section>
{trial_html(trial)}
{covers}
<section class="toc" id="muc-luc">
  <div class="toc-head"><h2>Mục lục</h2><span>Trọn bộ · {len([c for c in chapters if not c.get('front')])} chương · {words_s} chữ</span></div>
  <div class="toc-list">
  {chr(10).join(rows)}
  </div>
</section>
{cast_html(chars)}
{decode_html()}
{contact_html()}
<footer class="foot">
  <div class="foot-t">{html.escape(BOOK['title'])}</div>
  <div class="foot-s">{html.escape(BOOK['subtitle'])}</div>
  <div class="foot-sub">{html.escape(BOOK.get('author', ''))} · Mọi hình minh hoạ được dựng bằng 3D · Trọn bộ</div>
</footer>
'''


PAGE_MAX_W = 1800   # ảnh trang dàn trang khi đóng gói WordPress / Artifact (web + GitHub Pages giữ nguyên tới 2400px)


def copy_img(f, dst):
    """Chép ảnh đã dùng sang gói đích; gói WordPress / Artifact thu nhỏ ảnh trang rộng quá PAGE_MAX_W cho nhẹ.
    GitHub Pages giữ nguyên (extract_book.py đã xuất ảnh trang theo cỡ khung, 1.6 px/pt): thu về 1800px
    làm ảnh tràn trang đôi bị phóng to, mờ trên màn lớn / retina."""
    src = os.path.join(SITE, 'img', f)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if f.startswith('page/') and TARGET in ('wp', 'artifact'):
        from PIL import Image
        im = Image.open(src)
        if im.width > PAGE_MAX_W:
            im = im.resize((PAGE_MAX_W, round(im.height * PAGE_MAX_W / im.width)), Image.LANCZOS)
            im.save(dst, 'WEBP', quality=84, method=5)
            return
    shutil.copy2(src, dst)


def main_wp():
    """Theme WordPress: web/wordpress/ga-tho-ren/ (+ .zip). Mã theme ở src/wp-theme/;
    nội dung sách (chương + ảnh) đóng gói trong book/ để công cụ "Nhập sách" đưa vào WordPress."""
    global TARGET, OUT
    TARGET = 'wp'
    root = os.path.join(WEB, 'wordpress')
    OUT = os.path.join(root, 'ga-tho-ren')
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(os.path.join(WEB, 'src', 'wp-theme'), OUT)
    shutil.copytree(os.path.join(WEB, 'src', 'assets'), os.path.join(OUT, 'assets'),
                    ignore=shutil.ignore_patterns('hero3d.js', 'three.module.js'))
    os.makedirs(os.path.join(OUT, 'models'))
    for name in (MODEL + '.glb', MODEL + '-m.glb'):
        shutil.copy2(os.path.join(WEB, 'src', 'models', name), os.path.join(OUT, 'models', name))
    placements = json.load(open(MANIFEST, encoding='utf8'))['placements']
    get_spreads(placements)
    book = {k: BOOK[k] for k in ('title', 'subtitle', 'tagline')}
    out = []
    for ch in CFG['chapters']:
        paras, words = read_chapter(ch)
        _, imgs, _ = place_images(ch, paras, placements)
        hero = next((i for i in imgs if i['kind'] == 'full'), None)   # ảnh đại diện của chương
        p0, p1 = chapter_pages(ch)
        out.append({
            'n': ch['n'], 'label': ch['label'], 'title': ch['title'], 'title_en': ch['title_en'],
            'bg': ch['bg'], 'accent': ch['accent'], 'published': bool(ch.get('published')),
            'hero': img_files(hero)[-1][0] if hero else None,
            'words': words, 'spreads': p1 - p0 + 1,
            # nội dung = cả hai cách đọc (cuộn kiểu phim + lật trang dàn trang),
            # viết liền một dòng để WordPress không chèn <p>/<br>
            'html': chapter_reader(ch, placements, words).replace('\n', ''),
        })
        if hero:
            USED.add(img_files(hero)[-1][0])
        print(f'{ch["label"]:10s} {words:6d} chữ  {len(imgs):3d} ảnh')
    os.makedirs(os.path.join(OUT, 'book'))
    json.dump({'book': book, 'upcoming': CFG.get('upcoming', []), 'chapters': out},
              open(os.path.join(OUT, 'book', 'chapters.json'), 'w', encoding='utf8'), ensure_ascii=False)
    for f in USED:
        copy_img(f, os.path.join(OUT, 'book', 'img', f))
    # đóng gói zip để tải lên trong WordPress (Giao diện > Theme > Thêm mới > Tải theme lên)
    zpath = shutil.make_archive(os.path.join(root, 'ga-tho-ren'), 'zip', root, 'ga-tho-ren')
    print('ảnh:', len(USED), '| zip:', round(os.path.getsize(zpath) / 1e6, 1), 'MB ->', zpath)


def main():
    global TARGET, OUT
    import sys
    if '--wp' in sys.argv:
        return main_wp()
    if '--artifact' in sys.argv:
        TARGET, OUT = 'artifact', os.path.join(WEB, 'artifact')
        shutil.rmtree(OUT, ignore_errors=True)
    elif '--pages' in sys.argv:
        # GitHub Pages (repo con: https://<user>.github.io/<repo>/): như bản Artifact — đường dẫn tương đối,
        # file phẳng chuong-N.html, một cỡ ảnh — nhưng là trang HTML đầy đủ, mô hình giữ đuôi .glb
        TARGET, OUT = 'pages', os.path.join(WEB, 'docs')
        # giữ các bản cũ (docs/vNN/, ảnh dùng chung ../img) và trang danh sách phiên bản.
        # img/ chỉ thêm, không xoá: tên ảnh theo xref của PDF, PDF xuất lại thì tên đổi -> bản cũ vẫn cần ảnh cũ
        for f in os.listdir(OUT) if os.path.isdir(OUT) else []:
            if re.fullmatch(r'v\d+', f) or f in ('phien-ban.html', 'portfolio', 'img'):   # portfolio: tools/build_portfolio.py
                continue
            p = os.path.join(OUT, f)
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    placements = json.load(open(MANIFEST, encoding='utf8'))['placements'] if os.path.exists(MANIFEST) else []
    os.makedirs(OUT, exist_ok=True)
    # three.module.js (bản chưa nén, 1,3MB) chỉ để đọc mã; trang dùng three.module.min.js
    shutil.copytree(os.path.join(WEB, 'src', 'assets'), os.path.join(OUT, 'assets'), dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('three.module.js'))
    shutil.copytree(os.path.join(WEB, 'src', 'models'), os.path.join(OUT, 'models'), dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('raven.glb'))   # quạ dựng bằng code, không cần file
    if TARGET == 'artifact':
        # claude.ai không phục vụ .glb, và data: URI (glTF JSON nhúng base64) có thể bị CSP chặn.
        # Đổi đuôi thành .wasm (kiểu nhị phân được phục vụ nguyên vẹn); GLTFLoader nhận GLB qua magic bytes.
        for name in (MODEL, MODEL + '-m'):
            glb = os.path.join(OUT, 'models', name + '.glb')
            os.replace(glb, os.path.join(OUT, 'models', name + '.wasm'))
    get_spreads(placements)
    chapters = [c for c in CFG['chapters'] if c.get('published')]
    info = {}
    for i, ch in enumerate(chapters):
        prev = chapters[i - 1] if i else None
        nxt = chapters[i + 1] if i + 1 < len(chapters) else None
        info[ch['n']] = build_chapter(ch, prev, nxt, placements)
        r = info[ch['n']]
        print(f'{ch["label"]:10s} {r["words"]:6d} chữ  {r["imgs"]:3d} ảnh  (neo theo trang: {r["misses"]})')
    trial = build_trial(chapters, placements)
    chars = characters()
    build_characters(chars)
    build_decode(chapters, info, placements)
    build_art()
    build_index(chapters, info, placements, trial, chars)
    if TARGET != 'web':   # chỉ chép những ảnh thật sự dùng
        for f in USED:
            copy_img(f, os.path.join(OUT, 'img', f))
    if TARGET == 'pages':
        open(os.path.join(OUT, '.nojekyll'), 'w').close()   # GitHub Pages phục vụ nguyên file, không qua Jekyll
    missing = set()
    for dp, _, fs in os.walk(OUT):
        for f in fs:
            if f.endswith('.html'):
                for u in re.findall(r'img/[^\s"\']+?\.webp', open(os.path.join(dp, f), encoding='utf8').read()):
                    if not os.path.exists(os.path.join(OUT, u)):
                        missing.add(u)
    if missing:
        print('THIẾU ẢNH:', len(missing), sorted(missing)[:5])
    print('xong ->', OUT)


if __name__ == '__main__':
    main()
