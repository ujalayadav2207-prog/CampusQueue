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

function printDetails(token) {
  if (!token || token.service !== "Print Shop") return "";
  const price = token.price == null ? "" : `, \u20B9${token.price}`;
  return ` (${token.pages} pages x ${token.copies} copies, ${token.colour}${price})`;
}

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

  // Recalled first; fairness position breaks ties (same in all views)
  return order
    .map(function (token, index) { return { token: token, index: index }; })
    .sort(function (a, b) {
      return (Number(Boolean(b.token.recalled)) - Number(Boolean(a.token.recalled))) || (a.index - b.index);
    })
    .map(function (entry) { return entry.token; });
}

// ---------- Staff API actions ----------

let busy = false;

async function sendAction(url, body) {
  if (busy) return;
  busy = true;

  // Turant feedback, aur double click band
  document.querySelectorAll(".queue-panel[data-queue] button").forEach(function (b) {
    b.disabled = true;
  });

  try {
    const response = await fetch(url, {
      method: "POST",
      headers: getHeaders(Boolean(body)),
      body: body ? JSON.stringify(body) : undefined
    });

    if (response.status === 401 || response.status === 403) {
      window.location.href = "/staff/login";
      return;
    }

    const data = await response.json().catch(function () { return {}; });

    if (!response.ok) {
      throw new Error(data.error || "Action failed.");
    }

    if (data.status === "cancelled" && data.message) {
      alert(data.message);
    }
  } catch (error) {
    alert(error.message);
  } finally {
    busy = false;
  }

  await showQueues();
}

function callNext(prefix) {
  sendAction(`/api/staff/${prefix}/next`);
}

function updateCurrent(prefix, status) {
  sendAction(`/api/staff/${prefix}/status`, { status: status });
}

function addFileLink(parent, token) {
  if (!token.hasFile) return;
  const link = addElement(parent, "a", " Download file");
  link.href = `/api/staff/file/${token.number}`;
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

let queuesInFlight = false;
async function showQueues() {
  if (queuesInFlight || document.hidden) return;
  queuesInFlight = true;
  try {
    const tokens = await getTokens();
    if (busy) return;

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
          ? `${current.number} - ${current.status}${printDetails(current)}`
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

      if (current) {
        addButton(actions, "Not Present", true, function () {
          updateCurrent(prefix, "Skipped");
        });
        addFileLink(panel, current);
      }

      addElement(panel, "p", `Waiting: ${waiting.length}`);

      const list = addElement(panel, "ul", "");

      waiting.forEach(function (token) {
        const item = addElement(list, "li", `${token.number} - ${token.service} (${token.priority})${printDetails(token)}`);
        addFileLink(item, token);
      });

      tokens.filter(function (t) {
        return t.number.startsWith(prefix) && t.status === "Skipped";
      }).forEach(function (t) {
        const row = addElement(panel, "p", `${t.number} skipped (recalls ${t.recall_count || 0}/3) `);
        addButton(row, "Recall", true, function () {
          sendAction(`/api/staff/recall/${t.number}`);
        });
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
  } finally {
    queuesInFlight = false;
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
setInterval(showQueues, 15000);

// Refresh immediately when the tab becomes visible again
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) showQueues();
});
