(function () {
  const themeBtn = document.getElementById('theme-toggle');
  let theme = 'dark';
  try { theme = localStorage.getItem('la-theme') || 'dark'; } catch (e) {}
  if (theme !== 'light') theme = 'dark';
  document.body.dataset.theme = theme;
  if (window.__setParticleTheme) window.__setParticleTheme(theme);
  function syncThemeBtn() {
    if (!themeBtn) return;
    themeBtn.textContent = theme === 'dark' ? '☀' : '☾';
    themeBtn.title = theme === 'dark' ? '切换到明亮主题' : '切换到黑暗主题';
    themeBtn.setAttribute('aria-label', themeBtn.title);
  }
  syncThemeBtn();
  if (themeBtn) {
    themeBtn.addEventListener('click', function () {
      theme = theme === 'dark' ? 'light' : 'dark';
      document.body.dataset.theme = theme;
      try { localStorage.setItem('la-theme', theme); } catch (e) {}
      syncThemeBtn();
      if (window.__setParticleTheme) window.__setParticleTheme(theme);
    });
  }

  const sidebar = document.getElementById('sidebar');
  const toc = document.getElementById('toc');
  const toggle = document.getElementById('sidebar-toggle');
  const search = document.getElementById('toc-search');
  const back = document.getElementById('back-to-top');
  const links = Array.from(toc.querySelectorAll('a'));

  toggle.addEventListener('click', function () {
    document.body.classList.toggle('sidebar-open');
  });
  toc.addEventListener('click', function (e) {
    const link = e.target.closest('a');
    if (!link) return;
    document.body.classList.remove('sidebar-open');
    if (e.target.classList.contains('toc-caret')) return;
  });

  toc.querySelectorAll('.toc-l1').forEach(function (head) {
    const caret = head.querySelector('.toc-caret');
    caret.addEventListener('click', function (e) {
      e.preventDefault();
      head.parentElement.classList.toggle('collapsed');
    });
  });

  if (search) {
    search.addEventListener('input', function () {
      const q = search.value.trim().toLowerCase();
      links.forEach(function (a) { a.classList.remove('hidden'); });
      if (!q) return;
      links.forEach(function (a) {
        if (a.textContent.toLowerCase().includes(q)) return;
        a.classList.add('hidden');
      });
      toc.querySelectorAll('.toc-chapter').forEach(function (ch) {
        const anyVisible = Array.from(ch.querySelectorAll('a')).some(function (a) {
          return !a.classList.contains('hidden');
        });
        ch.classList.toggle('hidden', !anyVisible);
        if (anyVisible) ch.classList.remove('collapsed');
      });
    });
  }

  const targets = links.map(function (a) {
    return document.getElementById(decodeURIComponent(a.getAttribute('href').slice(1)));
  }).filter(Boolean);

  let ticking = false;
  function updateActive() {
    const y = window.scrollY + 90;
    let active = null;
    for (const el of targets) {
      if (el.getBoundingClientRect().top + window.scrollY <= y) active = el.id;
      else break;
    }
    links.forEach(function (a) {
      a.classList.toggle('active', a.getAttribute('href') === '#' + active);
    });
    back.classList.toggle('show', window.scrollY > 500);
    ticking = false;
  }
  window.addEventListener('scroll', function () {
    if (!ticking) { window.requestAnimationFrame(updateActive); ticking = true; }
  }, { passive: true });
  updateActive();

  back.addEventListener('click', function () {
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });

  if (window.MathJax && window.MathJax.typesetPromise) {
    window.MathJax.typesetPromise();
  }
})();
