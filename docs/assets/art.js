/* Trang Art: bấm tranh -> xem lớn; ← → / vuốt để chuyển, Esc để đóng; #tranh-N mở thẳng một tranh */
(() => {
  const grid = document.getElementById('art-grid'), lb = document.getElementById('art-lb');
  if (!grid || !lb) return;
  const items = [...grid.querySelectorAll('.art-it')], img = document.getElementById('art-lb-img'), n = document.getElementById('art-lb-n');
  let cur = -1;
  const pre = i => { if (items[i]) { const im = new Image(); im.src = items[i].href; } };
  function show(i, push = true) {
    cur = (i + items.length) % items.length;
    img.src = items[cur].href;
    img.style.animation = 'none'; void img.offsetWidth; img.style.animation = '';
    n.textContent = `${cur + 1} / ${items.length}`;
    lb.hidden = false;
    document.documentElement.style.overflow = 'hidden';
    pre(cur + 1); pre(cur - 1);
    if (push) history.replaceState(null, '', '#tranh-' + (cur + 1));
  }
  function close() {
    lb.hidden = true; cur = -1; img.removeAttribute('src');
    document.documentElement.style.overflow = '';
    history.replaceState(null, '', location.pathname + location.search);
  }
  grid.addEventListener('click', e => {
    const a = e.target.closest('.art-it');
    if (!a) return;
    e.preventDefault();
    show(+a.dataset.i);
  });
  document.getElementById('art-prev').onclick = e => { e.stopPropagation(); show(cur - 1); };
  document.getElementById('art-next').onclick = e => { e.stopPropagation(); show(cur + 1); };
  document.getElementById('art-lb-x').onclick = e => { e.stopPropagation(); close(); };
  lb.addEventListener('click', e => { if (e.target === lb) close(); });
  addEventListener('keydown', e => {
    if (cur < 0) return;
    if (e.key === 'Escape') close();
    if (e.key === 'ArrowRight') show(cur + 1);
    if (e.key === 'ArrowLeft') show(cur - 1);
  });
  let tx = null;
  lb.addEventListener('touchstart', e => { tx = e.touches[0].clientX; }, { passive: true });
  lb.addEventListener('touchend', e => {
    if (tx == null) return;
    const d = e.changedTouches[0].clientX - tx; tx = null;
    if (Math.abs(d) > 50) show(cur + (d < 0 ? 1 : -1));
  }, { passive: true });
  const m = location.hash.match(/^#tranh-(\d+)/);
  if (m) show(+m[1] - 1, false);
})();
