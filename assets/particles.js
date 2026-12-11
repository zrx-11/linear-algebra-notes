(function () {
  'use strict';
  var canvas = document.getElementById('particle-bg');
  if (!canvas) return;
  var ctx = canvas.getContext('2d');
  if (!ctx) return;

  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var accentRGB = '242,200,121';
  var baseRGB = '233,230,223';
  var alphaScale = 1;
  var glyphs = ['∑', '∫', 'λ', 'θ', '∇', '√', '∈', '≈', 'x', 'v', 'A', 'π'];
  var W = 0, H = 0, dpr = 1;
  var particles = [], symbols = [], sparks = [];
  var mouse = { x: -9999, y: -9999, active: false };
  var raf = null;

  function rand(a, b) { return a + Math.random() * (b - a); }

  function makeParticle() {
    return {
      x: rand(0, W), y: rand(0, H),
      vx: rand(-0.16, 0.16), vy: rand(-0.16, 0.16),
      r: rand(0.6, 2.0), a: rand(0.10, 0.38),
      gold: Math.random() < 0.24
    };
  }

  function makeSymbol() {
    return {
      x: rand(0, W), y: rand(0, H),
      vx: rand(-0.06, 0.06), vy: rand(-0.10, -0.03),
      size: rand(14, 26), a: rand(0.035, 0.085),
      ch: glyphs[Math.floor(Math.random() * glyphs.length)]
    };
  }

  function resize() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    W = window.innerWidth;
    H = window.innerHeight;
    canvas.width = Math.floor(W * dpr);
    canvas.height = Math.floor(H * dpr);
    canvas.style.width = W + 'px';
    canvas.style.height = H + 'px';
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    var count = Math.max(34, Math.min(110, Math.round(W * H / 17000)));
    particles = Array.from({ length: count }, makeParticle);
    symbols = Array.from({ length: Math.min(14, Math.round(count / 8)) }, makeSymbol);
    sparks.length = 0;
    if (reduce) draw();
  }

  function draw() {
    ctx.clearRect(0, 0, W, H);
    var i, j, p, q, dx, dy, d2, rgb;

    for (i = 0; i < particles.length; i++) {
      p = particles[i];
      for (j = i + 1; j < particles.length; j++) {
        q = particles[j];
        dx = p.x - q.x; dy = p.y - q.y; d2 = dx * dx + dy * dy;
        if (d2 < 11000) {
          rgb = (p.gold || q.gold) ? accentRGB : baseRGB;
          ctx.strokeStyle = 'rgba(' + rgb + ',' + ((1 - d2 / 11000) * 0.11 * alphaScale).toFixed(3) + ')';
          ctx.lineWidth = 0.6;
          ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(q.x, q.y); ctx.stroke();
        }
      }
    }

    for (i = 0; i < particles.length; i++) {
      p = particles[i];
      ctx.fillStyle = 'rgba(' + (p.gold ? accentRGB : baseRGB) + ',' + (p.a * alphaScale).toFixed(3) + ')';
      ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2); ctx.fill();
    }

    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    for (i = 0; i < symbols.length; i++) {
      var s = symbols[i];
      ctx.font = '300 ' + s.size + 'px "Helvetica Neue", Arial, sans-serif';
      ctx.fillStyle = 'rgba(' + accentRGB + ',' + (s.a * alphaScale).toFixed(3) + ')';
      ctx.fillText(s.ch, s.x, s.y);
    }

    for (i = sparks.length - 1; i >= 0; i--) {
      var k = sparks[i];
      ctx.fillStyle = 'rgba(' + accentRGB + ',' + (k.life * 0.8 * alphaScale).toFixed(3) + ')';
      ctx.beginPath(); ctx.arc(k.x, k.y, k.r, 0, Math.PI * 2); ctx.fill();
    }
  }

  function frame() {
    var i, p, dx, dy, d2, d, f;
    for (i = 0; i < particles.length; i++) {
      p = particles[i];
      if (mouse.active) {
        dx = p.x - mouse.x; dy = p.y - mouse.y; d2 = dx * dx + dy * dy;
        if (d2 < 18000 && d2 > 4) {
          d = Math.sqrt(d2);
          f = (1 - d / 134) * 0.045;
          p.vx += dx / d * f;
          p.vy += dy / d * f;
        }
      }
      p.vx *= 0.992; p.vy *= 0.992;
      p.x += p.vx; p.y += p.vy;
      if (p.x < -30) p.x = W + 30; else if (p.x > W + 30) p.x = -30;
      if (p.y < -30) p.y = H + 30; else if (p.y > H + 30) p.y = -30;
    }
    for (i = 0; i < symbols.length; i++) {
      var s = symbols[i];
      s.x += s.vx; s.y += s.vy;
      if (s.y < -40) { s.y = H + 40; s.x = rand(0, W); }
      if (s.x < -40) s.x = W + 40; else if (s.x > W + 40) s.x = -40;
    }
    for (i = sparks.length - 1; i >= 0; i--) {
      var k = sparks[i];
      k.x += k.vx; k.y += k.vy;
      k.vx *= 0.96; k.vy *= 0.96;
      k.life -= 0.02;
      if (k.life <= 0) sparks.splice(i, 1);
    }
    draw();
    raf = window.requestAnimationFrame(frame);
  }

  window.addEventListener('pointermove', function (e) {
    mouse.x = e.clientX; mouse.y = e.clientY; mouse.active = true;
    if (!reduce && Math.random() < 0.55) {
      sparks.push({
        x: e.clientX, y: e.clientY,
        vx: rand(-1.8, 1.8), vy: rand(-1.8, 1.8),
        life: 1, r: rand(0.8, 2.0)
      });
      if (sparks.length > 90) sparks.shift();
    }
  }, { passive: true });

  document.addEventListener('mouseleave', function () { mouse.active = false; });
  window.addEventListener('blur', function () { mouse.active = false; });
  window.addEventListener('resize', resize);
  document.addEventListener('visibilitychange', function () {
    if (document.hidden) {
      if (raf) window.cancelAnimationFrame(raf);
      raf = null;
    } else if (!raf && !reduce) {
      raf = window.requestAnimationFrame(frame);
    }
  });

  window.__setParticleTheme = function (theme) {
    if (theme === 'light') {
      accentRGB = '232,84,138';
      baseRGB = '43,43,43';
      alphaScale = 0.62;
    } else {
      accentRGB = '242,200,121';
      baseRGB = '233,230,223';
      alphaScale = 1;
    }
    draw();
  };
  if (document.body.dataset.theme === 'light') window.__setParticleTheme('light');

  resize();
  if (!reduce) raf = window.requestAnimationFrame(frame);
})();
