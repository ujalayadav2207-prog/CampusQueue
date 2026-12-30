(() => {
  // Live queue cards me book buttons
  const links = {
    P: ["/booking?service=print", "Book Printing \u2192"],
    O: ["/booking?service=office", "Visit Office \u2192"]
  };

  document.querySelectorAll("#live .board").forEach(function (board) {
    function addButton() {
      if (board.querySelector(".cq-btn")) return;
      const [url, label] = links[board.dataset.queue];
      const button = document.createElement("a");
      button.className = "cq-btn";
      button.href = url;
      button.textContent = label;
      board.appendChild(button);
    }
    addButton();
    // home.js card ko baar baar banata hai, isliye button wapas jodo
    new MutationObserver(addButton).observe(board, { childList: true });
  });

  // Dino helper
  const helper = document.createElement("div");
  helper.className = "cq-helper";
  helper.innerHTML = `
    <div class="cq-bubble">
      <strong>Hi! \uD83D\uDC4B</strong>
      <p>Main aapki help karun?</p>
      <a href="/booking">Token book karo</a>
      <a href="/my-token">Mera token dekho</a>
      <a href="#live">Queue dekho</a>
    </div>
    <button type="button" class="cq-dino" aria-label="Dino helper" aria-expanded="true">\uD83E\uDD95</button>`;
  document.body.appendChild(helper);

  const bubble = helper.querySelector(".cq-bubble");
  const dino = helper.querySelector(".cq-dino");

  // Hero wali dino photo use karo
  const heroImage = document.querySelector(".hero img, #home img");
  if (heroImage) {
    const picture = document.createElement("img");
    picture.src = heroImage.src;
    picture.alt = "";
    dino.replaceChildren(picture);
  }

  function showBubble(show) {
    bubble.hidden = !show;
    dino.setAttribute("aria-expanded", show);
  }

  dino.addEventListener("click", function () { showBubble(bubble.hidden); });
  bubble.addEventListener("click", function () { showBubble(false); });
  if (window.matchMedia("(max-width: 760px)").matches) showBubble(false);
  setTimeout(function () {
    if (!helper.matches(":hover, :focus-within")) showBubble(false);
  }, 8000);
})();