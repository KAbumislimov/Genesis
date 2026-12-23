/* Подсветка за курсором (2026-12-23): рамки и фон кнопок/иконок/карточек рядом
   с мышью мягко светятся, свечение плавно идёт за курсором (как «reveal»-эффект).
   Отдельный дочерний слой .rv-glow — не трогает ::before/::after самих кнопок. */
(function () {
  if (window.__rvLoaded) return; window.__rvLoaded = true;
  if (window.matchMedia && matchMedia('(pointer: coarse)').matches) return;   // телефоны/планшеты — без эффекта

  var SEL = [
    'button', 'a.btn', '.btn', '.btn3', '.chip', '.pad', '.sx', '.key', '.rocker', '.auto-b',
    '.cr-btn', '.cr-hv', '.strip-sel', '.strip', '.cnt', '.card', '.rail a', '.rail button',
    '.nav-link', '.list-group-item', '.cpm-pill', '.estop', '.knob4', '.sec-h .sel'
  ].join(',');
  var EXCLUDE = 'select, input, textarea, .rv-skip, .rv-skip *';
  var R = 150;                    // радиус «чутья» вокруг курсора, px
  var els = [], mx = -1e5, my = -1e5, raf = 0, lit = new Set();

  var css = document.createElement('style');
  css.textContent =
    '.rv-glow{position:absolute;inset:0;border-radius:inherit;pointer-events:none;z-index:1;opacity:0;transition:opacity .35s ease;' +
      'background:radial-gradient(160px circle at var(--rv-x,-999px) var(--rv-y,-999px),rgba(255,196,110,.22),transparent 65%)}' +
    '.rv-glow::after{content:"";position:absolute;inset:0;border-radius:inherit;padding:2px;' +
      'background:radial-gradient(130px circle at var(--rv-x,-999px) var(--rv-y,-999px),rgba(255,230,170,1),rgba(255,160,60,.6) 40%,transparent 75%);' +
      '-webkit-mask:linear-gradient(#000 0 0) content-box,linear-gradient(#000 0 0);-webkit-mask-composite:xor;mask-composite:exclude}' +
    '.rv-on>.rv-glow{opacity:1}' +
    '.rv-on{transition:box-shadow .3s ease}' +
    '.rv-hot{box-shadow:0 0 22px rgba(255,170,60,.35)}';
  document.head.appendChild(css);

  function collect() {
    els = Array.prototype.filter.call(document.querySelectorAll(SEL), function (e) { return !e.matches(EXCLUDE); });
  }
  function ensure(el) {
    var g = el.lastElementChild;
    if (g && g.classList.contains('rv-glow')) return;
    if (getComputedStyle(el).position === 'static') el.style.position = 'relative';
    g = document.createElement('span'); g.className = 'rv-glow'; g.setAttribute('aria-hidden', 'true');
    el.appendChild(g);
  }
  function off(el) { el.classList.remove('rv-on', 'rv-hot'); lit.delete(el); }

  function frame() {
    raf = 0;
    var vw = innerWidth, vh = innerHeight;
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      if (!el.isConnected) { if (lit.has(el)) off(el); continue; }
      var r = el.getBoundingClientRect();
      if (r.width === 0 || r.bottom < 0 || r.top > vh || r.right < 0 || r.left > vw) { if (lit.has(el)) off(el); continue; }
      var dx = Math.max(r.left - mx, 0, mx - r.right), dy = Math.max(r.top - my, 0, my - r.bottom);
      if (dx < R && dy < R && (dx * dx + dy * dy) < R * R) {
        ensure(el);
        el.style.setProperty('--rv-x', (mx - r.left) + 'px');
        el.style.setProperty('--rv-y', (my - r.top) + 'px');
        if (!lit.has(el)) { el.classList.add('rv-on'); lit.add(el); }
        el.classList.toggle('rv-hot', dx === 0 && dy === 0 && r.width < 400);
      } else if (lit.has(el)) off(el);
    }
  }
  function req() { if (!raf) raf = requestAnimationFrame(frame); }

  document.addEventListener('pointermove', function (e) { mx = e.clientX; my = e.clientY; req(); }, {passive: true});
  document.addEventListener('scroll', req, {passive: true, capture: true});
  document.addEventListener('pointerleave', function () { mx = my = -1e5; req(); });
  window.addEventListener('blur', function () { mx = my = -1e5; req(); });

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', collect); else collect();
  setInterval(collect, 2500);      // новые кнопки (динамически добавленные) подхватываются сами
})();
