"""Ảnh đại diện nhân vật (WebP 240x320, nền trong suốt) chụp từ chính trình xem 3D của trang nhân vật.

    python tools/build.py --pages          # (trang nhan-vat.html phải có trong docs/)
    python tools/chars/thumbs.py [key...]  # -> src/models/chars/<key>.webp
    python tools/build.py --pages          # build lại để trang chủ / danh sách dùng ảnh mới

Mở docs/ bằng một máy chủ tạm, nạp nhan-vat.html?shot=<key> (chars.js ẩn giao diện, giữ góc nhìn ban đầu),
chụp khung 3D bằng Edge không giao diện (Playwright).
"""
import asyncio, functools, http.server, io, json, os, sys, threading
from PIL import Image
from playwright.async_api import async_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.dirname(os.path.dirname(HERE))
DOCS = os.path.join(WEB, 'docs')
OUT = os.path.join(WEB, 'src', 'models', 'chars')
W, H = 240, 320


def serve():
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=DOCS)
    h.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


async def main(keys):
    srv = serve()
    base = f'http://127.0.0.1:{srv.server_port}/'
    async with async_playwright() as p:
        br = await p.chromium.launch(channel='msedge', args=['--use-angle=d3d11', '--ignore-gpu-blocklist'])
        pg = await br.new_page(viewport={'width': W * 2, 'height': H * 2}, device_scale_factor=1)
        for k in keys:
            await pg.goto(base + 'nhan-vat.html?shot=' + k)
            for _ in range(120):
                if await pg.evaluate('!!window.SHOT_READY'):
                    break
                await asyncio.sleep(.5)
            else:
                print('quá thời gian', k)
                continue
            await asyncio.sleep(.5)
            png = await (await pg.query_selector('#cv-canvas')).screenshot(omit_background=True)
            im = Image.open(io.BytesIO(png)).convert('RGBA').resize((W, H), Image.LANCZOS)
            dst = os.path.join(OUT, k + '.webp')
            im.save(dst, 'WEBP', quality=82, method=6)
            print(k, os.path.getsize(dst) // 1024, 'KB')
        await br.close()
    srv.shutdown()


if __name__ == '__main__':
    keys = sys.argv[1:] or [c['key'] for c in json.load(open(os.path.join(HERE, 'characters.json'), encoding='utf8'))['characters']
                            if os.path.exists(os.path.join(OUT, c['key'] + '.glb'))]
    asyncio.run(main(keys))
