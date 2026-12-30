(function () {
var img = document.querySelector('.cqp img.dino');
if (img) {
  var box = document.createElement('div');
  box.className = 'dino-box';
  var pic = function (name, id) {
    return '<image id="' + id + '" href="/static/images/dino-' + name + '.png" width="170" height="172"/>';
  };
  box.innerHTML = '<span class="dino-say">Hi! \uD83D\uDC4B</span>' +
    '<svg class="dino-live" viewBox="0 -4 186 176" role="img" aria-label="Blue dinosaur, click to say hi">' +
    '<g id="d-body">' + pic('base', 'd-base') + pic('lids', 'd-lids') + pic('arm', 'd-arm') + pic('paw', 'd-paw') + '</g></svg>';
  img.replaceWith(box);

  var get = function (id) { return box.querySelector('#' + id); };
  var say = box.querySelector('.dino-say');
  var lids = get('d-lids'), arm = get('d-arm'), paw = get('d-paw'), body = get('d-body');
  lids.style.opacity = arm.style.opacity = 0;

  var blink = function () {
    lids.style.opacity = 1;
    setTimeout(function () { lids.style.opacity = 0; }, 140);
    setTimeout(blink, 2000 + Math.random() * 3000);
  };
  setTimeout(blink, 1500);

  var waveStart = 0, mouse = 0, walk = 0, last = 0;
  var wave = function () { waveStart = performance.now(); say.classList.add('on'); };
  box.addEventListener('click', wave);
  setTimeout(wave, 1000);
  document.addEventListener('mousemove', function (e) { mouse = e.clientX / innerWidth - 0.5; });
  var still = matchMedia('(prefers-reduced-motion: reduce)').matches;

  var frame = function (now) {
    var breathe = 1 + Math.sin(now / 600) * 0.015;
    body.setAttribute('transform', 'translate(85 172) scale(1 ' + breathe + ') translate(-85 -172)');
    if (waveStart && now - waveStart > 2200) {
      say.classList.remove('on');
      waveStart = 0;
    }
    requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}

function fixColours() {
  document.querySelectorAll('.cqs *').forEach(function (el) {
    var node = el, light = false;
    while (node && !node.classList.contains('cqs')) {
      var c = getComputedStyle(node).backgroundColor.match(/[\d.]+/g);
      if (c && (c.length < 4 || Number(c[3]) > 0.5)) {
        light = (Number(c[0]) + Number(c[1]) + Number(c[2])) / 3 > 160;
        break;
      }
      node = node.parentElement;
    }
    el.style.setProperty('color', light ? '#14226b' : '#e0f2fe', 'important');
  });
}
fixColours();
setInterval(fixColours, 1500);
})();

(function () {
  var footer = document.querySelector('footer');
  if (!footer) {
    footer = document.createElement('footer');
    document.body.appendChild(footer);
  }
  var credit = document.createElement('p');
  credit.className = 'cq-credit';
  credit.innerHTML = 'Designed &amp; created by <b>Ujala Yadav</b> \u00B7 \u00A9 2026';
  footer.appendChild(credit);
})();
