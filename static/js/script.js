// ---------- Mobile menu ----------
const menuToggle = document.getElementById("menuToggle");
const navMenu = document.getElementById("navMenu");

menuToggle.addEventListener("click", function () {
  const isOpen = navMenu.classList.toggle("open");
  menuToggle.setAttribute("aria-expanded", isOpen);
});

navMenu.addEventListener("click", function (event) {
  if (event.target.tagName === "A") {
    navMenu.classList.remove("open");
    menuToggle.setAttribute("aria-expanded", "false");
  }
});

// ---------- Live Queue Board ----------
function showBoard() {
  const tokens = getTokens();

  document.querySelectorAll(".board").forEach(function (board) {
    const prefix = board.dataset.queue;
    const current = currentToken(tokens, prefix);
    const waiting = orderQueue(tokens, prefix).length;
    const wait = (waiting + (current ? 1 : 0)) * MINUTES_PER_TOKEN;

    let crowd = ["low", "Low crowd"];
    if (waiting >= 3) crowd = ["medium", "Getting busy"];
    if (waiting >= 7) crowd = ["high", "Very busy"];

    // Keep the heading, rebuild the rest
    while (board.children.length > 1) {
      board.lastElementChild.remove();
    }

    board.insertAdjacentHTML("beforeend",
      `<p>Now serving</p>
       <p class="serving">${current ? current.number : "--"}</p>
       <p>${waiting} waiting &middot; new token wait about ${wait} min</p>
       <span class="badge ${crowd[0]}">${crowd[1]}</span>`);
  });
}

window.addEventListener("storage", showBoard);
showBoard();