const panels = document.querySelectorAll(".queue-panel[data-queue]");

// ---------- CSRF protection ----------

const csrfToken = document.querySelector(
  'meta[name="csrf-token"]'
)?.content;

function getHeaders(json = false) {
  const headers = {
    "X-CSRFToken": csrfToken
  };

  if (json) {
    headers["Content-Type"] = "application/json";
  }

  return headers;
}

// ---------- Fetch all tokens from Flask ----------

async function getTokens() {
  const response = await fetch("/api/tokens");

  if (response.status === 401 || response.status === 403) {
    window.location.href = "/staff/login";
    throw new Error("Your staff session has expired. Please log in again.");
  }

  if (!response.ok) {
    throw new Error("Unable to load queue information.");
  }

  const data = await response.json();
  return data.tokens;
}

// ---------- Queue logic ----------

function currentToken(tokens, prefix) {
  return tokens.find(function (token) {
    return token.number.startsWith(prefix) &&
      (token.status === "Serving" || token.status === "Ready");
  });
}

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
      (urgent.length === 0 || streak >= 2);

    if (normalTurn) {
      order.push(normal.shift());
      streak = 0;
    } else {
      order.push(urgent.shift());
      streak++;
    }
  }

  return order;
}

// ---------- Staff API actions ----------

async function callNext(prefix) {
  try {
    const response = await fetch(
      `/api/staff/${prefix}/next`,
      {
        method: "POST",
        headers: getHeaders()
      }
    );

    const data = await response.json();

    if (response.status === 401 || response.status === 403) {
      window.location.href = "/staff/login";
      return;
    }

    if (!response.ok) {
      throw new Error(data.error || "Unable to call next token.");
    }

    await showQueues();

  } catch (error) {
    alert(error.message);
    await showQueues();
  }
}

async function updateCurrent(prefix, status) {
  try {
    const response = await fetch(
      `/api/staff/${prefix}/status`,
      {
        method: "POST",
        headers: getHeaders(true),
        body: JSON.stringify({
          status: status
        })
      }
    );

    const data = await response.json();

    if (response.status === 401 || response.status === 403) {
      window.location.href = "/staff/login";
      return;
    }

    if (!response.ok) {
      throw new Error(data.error || "Unable to update token.");
    }

    await showQueues();

  } catch (error) {
    alert(error.message);
    await showQueues();
  }
}

// ---------- Create HTML elements ----------

function addElement(parent, tag, text, className) {
  const element = document.createElement(tag);
  element.textContent = text;

  if (className) {
    element.className = className;
  }

  parent.appendChild(element);
  return element;
}

function addButton(parent, text, enabled, onClick) {
  const button = addElement(parent, "button", text);

  button.type = "button";
  button.disabled = !enabled;
  button.addEventListener("click", onClick);
}

// ---------- Display queues ----------

async function showQueues() {
  try {
    const tokens = await getTokens();

    panels.forEach(function (panel) {
      const prefix = panel.dataset.queue;

      const current = currentToken(tokens, prefix);
      const waiting = orderQueue(tokens, prefix);

      // Preserve heading
      while (panel.children.length > 1) {
        panel.lastElementChild.remove();
      }

      addElement(
        panel,
        "p",
        current
          ? `${current.number} - ${current.status}`
          : "Counter is free",
        "now-serving"
      );

      const actions = addElement(panel, "div", "", "actions");

      addButton(
        actions,
        "Next",
        !current && waiting.length > 0,
        function () {
          callNext(prefix);
        }
      );

      addButton(
        actions,
        "Ready",
        current && current.status === "Serving",
        function () {
          updateCurrent(prefix, "Ready");
        }
      );

      addButton(
        actions,
        "Complete",
        Boolean(current),
        function () {
          updateCurrent(prefix, "Completed");
        }
      );

      addElement(panel, "p", `Waiting: ${waiting.length}`);

      const list = addElement(panel, "ul", "");

      waiting.forEach(function (token) {
        addElement(
          list,
          "li",
          `${token.number} - ${token.service} (${token.priority})`
        );
      });
    });

    showReport(tokens);

  } catch (error) {
    console.error(error);

    // Avoid repeated alerts if the staff session has expired.
    if (!window.location.pathname.includes("/staff/login")) {
      if (!error.message.includes("session has expired")) {
        alert(error.message);
      }
    }
  }
}

// ---------- Today's Report ----------

function showReport(tokens) {
  const today = new Date().toDateString();

  const todays = tokens.filter(function (token) {
    return new Date(token.createdAt).toDateString() === today;
  });

  const rows = {
    "Booked": function () {
      return true;
    },
    "Waiting": function (token) {
      return token.status === "Waiting";
    },
    "At counter": function (token) {
      return token.status === "Serving" ||
        token.status === "Ready";
    },
    "Completed": function (token) {
      return token.status === "Completed";
    },
    "Cancelled": function (token) {
      return token.status === "Cancelled";
    },
    "Urgent": function (token) {
      return token.priority === "Urgent";
    }
  };

  const body = document.getElementById("report-body");
  body.innerHTML = "";

  Object.keys(rows).forEach(function (label) {
    const matching = todays.filter(rows[label]);

    const print = matching.filter(function (token) {
      return token.number.startsWith("P");
    }).length;

    const row = addElement(body, "tr", "");

    addElement(row, "th", label);
    addElement(row, "td", print);
    addElement(row, "td", matching.length - print);
    addElement(row, "td", matching.length);
  });
}

// ---------- Initial load ----------

showQueues();

// Temporary refresh until real-time updates are implemented.
setInterval(showQueues, 10000);
