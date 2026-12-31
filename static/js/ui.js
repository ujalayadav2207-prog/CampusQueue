document.querySelectorAll('input[type="password"]').forEach(function (input) {
  var caps = document.createElement('small');
  caps.className = 'caps';
  // Pages with an eye button already have a show-password control;
  // adding a checkbox too duplicates it and squeezes the input.
  if (document.querySelector('.eye')) {
    (input.closest('.password-row') || input).after(caps);
  } else {
    var show = document.createElement('label');
    var box = document.createElement('input');
    box.type = 'checkbox';
    box.onchange = function () { input.type = box.checked ? 'text' : 'password'; };
    show.append(box, ' Show password');
    input.after(show, caps);
  }
  input.addEventListener('keyup', function (e) {
    caps.textContent = e.getModifierState && e.getModifierState('CapsLock') ? ' Caps Lock is ON' : '';
  });
});

var first = document.querySelector('input[type="password"]');
if (first && first.form) {
  var help = document.createElement('details');
  help.className = 'auth-help';
  help.innerHTML = '<summary><b>Trouble logging in?</b></summary><ul>' +
    '<li>Check that you are on the correct page: Student, Staff or Admin.</li>' +
    '<li>Password has at least 12 characters and is case sensitive.</li>' +
    '<li>New here? Students and staff need to sign up first.</li>' +
    '<li>New staff accounts need admin approval.</li>' +
    '<li>Forgot your password? Please contact the admin.</li></ul>';
  first.form.after(help);
}
