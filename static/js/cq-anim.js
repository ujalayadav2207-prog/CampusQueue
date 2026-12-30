var title = document.querySelector('h1');
var hero = title && (title.closest('section') || title.parentElement);
if (hero && hero !== document.body) {
  hero.classList.add('cq-hero');

  [['\uD83C\uDF9F\uFE0F', 8, 15], ['\uD83D\uDDA8\uFE0F', 85, 20], ['\uD83D\uDCDA', 12, 70], ['\u23F0', 82, 68]]
    .forEach(function (item, i) {
      var icon = document.createElement('span');
      icon.className = 'cq-float';
      icon.textContent = item[0];
      icon.style.left = item[1] + '%';
      icon.style.top = item[2] + '%';
      icon.style.animationDelay = i * 0.8 + 's';
      hero.appendChild(icon);
    });

  var line = document.createElement('div');
  line.className = 'cq-line';
  line.innerHTML = '<b>\uD83C\uDFEB</b>';
  for (var i = 0; i < 4; i++) {
    var student = document.createElement('span');
    student.textContent = '\uD83D\uDEB6';
    student.style.animationDelay = i * 2 + 's';
    student.style.transform = 'scaleX(-1)';
    line.appendChild(student);
  }
  var steps = document.createElement('p');
  steps.className = 'cq-steps';
  steps.textContent = 'Book a token \u2192 Relax \u2192 Walk in on your turn';
  hero.append(line, steps);
}

if ('IntersectionObserver' in window) {
  var watcher = new IntersectionObserver(function (entries) {
    entries.forEach(function (e) {
      if (e.isIntersecting) e.target.classList.add('show');
    });
  }, { threshold: 0.1 });
  document.querySelectorAll('section').forEach(function (s) {
    if (s === hero || s.contains(hero)) return;
    s.classList.add('cq-reveal');
    watcher.observe(s);
  });
}
