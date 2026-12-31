
(() => {
  // ---------- Mobile menu ----------

  const menuToggle = document.getElementById("menuToggle");
  const navMenu = document.getElementById("navMenu");

  if (menuToggle && navMenu) {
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
  }

  // ---------- Live Queue Board ----------

  const MINUTES_PER_TOKEN = 5;

  async function getTokens() {
    const response = await fetch("/api/queue-board");

    if (!response.ok) {
      throw new Error("Unable to load live queue.");
    }

    const data = await response.json();
    return data.tokens;
  }

  // Find the token currently being served or marked Ready
  function findCurrentToken(tokens, prefix) {
    return tokens.find(function (token) {
      return token.number.startsWith(prefix) &&
        (token.status === "Serving" || token.status === "Ready");
    });
  }

  // Arrange waiting tokens using the urgent priority rule
  function orderWaitingTokens(tokens, prefix) {
    const queue = tokens
      .filter(function (token) {
        return token.number.startsWith(prefix);
      })
      .sort(function (a, b) {
        return a.id - b.id;
      });

    const urgent = queue.filter(function (token) {
      return token.status === "Waiting" &&
        token.priority === "Urgent";
    });

    const normal = queue.filter(function (token) {
      return token.status === "Waiting" &&
        token.priority !== "Urgent";
    });

    const called = queue
      .filter(function (token) {
        return token.calledAt;
      })
      .sort(function (a, b) {
        return a.calledAt - b.calledAt;
      });

    let streak = 0;

    for (
      let i = called.length - 1;
      i >= 0 && called[i].priority === "Urgent";
      i--
    ) {
      streak++;
    }

    const ordered = [];

    while (urgent.length > 0 || normal.length > 0) {
      const normalTurn = normal.length > 0 &&
        (urgent.length === 0 || streak >= 2);

      if (normalTurn) {
        ordered.push(normal.shift());
        streak = 0;
      } else {
        ordered.push(urgent.shift());
        streak++;
      }
    }

    // Recalled first; fairness position breaks ties (same in all views)
    return ordered
      .map(function (token, index) { return { token: token, index: index }; })
      .sort(function (a, b) {
        return (Number(Boolean(b.token.recalled)) - Number(Boolean(a.token.recalled))) || (a.index - b.index);
      })
      .map(function (entry) { return entry.token; });
  }

  // Create an HTML element safely
  function addElement(parent, tag, text, className) {
    const element = document.createElement(tag);
    element.textContent = text;

    if (className) {
      element.className = className;
    }

    parent.appendChild(element);
    return element;
  }

  // Display one queue card
  function displayQueue(board, tokens) {
    const prefix = board.dataset.queue;

    const current = findCurrentToken(tokens, prefix);
    const waiting = orderWaitingTokens(tokens, prefix);

    const estimatedWait =
      (waiting.length + (current ? 1 : 0)) * MINUTES_PER_TOKEN;

    let crowd = ["low", "Low crowd"];

    if (waiting.length >= 3) {
      crowd = ["medium", "Getting busy"];
    }

    if (waiting.length >= 7) {
      crowd = ["high", "Very busy"];
    }

    // Preserve the original heading
    while (board.children.length > 1) {
      board.lastElementChild.remove();
    }

    addElement(board, "p", "Current status");

    addElement(
      board,
      "p",
      current ? current.number : "Counter is free",
      "serving"
    );

    if (current) {
      addElement(
        board,
        "p",
        "Status: " + current.status
      );
    }

    addElement(
      board,
      "p",
      waiting.length + " waiting · New token wait about " +
        estimatedWait + " min"
    );

    addElement(
      board,
      "span",
      crowd[1],
      "badge " + crowd[0]
    );

    // Show waiting token numbers
    if (waiting.length > 0) {
      addElement(board, "h4", "Waiting Tokens");

      const list = addElement(board, "ul", "");

      waiting.forEach(function (token) {
        addElement(
          list,
          "li",
          token.number + " - " + token.priority
        );
      });
    }
  }

  // Fetch and refresh both queues
  let boardInFlight = false;
  async function showBoard() {
    if (boardInFlight || document.hidden) return;
    boardInFlight = true;
    try {
      const tokens = await getTokens();

      document.querySelectorAll(".board").forEach(function (board) {
        displayQueue(board, tokens);
      });

    } catch (error) {
      console.error("Live Queue Error:", error);

      document.querySelectorAll(".board").forEach(function (board) {
        let message = board.querySelector(".queue-error");

        if (!message) {
          message = addElement(
            board,
            "p",
            "Unable to load queue. Please try again.",
            "queue-error"
          );
        }
      });
    } finally {
      boardInFlight = false;
    }
  }

  // Initial load
  showBoard();

  // Refresh every 5 seconds
  setInterval(showBoard, 12000);

  // Refresh immediately when the tab becomes visible again
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) showBoard();
  });

  // Refresh when another browser tab changes
  window.addEventListener("storage", showBoard);

})();
