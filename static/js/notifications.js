// Student notifications (checked every 15 seconds)
(() => {
  const list = document.getElementById("note-list");
  const count = document.getElementById("note-count");
  const csrf = document.querySelector('meta[name="csrf-token"]').content;

  let notesInFlight = false;
  async function showNotifications(force) {
    if (notesInFlight || (document.hidden && !force)) return;
    notesInFlight = true;
    try {
    const response = await fetch("/api/notifications");
    if (!response.ok) return;

    const data = await response.json();

    count.hidden = data.unread === 0;
    count.textContent = data.unread;
    list.innerHTML = "";

    if (data.notifications.length === 0) {
      const empty = document.createElement("li");
      empty.className = "empty-state";
      empty.textContent = "No notifications yet. Updates about your tokens will appear here.";
      list.appendChild(empty);
    }

    data.notifications.forEach(function (note) {
      const item = document.createElement("li");
      const time = document.createElement("small");

      item.textContent = note.message;
      if (!note.is_read) item.className = "unread";
      time.textContent = note.created_at;

      item.appendChild(time);
      list.appendChild(item);
    });
    } finally {
      notesInFlight = false;
    }
  }

  document.getElementById("mark-read").addEventListener("click", async function () {
    await fetch("/api/notifications/read", {
      method: "POST",
      headers: { "X-CSRFToken": csrf }
    });
    showNotifications(true);
  });

  showNotifications(true);
  setInterval(showNotifications, 15000);

  // Refresh immediately when the tab becomes visible again
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) showNotifications(true);
  });
})();
