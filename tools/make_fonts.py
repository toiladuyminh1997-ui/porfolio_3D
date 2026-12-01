"""Chuyển phông dùng trong bản dàn trang (cài trong Windows) sang woff2 cho web, chỉ giữ chữ Latin + tiếng Việt.

    python tools/make_fonts.py   ->  src/assets/fonts/*.woff2

Đúng bộ phông của "dan trang 3_v2.pdf":
  UTM / SVN Aptima      chữ thân, tiêu đề chương, đầu trang     -> aptima-*.woff2
  #9Slide05 Aphrodite   "Dwarf in Wonderland", "Lời mở đầu"     -> aphrodite.woff2
  Lora                  câu trích dẫn trên trang                -> lora-*.woff2  (phông biến thiên -> bản tĩnh 400)
  Roboto Flex           một số đoạn chữ thân                     -> roboto-flex.woff2 (Roboto Regular tĩnh)
(Minion Pro của số trang không có trên máy -> dùng serif hệ thống.)
"""
import os
from fontTools import subset
from fontTools.ttLib import TTFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), 'src', 'assets', 'fonts')
DIRS = [r'C:\Windows\Fonts', os.path.join(os.environ.get('LOCALAPPDATA', ''), r'Microsoft\Windows\Fonts')]
FONTS = {
    'aptima-regular': ('UTM Aptima.ttf', None),
    'aptima-italic': ('UTM AptimaItalic.ttf', None),
    'aptima-bold': ('UTM AptimaBold.ttf', None),
    'aphrodite': ('#9Slide05 Aphrodite Pro.ttf', None),
    'lora-regular': ('Lora-VariableFont_wght.ttf', {'wght': 400}),
    'lora-italic': ('Lora-Italic-VariableFont_wght.ttf', {'wght': 400}),
    # Roboto Flex biến thiên (13 trục) lỗi khi cắt bản tĩnh -> Roboto Regular tĩnh (gần như giống hệt ở cỡ chữ đọc)
    'roboto-flex': ('Roboto-Regular.ttf', None),
}
UNICODES = ('U+0000-00FF,U+0100-024F,U+0300-036F,U+1EA0-1EF9,U+2000-206F,U+20AB,U+2190-21FF,'
            'U+2600-27BF,U+FEFF,U+FFFD')


def find(file):
    for d in DIRS:
        p = os.path.join(d, file)
        if os.path.exists(p):
            return p
    return None


os.makedirs(OUT, exist_ok=True)
for name, (file, axes) in FONTS.items():
    src = find(file)
    if not src:
        print('thiếu', file)
        continue
    f = TTFont(src)
    if axes and 'fvar' in f:
        from fontTools.varLib import instancer
        have = {a.axisTag for a in f['fvar'].axes}
        f = instancer.instantiateVariableFont(f, {k: v for k, v in axes.items() if k in have})
    opts = subset.Options()
    opts.flavor = 'woff2'
    opts.layout_features = ['*']
    opts.name_IDs = ['*']
    opts.notdef_outline = True
    s = subset.Subsetter(opts)
    s.populate(unicodes=subset.parse_unicodes(UNICODES))
    s.subset(f)
    dst = os.path.join(OUT, name + '.woff2')
    f.flavor = 'woff2'
    f.save(dst)
    print(name, os.path.getsize(dst) // 1024, 'KB')
