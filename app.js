const views = [...document.querySelectorAll(".screen")];
const switches = [...document.querySelectorAll(".switch")];
const toast = document.getElementById("toast");
let toastTimer;
let currentTicket = "";
let selectedTicket = "";
let queue = [];
let completed = 0;
let staffToken = "";
let queueMetrics = { waiting_count: 0, service_count: 0, completed_count: 0 };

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

function statusLabel(status) {
  return status === "Waiting" ? "In Queue" : status === "Complete" ? "Completed" : status;
}
function statusClass(status) {
  return status === "Called" || status === "In service" ? "called" :
    status === "Missing" ? "missing" : status === "Complete" ? "complete" : "waiting";
}
function staffHeaders(extra = {}) {
  return { "X-Staff-Token": staffToken, "Content-Type": "application/json", ...extra };
}
async function staffRequest(path, options = {}) {
  const response = await fetch(path, { ...options, headers: staffHeaders(options.headers || {}) });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Staff request failed (HTTP ${response.status}).`);
  return data;
}
function renderQueue() {
  const rows = document.getElementById("queue-rows");
  rows.innerHTML = "";
  if (!queue.length) {
    const empty = document.createElement("p");
    empty.className = "queue-empty";
    empty.textContent = staffToken ? "No patients are currently waiting in the priority queue." : "Connect with your staff token to load today’s queue.";
    rows.appendChild(empty);
  }
  queue.forEach(ticket => {
    const button = document.createElement("button");
    button.className = `queue-row ${ticket.ticket_number === selectedTicket ? "selected" : ""}`;
    button.dataset.ticket = ticket.ticket_number;
    const badge = document.createElement("em");
    badge.className = `pill ${statusClass(ticket.status)}`;
    badge.textContent = statusLabel(ticket.status);
    const number = document.createElement("strong");
    number.textContent = ticket.ticket_number;
    const score = document.createElement("span");
    score.textContent = `Score: ${ticket.priority_score}`;
    button.append(number, score, badge);
    button.addEventListener("click", () => selectTicket(ticket.ticket_number));
    rows.appendChild(button);
  });
  document.getElementById("waiting-total").textContent = queueMetrics.waiting_count;
  document.getElementById("service-total").textContent = queueMetrics.service_count;
  document.getElementById("completed-total").textContent = queueMetrics.completed_count;
}
function selectTicket(number) {
  selectedTicket = number;
  const ticket = queue.find(item => item.ticket_number === number);
  if (!ticket) return;
  document.getElementById("selected-number").textContent = ticket.ticket_number;
  const checkedIn = ticket.checked_in_at ? new Date(ticket.checked_in_at).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"}) : "Time unavailable";
  document.getElementById("selected-time").textContent = `Checked in at ${checkedIn}`;
  const status = document.getElementById("selected-status");
  status.textContent = statusLabel(ticket.status);
  status.className = `pill ${statusClass(ticket.status)}`;
  document.getElementById("selected-priority").textContent = `Priority score: ${ticket.priority_score} · ${ticket.priority || "Patient"}`;
  document.getElementById("staff-status").value = ticket.status;
  document.getElementById("staff-save-status").disabled = false;
  renderQueue();
}
async function refreshStaffQueue() {
  const result = await staffRequest("/api/staff/queue");
  queue = result.queue || [];
  queueMetrics = result;
  completed = result.completed_count || 0;
  if (!queue.some(ticket => ticket.ticket_number === selectedTicket)) selectedTicket = "";
  renderQueue();
  if (selectedTicket) selectTicket(selectedTicket);
}
document.getElementById("staff-connect").addEventListener("click", async () => {
  const token = document.getElementById("staff-token").value.trim();
  if (!token) { notify("Enter the staff access token configured by the system administrator."); return; }
  staffToken = token;
  try {
    await refreshStaffQueue();
    notify("Staff queue connected.");
  } catch (error) {
    staffToken = "";
    notify(error.message);
  }
});
document.getElementById("staff-search").addEventListener("click", async () => {
  const id = document.getElementById("staff-search-id").value.trim().toUpperCase();
  const output = document.getElementById("staff-search-result");
  if (!staffToken) { output.textContent = "Connect to the staff console first."; return; }
  if (!id) { output.textContent = "Enter a Queue ID."; return; }
  try {
    const result = await staffRequest(`/api/staff/tickets/${encodeURIComponent(id)}`);
    const ticket = result.ticket;
    output.textContent = `${ticket.ticket_number}: ${statusLabel(ticket.status)} · Priority score ${ticket.priority_score}`;
    if (queue.some(row => row.ticket_number === ticket.ticket_number)) selectTicket(ticket.ticket_number);
    else {
      selectedTicket = ticket.ticket_number;
      document.getElementById("selected-number").textContent = ticket.ticket_number;
      document.getElementById("selected-time").textContent = `Checked in at ${new Date(ticket.checked_in_at).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"})}`;
      document.getElementById("selected-status").textContent = statusLabel(ticket.status);
      document.getElementById("selected-priority").textContent = `Priority score: ${ticket.priority_score} · ${ticket.priority || "Patient"}`;
      document.getElementById("staff-status").value = ticket.status;
      document.getElementById("staff-save-status").disabled = false;
    }
  } catch (error) { output.textContent = error.message; }
});
document.getElementById("staff-save-status").addEventListener("click", async () => {
  if (!selectedTicket) { notify("Select a patient from the queue before changing status."); return; }
  const status = document.getElementById("staff-status").value;
  try {
    await staffRequest(`/api/staff/tickets/${encodeURIComponent(selectedTicket)}/status`, {
      method: "PATCH", body: JSON.stringify({ status })
    });
    await refreshStaffQueue();
    notify("Patient status saved.");
  } catch (error) { notify(error.message); }
});
document.getElementById("staff-undo").addEventListener("click", async () => {
  if (!staffToken) { notify("Connect to the staff console first."); return; }
  try {
    const result = await staffRequest("/api/staff/undo", { method: "POST" });
    await refreshStaffQueue();
    notify(result.message || "Previous status restored.");
  } catch (error) { notify(error.message); }
});
document.getElementById("staff-next").addEventListener("click", () => {
  const next = queue.find(ticket => ticket.status === "Waiting");
  if (!next) { notify("There are no patients waiting."); return; }
  selectTicket(next.ticket_number);
});

if (new URLSearchParams(window.location.search).get("mode") === "qr") {
  showView("form");
}
renderQueue();
