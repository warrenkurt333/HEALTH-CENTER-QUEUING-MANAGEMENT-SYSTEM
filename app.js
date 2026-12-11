const views = [...document.querySelectorAll(".screen")];
const switches = [...document.querySelectorAll(".switch")];
const toast = document.getElementById("toast");
let toastTimer;
let currentTicket = "C-024";
let nextTicketNumber = 28;
let selectedTicket = "C-024";
let queue = [
  { number: "C-024", time: "10:16 AM", status: "Called" },
  { number: "C-025", time: "10:20 AM", status: "Next to call" },
  { number: "C-026", time: "10:20 AM", status: "Waiting" },
  { number: "C-027", time: "10:21 AM", status: "Waiting" }
];
let completed = 12;

function showView(name) {
  views.forEach(view => view.classList.toggle("active", view.id === `view-${name}`));
  switches.forEach(button => button.classList.toggle("active", button.dataset.view === name));
  window.scrollTo({ top: 0, behavior: "smooth" });
}
function notify(message) {
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("show"), 2600);
}
switches.forEach(button => button.addEventListener("click", () => showView(button.dataset.view)));
document.querySelectorAll("[data-home]").forEach(link => link.addEventListener("click", event => { event.preventDefault(); showView("kiosk"); }));
document.getElementById("start-checkin").addEventListener("click", () => showView("form"));
document.getElementById("scan-checkin").addEventListener("click", () => notify("Scan the clinic QR code with your phone camera. It opens this registration form."));
document.querySelectorAll("[data-back]").forEach(button => button.addEventListener("click", () => showView("kiosk")));

const birthDateInput = document.getElementById("date-of-birth");
const seniorStatus = document.getElementById("senior-status");
const todayLocal = new Date();
const todayString = [todayLocal.getFullYear(), String(todayLocal.getMonth() + 1).padStart(2, "0"), String(todayLocal.getDate()).padStart(2, "0")].join("-");
birthDateInput.max = todayString;

function isSeniorCitizen(dateValue) {
  if (!dateValue) return false;
  const birth = new Date(`${dateValue}T00:00:00`);
  if (Number.isNaN(birth.getTime())) return false;
  let age = todayLocal.getFullYear() - birth.getFullYear();
  const beforeBirthday = todayLocal.getMonth() < birth.getMonth() ||
    (todayLocal.getMonth() === birth.getMonth() && todayLocal.getDate() < birth.getDate());
  if (beforeBirthday) age--;
  return age >= 60;
}

function updateSeniorStatus() {
  const senior = isSeniorCitizen(birthDateInput.value);
  seniorStatus.textContent = senior ? "Senior citizen" : "Not detected";
  seniorStatus.classList.toggle("is-senior", senior);
}
birthDateInput.addEventListener("change", updateSeniorStatus);

document.querySelectorAll('input[name="channel"]').forEach(input => input.addEventListener("change", () => {
  document.querySelectorAll(".channel").forEach(label => label.classList.toggle("selected", label.contains(input) && input.checked));
  const isGmail = input.value === "Email";
  const contact = document.getElementById("contact");
  document.getElementById("contact-label").innerHTML = isGmail ? "Gmail Address <b>*</b>" : "Mobile Number <b>*</b>";
  contact.value = "";
  contact.type = isGmail ? "email" : "tel";
  contact.inputMode = isGmail ? "email" : "tel";
  contact.autocomplete = isGmail ? "email" : "tel";
  contact.placeholder = isGmail ? "name@gmail.com" : "09XX XXX XXXX";
  contact.maxLength = isGmail ? 254 : 20;
}));

document.getElementById("checkin-form").addEventListener("submit", async event => {
  event.preventDefault();
  const first = document.getElementById("first-name").value.trim();
  const middle = document.getElementById("middle-name").value.trim();
  const last = document.getElementById("last-name").value.trim();
  const sex = document.getElementById("sex").value;
  const dateOfBirth = birthDateInput.value;
  const contact = document.getElementById("contact").value.trim();
  const channel = document.querySelector('input[name="channel"]:checked').value;
  const isPwd = document.getElementById("is-pwd").checked;
  const isPregnant = document.getElementById("is-pregnant").checked;
  const reasonForVisit = document.getElementById("reason-for-visit").value;
  const error = document.getElementById("form-error");
  const submitButton = event.currentTarget.querySelector('button[type="submit"]');
  if (!first || !last || !sex || !dateOfBirth || !contact || !reasonForVisit) { error.textContent = "Please complete all required fields."; return; }
  if (new Date(`${dateOfBirth}T00:00:00`) > new Date(`${todayString}T00:00:00`)) { error.textContent = "Date of birth cannot be in the future."; return; }
  if (channel === "Email" && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(contact)) { error.textContent = "Enter a valid email address."; return; }
  if (channel === "SMS" && (contact.replace(/\D/g, "").length < 10 || contact.replace(/\D/g, "").length > 13)) { error.textContent = "Enter a valid mobile number."; return; }

  error.textContent = "";
  submitButton.disabled = true;
  submitButton.textContent = "Creating ticket…";
  try {
    const response = await fetch("/api/check-ins", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        firstName: first,
        middleName: middle,
        lastName: last,
        sex,
        dateOfBirth,
        isPwd,
        isPregnant,
        reasonForVisit,
        channel,
        contact
      })
    });
    const responseText = await response.text();
    let result = {};

    try {
      result = responseText ? JSON.parse(responseText) : {};
    } catch {
      throw new Error(
        `Server returned an invalid response (HTTP ${response.status}). Check the Flask terminal for details.`
      );
    }

    if (!response.ok) {
      throw new Error(result.error || `Request failed (HTTP ${response.status}).`);
    }

    if (!result.ticket || !result.ticket.ticket_number) {
      throw new Error("Server response is missing ticket information. Check the Flask terminal.");
    }

    const ticket = result.ticket;
    currentTicket = ticket.ticket_number;
    document.getElementById("issued-number").textContent = currentTicket;
    document.getElementById("mobile-ticket-number").textContent = currentTicket;
    document.getElementById("issued-ahead").textContent = `Walk-in care · ${ticket.patients_ahead} patients ahead`;
    document.getElementById("mobile-ahead").textContent = ticket.patients_ahead;
    document.getElementById("delivery-message").textContent = `Priority: ${ticket.priority}. Reason: ${ticket.reason_for_visit}.`;
    document.getElementById("ticket-channel").textContent = `Notification preference: ${channel}`;
    queue.push({
      number: currentTicket,
      time: new Date(ticket.checked_in_at).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"}),
      status: "Waiting",
      priority: ticket.priority
    });
    renderQueue();
    showView("issued");
  } catch (requestError) {
    error.textContent = requestError.message || "Unable to connect to the check-in service. Please try again or visit reception.";
  } finally {
    submitButton.disabled = false;
    submitButton.innerHTML = 'Generate my ticket <span>→</span>';
  }
});
document.getElementById("finish-checkin").addEventListener("click", () => showView("ticket"));
document.getElementById("change-channel").addEventListener("click", () => notify("To change your notification preference, please visit reception."));

function renderQueue() {
  const rows = document.getElementById("queue-rows");
  rows.innerHTML = "";
  queue.forEach(ticket => {
    const button = document.createElement("button");
    button.className = `queue-row ${ticket.number === selectedTicket ? "selected" : ""}`;
    button.dataset.ticket = ticket.number;
    const statusClass = ticket.status === "Called" ? "called" : ticket.status === "Next to call" ? "next" : ticket.status === "Complete" ? "waiting" : "waiting";
    button.innerHTML = `<strong>${ticket.number}</strong><span>${ticket.time}</span><em class="pill ${statusClass}">${ticket.status}</em>`;
    button.addEventListener("click", () => selectTicket(ticket.number));
    rows.appendChild(button);
  });
  document.getElementById("waiting-total").textContent = queue.filter(t => t.status === "Waiting" || t.status === "Next to call").length;
  document.getElementById("service-total").textContent = queue.filter(t => t.status === "Called" || t.status === "In service").length;
  document.getElementById("completed-total").textContent = completed;
  const called = queue.find(t => t.status === "Called" || t.status === "In service");
  if (called) document.getElementById("display-current").textContent = called.number;
}
function selectTicket(number) {
  selectedTicket = number;
  const ticket = queue.find(item => item.number === number);
  if (!ticket) return;
  document.getElementById("selected-number").textContent = ticket.number;
  document.getElementById("selected-time").textContent = `Checked in at ${ticket.time}`;
  document.getElementById("selected-status").textContent = ticket.status;
  document.getElementById("selected-status").className = `pill ${ticket.status === "Called" || ticket.status === "In service" ? "called" : ticket.status === "Next to call" ? "next" : "waiting"}`;
  document.getElementById("staff-action").textContent = ticket.status === "Waiting" || ticket.status === "Next to call" ? "Call patient →" : ticket.status === "Called" ? "Start service →" : ticket.status === "In service" ? "Complete visit ✓" : "Visit complete";
  document.getElementById("staff-action").disabled = ticket.status === "Complete";
  renderQueue();
}
document.getElementById("staff-action").addEventListener("click", () => {
  const ticket = queue.find(item => item.number === selectedTicket);
  if (!ticket) return;
  if (ticket.status === "Waiting" || ticket.status === "Next to call") {
    queue.forEach(item => { if (item.status === "Called") item.status = "Waiting"; });
    ticket.status = "Called";
    notify(`${ticket.number} is now called (demo).`);
  } else if (ticket.status === "Called") {
    ticket.status = "In service";
    notify(`Service started for ${ticket.number} (demo).`);
  } else if (ticket.status === "In service") {
    ticket.status = "Complete";
    completed++;
    notify(`${ticket.number} marked complete (demo).`);
  }
  selectTicket(selectedTicket);
});
document.getElementById("staff-next").addEventListener("click", () => {
  const next = queue.find(item => item.status === "Next to call" || item.status === "Waiting");
  if (!next) { notify("No waiting tickets in the demo queue."); return; }
  selectTicket(next.number);
});

if (new URLSearchParams(window.location.search).get("mode") === "qr") {
  showView("form");
}
renderQueue();
