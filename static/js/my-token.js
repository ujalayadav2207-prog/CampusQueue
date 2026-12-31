const tokenList = document.getElementById("token-list");

// CSRF token placed in the page by Flask
const csrfToken = document
  .querySelector('meta[name="csrf-token"]')
  .getAttribute("content");

// Queue settings
const MINUTES_PER_TOKEN = 5;
const MAX_URGENT_IN_ROW = 2;

// ---------- Create text elements ----------

function addLine(card, tag, text) {
  const element = document.createElement(tag);
  element.textContent = text;
  card.appendChild(element);
}

// ---------- Fetch tokens from Flask ----------

async function getMyTokens() {
  const response = await fetch("/api/my-tokens");

  if (!response.ok) {
    throw new Error("Unable to load your tokens.");
  }

  const data = await response.json();
  return data.tokens || [];
}

// Public queue data for queue calculations
async function getAllTokens() {
  const response = await fetch("/api/queue-board");

  if (!response.ok) {
    throw new Error("Unable to load queue information.");
  }

  const data = await response.json();
  return data.tokens || [];
}

// ---------- Queue logic ----------

function currentToken(tokens, prefix) {
  return tokens.find(function (token) {
    return token.number.startsWith(prefix) &&
      (token.status === "Serving" || token.status === "Ready");
  });
}

// Arrange tokens using FIFO order and priority fairness
function orderQueue(tokens, prefix) {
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

  const order = [];

  while (urgent.length > 0 || normal.length > 0) {
    const normalTurn = normal.length > 0 &&
      (urgent.length === 0 || streak >= MAX_URGENT_IN_ROW);

    if (normalTurn) {
      order.push(normal.shift());
      streak = 0;
    } else {
      order.push(urgent.shift());
      streak++;
    }
  }

  // Recalled first; fairness position breaks ties (same in all views)
  return order
    .map(function (token, index) { return { token: token, index: index }; })
    .sort(function (a, b) {
      return (Number(Boolean(b.token.recalled)) - Number(Boolean(a.token.recalled))) || (a.index - b.index);
    })
    .map(function (entry) { return entry.token; });
}

function peopleAhead(tokens, number) {
  const prefix = number.charAt(0);

  const position = orderQueue(tokens, prefix).findIndex(
    function (token) {
      return token.number === number;
    }
  );

  if (position === -1) {
    return 0;
  }

  return position +
    (currentToken(tokens, prefix) ? 1 : 0);
}

// ---------- Cancel token through Flask ----------

async function cancelToken(number) {
  if (!confirm("Cancel token " + number + "?")) {
    return;
  }

  try {
    const response = await fetch(
      "/api/tokens/" + encodeURIComponent(number) + "/cancel",
      {
        method: "POST",
        headers: {
          "X-CSRFToken": csrfToken
        }
      }
    );

    // CSRF errors return an HTML page, not JSON
    const data = await response.json().catch(function () {
      return {};
    });

    if (!response.ok) {
      throw new Error(
        data.error || "Unable to cancel token. Refresh the page and try again."
      );
    }

    await showTokens(true);

  } catch (error) {
    alert(error.message);
  }
}

// ---------- Walking-time setting ----------

const walkInput = document.getElementById("walk");

walkInput.value = localStorage.getItem("campusQueueWalk") || 5;

walkInput.addEventListener("input", function () {
  localStorage.setItem("campusQueueWalk", walkInput.value);
  showTokens(true);
});

// ---------- Alerts ----------

function addAlert(card, type, text) {
  const element = document.createElement("p");
  element.className = "alert " + type;
  element.textContent = text;
  card.appendChild(element);
}

// ---------- Display tokens ----------

let tokensInFlight = false;
async function showTokens(force) {
  if (tokensInFlight || (document.hidden && !force)) return;
  tokensInFlight = true;
  try {
    const tokens = await getMyTokens();
    const allTokens = await getAllTokens();

    tokenList.innerHTML = "";

    if (tokens.length === 0) {
      const empty = document.createElement("p");
      empty.className = "empty-state";
      empty.textContent = "You have no tokens yet.";
      const hint = document.createElement("small");
      hint.textContent = " Book your first token and it will appear here.";
      empty.appendChild(hint);
      tokenList.appendChild(empty);
      return;
    }

    tokens.forEach(function (token) {
      const card = document.createElement("div");
      card.className = "token-card";

      addLine(card, "h2", token.number);
      addLine(card, "p", `${token.service} (${token.priority})`);
      addLine(card, "p", `Status: ${token.status}`);
      if (token.service === "Print Shop" && token.price != null) {
        addLine(card, "p", `${token.pages} pages x ${token.copies} copies, ${token.colour} - \u20B9${token.price}`);
      }

      if (token.status === "Serving") {
        addAlert(card, "go", "It is your turn. Please go to the counter.");
      }

      if (token.status === "Ready") {
        addAlert(card, "go", "Ready! Please collect it from the counter.");
      }

      if (token.status === "Waiting") {
        const ahead = peopleAhead(allTokens, token.number);

        addLine(card, "p", `People ahead: ${ahead}`);

        const estimatedWait = ahead * MINUTES_PER_TOKEN;

        addLine(
          card,
          "p",
          `Estimated wait: ${estimatedWait} minutes`
        );

        const spare = estimatedWait - Number(walkInput.value);

        if (spare <= 0) {
          addAlert(card, "go", "Leave now!");
        } else {
          addAlert(card, "later", `Leave in about ${spare} minutes.`);
        }

        const button = document.createElement("button");

        button.type = "button";
        button.className = "cancel-btn";
        button.textContent = "Cancel Token";

        button.addEventListener("click", function () {
          cancelToken(token.number);
        });

        card.appendChild(button);
      }

      tokenList.appendChild(card);
    });

  } catch (error) {
    tokenList.innerHTML = "";
    addLine(tokenList, "p", error.message);
  } finally {
    tokensInFlight = false;
  }
}

// ---------- Refresh tokens across devices ----------

showTokens(true);

setInterval(showTokens, 15000);

// Refresh immediately when the tab becomes visible again
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) showTokens(true);
});