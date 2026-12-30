// Get the elements we need from the page
const serviceButtons = document.querySelectorAll(".service-option");
const startMessage = document.getElementById("start-message");
const printForm = document.getElementById("print-form");
const officeForm = document.getElementById("office-form");
const summary = document.getElementById("summary");

// ---------- CSRF protection ----------

const csrfToken = document.querySelector(
  'meta[name="csrf-token"]'
)?.content;

// ---------- Service selection ----------

function selectService(clickedButton) {
  serviceButtons.forEach(function (button) {
    const isSelected = button === clickedButton;
    button.classList.toggle("selected", isSelected);
    button.setAttribute("aria-pressed", isSelected);
  });

  const service = clickedButton.dataset.service;
  startMessage.hidden = true;
  printForm.hidden = service !== "print";
  officeForm.hidden = service !== "office";
}

serviceButtons.forEach(function (button) {
  button.addEventListener("click", function () {
    selectService(button);
  });
});

// ---------- Send booking details to Flask ----------

async function createToken(details) {
  if (!csrfToken) {
    throw new Error("Security token missing. Please refresh the page.");
  }

  const response = await fetch("/api/tokens", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": csrfToken
    },
    body: JSON.stringify(details)
  });

  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.error || "Unable to book token.");
  }

  return data.token;
}

// ---------- Display generated token ----------

function showToken(element, token) {
  element.textContent =
    `Your token: ${token.number} (${token.service}, ${token.priority})\n` +
    `Estimated waiting time: ${token.waitMinutes} minutes`;
}

// ---------- Print Shop booking ----------

printForm.addEventListener("submit", async function (event) {
  event.preventDefault();

  const submitButton = printForm.querySelector(".submit-btn");
  submitButton.disabled = true;

  const pages = Number(document.getElementById("pages").value);
  const copies = Number(document.getElementById("copies").value);
  const colour = document.getElementById("colour").value;
  const priority = document.getElementById("priority").value;

  try {
    const file = document.getElementById("print-file").files[0];
    if (file && file.size > 10 * 1024 * 1024) {
      throw new Error("File must be 10 MB or smaller.");
    }

    const token = await createToken({
      serviceType: "print",
      priority: priority,
      pages: pages,
      copies: copies,
      colour: colour
    });

    printForm.reset();
    showToken(summary, token);

    if (file) {
      const form = new FormData();
      form.append("file", file);
      const result = await fetch(`/api/tokens/${token.number}/file`, {
        method: "POST",
        headers: { "X-CSRFToken": csrfToken },
        body: form
      });
      summary.textContent += result.ok
        ? "\nFile uploaded."
        : "\nToken is booked, but the file was NOT uploaded. Please show it at the counter.";
    }

  } catch (error) {
    summary.textContent = error.message;

  } finally {
    submitButton.disabled = false;
  }
});

// Clear old messages when form fields change
printForm.addEventListener("input", function () {
  summary.textContent = "";
});

// ---------- College Office documents ----------

const documents = {
  "Admission": [
    "Passport-size photograph",
    "Signature",
    "Class 10th and 12th marksheets",
    "Category certificate (if applicable)",
    "ID proof"
  ],

  "Fees": [
    "Student ID",
    "Fee receipt or challan",
    "Payment proof"
  ],

  "Exam Form": [
    "Enrollment number",
    "Previous marksheet",
    "Fee receipt"
  ],

  "Hall Ticket": [
    "College ID",
    "Exam form acknowledgement",
    "Fee receipt"
  ],

  "ID Card": [
    "Admission receipt",
    "Passport-size photograph",
    "ID proof"
  ],

  "Certificate": [
    "Application letter",
    "College ID",
    "Marksheet",
    "No-dues form (if required)"
  ]
};

const officeService = document.getElementById("office-service");
const checklist = document.getElementById("checklist");
const officeSummary = document.getElementById("office-summary");

// ---------- Display document checklist ----------

officeService.addEventListener("change", function () {
  const list = documents[officeService.value];

  officeSummary.textContent = "";

  if (!list) {
    checklist.innerHTML = "";
    return;
  }

  const items = list.map(function (name) {
    const label = document.createElement("label");
    const checkbox = document.createElement("input");

    checkbox.type = "checkbox";

    label.appendChild(checkbox);
    label.appendChild(document.createTextNode(" " + name));

    return label;
  });

  checklist.innerHTML = "";

  const heading = document.createElement("p");
  heading.textContent =
    "Documents to carry (please confirm with your college):";

  checklist.appendChild(heading);

  items.forEach(function (item) {
    checklist.appendChild(item);
  });
});

// ---------- College Office booking ----------

officeForm.addEventListener("submit", async function (event) {
  event.preventDefault();

  const submitButton = officeForm.querySelector(".submit-btn");
  submitButton.disabled = true;

  const priority = document.getElementById("office-priority").value;

  try {
    const token = await createToken({
      serviceType: "office",
      service: officeService.value,
      priority: priority
    });

    officeForm.reset();
    checklist.innerHTML = "";
    showToken(officeSummary, token);

  } catch (error) {
    officeSummary.textContent = error.message;

  } finally {
    submitButton.disabled = false;
  }
});

officeForm.addEventListener("input", function () {
  officeSummary.textContent = "";
});

// ---------- Pre-select service from homepage ----------

const chosenService = new URLSearchParams(location.search).get("service");

serviceButtons.forEach(function (button) {
  if (button.dataset.service === chosenService) {
    selectService(button);
  }
});

// ---------- Print price estimate ----------

const RATES = {
  "Black and White": 2,
  "Colour": 10
};

printForm.addEventListener("input", function () {
  const pages = Number(document.getElementById("pages").value);
  const copies = Number(document.getElementById("copies").value);
  const rate = RATES[document.getElementById("colour").value];

  if (pages > 0 && copies > 0 && rate) {
    summary.textContent =
      `Estimated price: Rs ${pages * copies * rate} (sample rate)`;
  }
});
