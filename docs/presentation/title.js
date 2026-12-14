// interface/title_screen.py의 TitleArt를 16:9 발표 화면에 맞춰 그린다.
const updateTitleStage = (() => {
  const cover = document.querySelector('.cover');
  const canvas = cover.querySelector('#title-stage');
  const ctx = canvas.getContext('2d');
  const logo = cover.querySelector('h1');
  const copy = cover.querySelector('.cover-copy');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const colors = ['#51e3ff', '#ff4ba2', '#ffca7d'];
  const bpm = 144;
  const tau = 2 * Math.PI;
  const [cx, cy] = [320, 198];
  const horizon = 279;
  let frame = 0;
  let start = 0;

  // 게임과 동일하게 고정된 입자 배치를 두고 박자에 맞춰 궤적을 늘린다.
  let seed = 28;
  function random() {
    seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
    return seed / 4294967296;
  }
  const particles = Array.from({length:115}, () => {
    const angle = random() * tau;
    return {dx: Math.cos(angle), dy: .73 * Math.sin(angle),
      offset: random(), speed: .12 + .30 * random(), color: colors[Math.floor(random() * 3)]};
  });
  function stroke(x1, y1, x2, y2, color, opacity, width) {
    ctx.strokeStyle = color;
    ctx.globalAlpha = opacity;
    ctx.lineWidth = width;
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.stroke();
  }
  function paint(seconds) {
    const beats = seconds * bpm / 60;
    const phase = beats % 1;
    const impact = Math.exp(-phase * 7);
    ctx.setTransform(canvas.width / 640, 0, 0, canvas.height / 480, 0, 0);
    ctx.clearRect(0, 0, 640, 480);
    for (let x = -640; x <= 1280; x += 96) {
      stroke(cx, horizon, x, 480, '#3364a9', .41, .65);
    }
    for (let i = 0; i < 12; i++) {
      const depth = ((i + phase) / 12) ** 2;
      const y = horizon + depth * 210;
      stroke(0, y, 640, y, '#3282c1', (25 + 100 * depth) / 255, .7);
    }
    for (let band = 0; band < 2; band++) {
      const ripple = (phase + band * .44) % 1;
      ctx.strokeStyle = colors[band];
      ctx.globalAlpha = .54 * (1 - ripple);
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.ellipse(cx, cy, 117.5 + 240 * ripple, 46 + 130 * ripple, 0, 0, tau);
      ctx.stroke();
    }
    for (const {dx, dy, offset, speed, color} of particles) {
      const depth = (offset + seconds * speed) % 1;
      const r = 18 + 370 * depth;
      const trail = 4 + depth * (9 + 28 * impact);
      stroke(cx + (r-trail)*dx, cy + (r-trail)*dy, cx + r*dx, cy + r*dy,
        color, .82 * Math.sin(Math.PI * depth), depth > .65 ? 1.6 : .9);
    }
    ctx.globalAlpha = .34 + .35 * impact;
    for (let i = 0; i < 35; i++) {
      const wave = (1 + Math.sin(i * 1.19 - beats * tau)) / 2;
      const height = 5 + (9 + 24 * impact) * wave;
      ctx.fillStyle = colors[i < 18 ? 0 : 1];
      ctx.beginPath();
      ctx.roundRect(52 + i * 15, 320 - height, 8, height, 3);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
    logo.style.setProperty('--pulse', 1 + .085 * impact);
    logo.style.setProperty('--shift', (6 + 12 * impact) + 'px');
    // 안내 문구가 사라지는 게임과 달리 발표 문장은 계속 읽을 수 있게 한다.
    copy.style.opacity = .93 + .07 * Math.cos(tau * seconds / 1.8);
  }
  function animate(now) {
    paint((now - start) / 1000);
    frame = requestAnimationFrame(animate);
  }
  function update() {
    cancelAnimationFrame(frame);
    if (document.hidden || !cover.classList.contains('current') || reduced.matches) {
      paint(.12);
      return;
    }
    start = performance.now();
    animate(start);
  }
  reduced.addEventListener('change', update);
  document.addEventListener('visibilitychange', update);
  window.addEventListener('beforeprint', () => {
    cancelAnimationFrame(frame);
    paint(.12);
  });
  window.addEventListener('afterprint', update);
  return update;
})();
