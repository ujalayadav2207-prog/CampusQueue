// Shared queue logic used by booking, My Token and staff pages

const STORAGE_KEY = "campusQueueTokens";
const MINUTES_PER_TOKEN = 5; // assumed average time for one student
const MAX_URGENT_IN_ROW = 2; // then one Normal token gets a turn

function getTokens() {
  return JSON.parse(localStorage.getItem(STORAGE_KEY)) || [];
}

function saveTokens(tokens) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(tokens));
}

// The token at the counter right now (if any). prefix is "P" or "O"
function currentToken(tokens, prefix) {
  return tokens.find(function (t) {
    return t.number.startsWith(prefix) &&
      (t.status === "Serving" || t.status === "Ready");
  });
}

// Waiting tokens in the order they will be called
function orderQueue(tokens, prefix) {
  const queue = tokens.filter(function (t) {
    return t.number.startsWith(prefix);
  });
  const urgent = queue.filter(function (t) {
    return t.status === "Waiting" && t.priority === "Urgent";
  });
  const normal = queue.filter(function (t) {
    return t.status === "Waiting" && t.priority !== "Urgent";
  });

  // How many Urgent tokens were called back to back most recently?
  const called = queue
    .filter(function (t) { return t.calledAt; })
    .sort(function (a, b) { return a.calledAt - b.calledAt; });

  let streak = 0;
  for (let i = called.length - 1; i >= 0 && called[i].priority === "Urgent"; i--) {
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
  return order;
}

// People before this waiting token, including the one at the counter
function peopleAhead(tokens, number) {
  const prefix = number.charAt(0);
  const position = orderQueue(tokens, prefix).findIndex(function (t) {
    return t.number === number;
  });
  return position + (currentToken(tokens, prefix) ? 1 : 0);
}