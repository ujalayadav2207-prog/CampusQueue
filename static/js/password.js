// Eye button: show or hide the password
const passwordInput = document.getElementById("password");
const eyeButton = document.querySelector(".eye");

eyeButton.addEventListener("click", function () {
  const show = passwordInput.type === "password";

  passwordInput.type = show ? "text" : "password";
  eyeButton.setAttribute("aria-pressed", show);
  eyeButton.setAttribute("aria-label", show ? "Hide password" : "Show password");
  eyeButton.classList.toggle("on", show);
});
