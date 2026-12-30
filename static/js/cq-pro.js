(function () {
var title = document.querySelector('h1');
var old = title && title.closest('section, .hero');
if (!old) return;
var hero = document.createElement('section');
hero.className = 'cqp';
hero.innerHTML = `
<div class="cqp-grid">
  <div>
    <span class="tag">Smarter campus. Less waiting.</span>
    <h1>Skip the Line.<span>Save Your Time.</span></h1>
    <p>Book a token online, watch the queue, and walk over only when your turn is near.</p>
    <a class="btn main" href="/booking">Book Your Token \u2192</a>
    <a class="btn" href="/my-token">Track My Token</a>
  </div>
  <img class="dino" src="/static/images/dino.png" alt="Cute blue dinosaur mascot">
</div>
<div class="cqp-cards">
  <div><b id="cqp-wait">\u2013</b>students waiting now</div>
  <div><b id="cqp-serve">\u2013</b>tokens at counters</div>
  <div><b>\u26A1 Urgent</b>priority tokens</div>
  <div><b>\uD83D\uDCC4 Upload</b>send your print file online</div>
</div>`;
for (var n = 0; n < 14; n++) {
  var b = document.createElement('i');
  b.style.cssText = 'left:' + (n * 7 + 2) + '%;width:' + (8 + n % 4 * 7) + 'px;height:' + (8 + n % 4 * 7) +
    'px;animation-duration:' + (9 + n % 5 * 2) + 's;animation-delay:-' + n + 's';
  hero.appendChild(b);
}
old.before(hero);
old.style.display = 'none';

fetch('/api/queue-board').then(function (r) { return r.json(); }).then(function (d) {
  var count = function (list) { return d.tokens.filter(function (t) { return list.includes(t.status); }).length; };
  document.getElementById('cqp-wait').textContent = count(['Waiting']);
  document.getElementById('cqp-serve').textContent = count(['Serving', 'Ready']);
}).catch(function () {});
})();

document.querySelectorAll('section:not(.cqp)').forEach(function (s) { s.classList.add('cqs'); });
