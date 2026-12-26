// Staff: send a message to the student who owns a token
(() => {
  const form = document.getElementById("notify-form");
  const result = document.getElementById("notify-result");
  const csrf = document.querySelector('meta[name="csrf-token"]').content;

  form.addEventListener("submit", async function (event) {
    event.preventDefault();

    const response = await fetch("/api/staff/notify", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
      body: JSON.stringify({
        number: document.getElementById("notify-number").value,
        message: document.getElementById("notify-message").value
      })
    });

    const data = await response.json().catch(function () { return {}; });

    result.textContent = data.message || data.error || "Unable to send. Refresh the page.";
    if (response.ok) form.reset();
  });
})();
