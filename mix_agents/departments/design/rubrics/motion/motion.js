/* Mix-Agents motion pack, JS half (framework-free; pairs with motion.css). Ideas after Motion Primitives (MIT).
   Respects prefers-reduced-motion: observers still mark .is-visible so final states show, counters jump to the value. */
(function () {
  document.documentElement.classList.add('js');   // gates the hidden start states in motion.css: no JS, no hidden content
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // 1. reveal + stagger + text effects + pile: one observer, once
  var targets = document.querySelectorAll('.reveal, [data-text-effect], .pile, [data-count], .draw-group');
  document.querySelectorAll('.stagger').forEach(function (p) { Array.prototype.forEach.call(p.children, function (c, i) { c.style.setProperty('--i', i); }); });
  document.querySelectorAll('.pile').forEach(function (p) { p.querySelectorAll('.pill').forEach(function (c, i) { c.style.setProperty('--i', i); if (!c.style.getPropertyValue('--r')) c.style.setProperty('--r', ((i * 37) % 21) - 10); }); });
  document.querySelectorAll('[data-text-effect]').forEach(function (el) {
    var per = el.getAttribute('data-text-effect') || 'word', text = el.textContent, parts = per === 'char' ? text.split('') : text.split(/(\s+)/);
    el.textContent = ''; var i = 0;
    parts.forEach(function (p) { if (/^\s+$/.test(p)) { el.appendChild(document.createTextNode(p)); return; } var s = document.createElement('span'); s.className = 'te'; s.textContent = p; s.style.setProperty('--i', i++); el.appendChild(s); });
  });
  function count(el) {
    var end = parseFloat(el.getAttribute('data-count')), dec = (el.getAttribute('data-decimals') || 0) | 0, suffix = el.getAttribute('data-suffix') || '', prefix = el.getAttribute('data-prefix') || '';
    var fmt = function (v) { return prefix + v.toLocaleString(undefined, { minimumFractionDigits: dec, maximumFractionDigits: dec }) + suffix; };
    if (reduce || !('requestAnimationFrame' in window)) { el.textContent = fmt(end); return; }
    var t0 = null, dur = 1200;
    function step(t) { if (!t0) t0 = t; var k = Math.min(1, (t - t0) / dur); k = 1 - Math.pow(1 - k, 3); el.textContent = fmt(end * k); if (k < 1) requestAnimationFrame(step); }
    requestAnimationFrame(step);
  }
  if ('IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { if (!e.isIntersecting) return; e.target.classList.add('is-visible'); if (e.target.hasAttribute('data-count')) count(e.target); io.unobserve(e.target); });
    }, { rootMargin: '0px 0px -10% 0px', threshold: 0.15 });
    targets.forEach(function (t) { io.observe(t); });
  } else { targets.forEach(function (t) { t.classList.add('is-visible'); if (t.hasAttribute('data-count')) count(t); }); }

  // 2. pointer parallax for [data-parallax] containers (children with .layer and --depth)
  if (!reduce) document.querySelectorAll('[data-parallax]').forEach(function (box) {
    box.addEventListener('pointermove', function (ev) { var r = box.getBoundingClientRect(); box.style.setProperty('--px', ((ev.clientX - r.left) / r.width - 0.5).toFixed(3)); box.style.setProperty('--py', ((ev.clientY - r.top) / r.height - 0.5).toFixed(3)); });
    box.addEventListener('pointerleave', function () { box.style.setProperty('--px', 0); box.style.setProperty('--py', 0); });
  });

  // 3. tilt cards
  if (!reduce) document.querySelectorAll('[data-tilt]').forEach(function (el) {
    var max = parseFloat(el.getAttribute('data-tilt')) || 8;
    el.addEventListener('pointermove', function (ev) { var r = el.getBoundingClientRect(); el.style.setProperty('--ry', (((ev.clientX - r.left) / r.width - 0.5) * 2 * max).toFixed(2)); el.style.setProperty('--rx', (-((ev.clientY - r.top) / r.height - 0.5) * 2 * max).toFixed(2)); });
    el.addEventListener('pointerleave', function () { el.style.setProperty('--rx', 0); el.style.setProperty('--ry', 0); });
  });

  // 4. scroll progress + current-section nav highlight ([data-section-nav] a[href^="#"])
  var bar = document.querySelector('.scroll-progress');
  if (bar && !reduce) { var onScroll = function () { var h = document.documentElement; bar.style.setProperty('--progress', (h.scrollTop / Math.max(1, h.scrollHeight - h.clientHeight)).toFixed(4)); }; addEventListener('scroll', onScroll, { passive: true }); onScroll(); }
  var nav = document.querySelector('[data-section-nav]');
  if (nav && 'IntersectionObserver' in window) {
    var links = nav.querySelectorAll('a[href^="#"]'), map = {};
    links.forEach(function (a) { var s = document.querySelector(a.getAttribute('href')); if (s) map[s.id] = a; });
    var so = new IntersectionObserver(function (entries) { entries.forEach(function (e) { if (e.isIntersecting && map[e.target.id]) { links.forEach(function (a) { a.removeAttribute('aria-current'); }); map[e.target.id].setAttribute('aria-current', 'location'); } }); }, { rootMargin: '-45% 0px -50% 0px' });
    Object.keys(map).forEach(function (id) { so.observe(document.getElementById(id)); });
  }
})();
