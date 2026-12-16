const views = [...document.querySelectorAll(".screen")];
const viewControls = [...document.querySelectorAll("[data-view]")];
const toast = document.getElementById("toast");
let toastTimer;
let currentTicket = "";
let selectedTicket = "";
let queue = [];
let completed = 0;
let queueMetrics = { waiting_count: 0, service_count: 0, completed_count: 0 };
let staffAuthenticated = false;
let patientFlowLocked = false;
let queueOpen = true;
let queueCycle = 1;
let staffQueueActionInProgress = false;

function setPatientFlowLocked(locked) {
  patientFlowLocked = locked;
  document.body.classList.toggle("patient-flow-locked", locked);
  if (locked) document.querySelectorAll("#view-form .header-nav, #view-issued .header-nav, #view-ticket .header-nav").forEach(nav => nav.hidden = true);
}

function clearStaffLoginFields() {
  const form = document.getElementById("staff-login-form");
  const username = document.getElementById("staff-username");
  const password = document.getElementById("staff-password");
  if (form) form.reset();
  if (username) username.value = "";
  if (password) { password.value = ""; password.type = "password"; }
  const toggle = document.getElementById("toggle-staff-password");
  if (toggle) { toggle.textContent = "Show"; toggle.setAttribute("aria-label", "Show password"); toggle.setAttribute("aria-pressed", "false"); }
}

window.addEventListener("pageshow", clearStaffLoginFields);
clearStaffLoginFields();

function showView(name) {
  if (patientFlowLocked && ["kiosk", "form"].includes(name)) return;
  if (name === "staff-login") clearStaffLoginFields();
  if (name === "staff") {
    staffAuthenticated = false;
    showView("staff-login");
    return;
  }
  const navName = name.startsWith("staff-") ? "staff" : name;
  views.forEach(view => view.classList.toggle("active", view.id === `view-${name}`));
  viewControls.forEach(button => button.classList.toggle("active", button.dataset.view === navName));
  window.scrollTo({ top: 0, behavior: "smooth" });
  if (name === "display") refreshPublicQueue();
  if (name === "ticket") refreshPatientTicket();
  if (name === "staff-dashboard") refreshStaffQueue().catch(error => notify(error.message));
}
function notify(message) {
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("show"), 2600);
}
viewControls.forEach(button => button.addEventListener("click", () => showView(button.dataset.view)));
document.querySelectorAll("[data-home]").forEach(link => link.addEventListener("click", event => { event.preventDefault(); if (!patientFlowLocked) showView("kiosk"); }));
document.getElementById("start-checkin").addEventListener("click", () => showView("form"));

document.querySelectorAll("[data-back]").forEach(button => button.addEventListener("click", () => { if (!patientFlowLocked) showView("kiosk"); }));
const channelInputs = [...document.querySelectorAll('input[name="notificationChannel"]')];
const emailField = document.getElementById("email-field");
const mobileField = document.getElementById("mobile-field");
const emailInput = document.getElementById("email");
const mobileInput = document.getElementById("mobile-number");
function updateDeliveryChoice() {
  const channel = channelInputs.find(input => input.checked)?.value || "SMS";
  const useEmail = channel === "Email";
  emailField.hidden = !useEmail;
  mobileField.hidden = useEmail;
  emailInput.disabled = !useEmail;
  emailInput.required = useEmail;
  mobileInput.disabled = useEmail;
  mobileInput.required = !useEmail;
  if (useEmail) mobileInput.value = "";
  else emailInput.value = "";
}
channelInputs.forEach(input => input.addEventListener("change", updateDeliveryChoice));
updateDeliveryChoice();
// Restrict invalid characters while typing; server validation remains authoritative.
const nameInputPattern = new RegExp("[^\\p{L} '-]", "gu");
["first-name", "middle-name", "last-name"].forEach(id => {
  const input = document.getElementById(id);
  input.maxLength = 60;
  input.addEventListener("input", () => {
    input.value = input.value.replace(nameInputPattern, "").replace(/\s{2,}/g, " ");
  });
});
mobileInput.inputMode = "tel";
mobileInput.addEventListener("input", () => {
  mobileInput.value = mobileInput.value.replace(/[^0-9+() -]/g, "").slice(0, 20);
});
emailInput.maxLength = 254;
emailInput.addEventListener("input", () => {
  emailInput.value = emailInput.value.replace(/\s/g, "").slice(0, 254);
});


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
  if (!seniorStatus) return;
  seniorStatus.textContent = senior ? "Senior citizen" : "Not detected";
  seniorStatus.classList.toggle("is-senior", senior);
}
birthDateInput.addEventListener("change", updateSeniorStatus);

document.getElementById("checkin-form").addEventListener("submit", async event => {
  event.preventDefault();
  if (patientFlowLocked) { showView("issued"); return; }
  const first = document.getElementById("first-name").value.trim();
  const middle = document.getElementById("middle-name").value.trim();
  const last = document.getElementById("last-name").value.trim();
  const sex = document.getElementById("sex").value;
  const dateOfBirth = birthDateInput.value;
  const channel = channelInputs.find(input => input.checked)?.value || "SMS";
  const email = channel === "Email" ? emailInput.value.trim() : "";
  const mobileNumber = channel === "SMS" ? mobileInput.value.trim() : "";
  const isPwd = document.getElementById("is-pwd").checked;
  const isPregnant = document.getElementById("is-pregnant").checked;
  const reasonForVisit = document.getElementById("reason-for-visit").value;
  const error = document.getElementById("form-error");
  const submitButton = event.currentTarget.querySelector('button[type="submit"]');
  if (!first || !last || !sex || !dateOfBirth || !reasonForVisit) { error.textContent = "Please complete all required fields."; return; }
  const namePattern = /^[\p{L}]+(?:[ '-][\p{L}]+)*$/u;
  if (!namePattern.test(first)) { error.textContent = "First name must contain letters only. Spaces, hyphens, and apostrophes are allowed."; document.getElementById("first-name").focus(); return; }
  if (middle && !namePattern.test(middle)) { error.textContent = "Middle name must contain letters only. Spaces, hyphens, and apostrophes are allowed."; document.getElementById("middle-name").focus(); return; }
  if (!namePattern.test(last)) { error.textContent = "Last name must contain letters only. Spaces, hyphens, and apostrophes are allowed."; document.getElementById("last-name").focus(); return; }
  if (!email && !mobileNumber) { error.textContent = "Provide at least an email address or a mobile number."; return; }
  if (new Date(`${dateOfBirth}T00:00:00`) > new Date(`${todayString}T00:00:00`)) { error.textContent = "Date of birth cannot be in the future."; return; }
  if (email && !/^[^@\s]+@gmail\.com$/i.test(email)) { error.textContent = "Enter a valid Gmail address ending in @gmail.com."; return; }
  if (mobileNumber && (mobileNumber.replace(/\D/g, "").length < 10 || mobileNumber.replace(/\D/g, "").length > 13)) { error.textContent = "Enter a valid mobile number."; return; }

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
        email,
        mobileNumber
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
    setPatientFlowLocked(true);
    history.replaceState({}, "", window.location.pathname);
    history.pushState({ patientFlowLocked: true }, "", window.location.pathname);
    currentTicket = ticket.ticket_number;
    window.patientTicketToken = new URL(ticket.ticket_url, window.location.origin).hash.slice(1).replace(/^ticket=/, "");
    document.getElementById("issued-number").textContent = currentTicket;
    document.getElementById("mobile-ticket-number").textContent = currentTicket;
    document.getElementById("issued-ahead").textContent = `Walk-in care · ${ticket.patients_ahead} patients ahead`;
    document.getElementById("mobile-ahead").textContent = ticket.patients_ahead;
    const delivery = ticket.delivery || {};
    const deliverySummary = [delivery.email === "sent" ? "email sent" : delivery.email === "failed" ? "email failed" : delivery.email === "not_configured" ? "email not configured" : "", delivery.sms === "sent" ? "SMS sent" : delivery.sms === "failed" ? "SMS failed" : delivery.sms === "not_configured" ? "SMS not configured" : ""].filter(Boolean).join(" · ");
    const selectedDelivery = channel === "Email" ? delivery.email : delivery.sms;
    const deliveryText = selectedDelivery === "sent"
      ? (channel === "Email" ? "Private My Ticket link sent to your Gmail." : "Private My Ticket link sent by SMS.")
      : selectedDelivery === "not_configured"
        ? (channel === "Email" ? "Gmail delivery is not configured. Please contact reception." : "SMS delivery is not configured. Please contact reception.")
        : "Ticket created, but delivery failed. Please contact reception.";
    document.getElementById("delivery-message").textContent = `Priority: ${ticket.priority}. ${deliveryText}`;
    document.getElementById("ticket-channel").textContent = selectedDelivery === "sent" ? (channel === "Email" ? "My Ticket sent to Gmail" : "My Ticket sent by SMS") : "Delivery needs assistance from reception";
    showView("issued");
  } catch (requestError) {
    error.textContent = requestError.message || "Unable to connect to the check-in service. Please try again or visit reception.";
  } finally {
    submitButton.disabled = false;
    submitButton.innerHTML = 'Generate my ticket <span>→</span>';
  }
});
document.getElementById("finish-checkin").addEventListener("click", () => showView("ticket"));

let patientTicketSnapshot = null;
let lastPatientAlertKey = "";

function updatePatientTicketView(ticket) {
  patientTicketSnapshot = ticket;
  const status = ticket.status || "Waiting";
  const ahead = Number(ticket.patients_ahead || 0);
  document.getElementById("mobile-patient-name").textContent = ticket.patient_name || "Name unavailable";
  const checkedIn = ticket.checked_in_at ? new Date(ticket.checked_in_at) : null;
  document.getElementById("mobile-checked-in-at").textContent = checkedIn && !Number.isNaN(checkedIn.getTime()) ? checkedIn.toLocaleString([], {dateStyle:"medium", timeStyle:"short"}) : "Time unavailable";
  document.getElementById("mobile-ahead").textContent = ahead;
  const statusPill = document.getElementById("mobile-status");
  statusPill.innerHTML = "";
  const dot = document.createElement("i");
  statusPill.appendChild(dot);
  statusPill.append(document.createTextNode(status === "Waiting" ? " " + (ahead <= 2 ? "Up soon" : "Waiting") : status));
  const alertKey = status === "Called" ? "called" : (status === "Waiting" && ahead <= 2 ? "up-soon" : "");
  if (alertKey && alertKey !== lastPatientAlertKey && "Notification" in window && Notification.permission === "granted") {
    new Notification(alertKey === "called" ? "Your queue number has been called" : "Your turn is approaching", {
      body: alertKey === "called" ? "Please proceed to the designated area." : "Please stay near the health center waiting area."
    });
  }
  if (alertKey) lastPatientAlertKey = alertKey;
  const note = document.getElementById("mobile-notification");
  if (status === "Called") note.textContent = "Your number has been called. Please proceed to the designated area.";
  else if (status === "In service") note.textContent = "Your visit is now in progress.";
  else if (status === "Complete" || status === "Completed") note.textContent = "Your visit is marked complete. Thank you.";
  else if (status === "Missing") note.textContent = "Please approach the health center staff for assistance.";
  else if (status === "Queue closed") note.textContent = "The queue cycle is closed. Your ticket record has been archived.";
  else if (ahead <= 2) note.textContent = "You are almost next. Please stay near the designated waiting area.";
  else note.textContent = "Your queue position updates automatically while this page is open.";

  const steps = [...document.querySelectorAll(".progress-steps .step")];
  const activeIndex = status === "Complete" || status === "Completed" ? 3 :
    status === "Called" || status === "In service" ? 2 : ahead <= 2 ? 1 : 0;
  steps.forEach((step, index) => step.classList.toggle("current", index === activeIndex));
}

document.getElementById("download-ticket-png").addEventListener("click", () => {
  if (!patientTicketSnapshot) {
    notify("Your ticket is not ready to download yet.");
    return;
  }
  const ticket = patientTicketSnapshot;
  const canvas = document.createElement("canvas");
  canvas.width = 1000;
  canvas.height = 700;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#102c28";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = "#afcbc0";
  ctx.font = "bold 28px Arial";
  ctx.fillText("HEALTH CENTER · MY TICKET", 70, 85);
  ctx.fillStyle = "#ffffff";
  ctx.font = "bold 92px Arial";
  ctx.fillText(ticket.ticket_number || "—", 70, 230);
  ctx.fillStyle = "#c9f78b";
  ctx.font = "bold 30px Arial";
  ctx.fillText("PATIENT NAME", 70, 330);
  ctx.fillStyle = "#ffffff";
  ctx.font = "36px Arial";
  ctx.fillText(ticket.patient_name || "Name unavailable", 70, 380, 850);
  ctx.fillStyle = "#c9f78b";
  ctx.font = "bold 30px Arial";
  ctx.fillText("QUEUE ENTRY TIME", 70, 465);
  ctx.fillStyle = "#ffffff";
  ctx.font = "32px Arial";
  const time = ticket.checked_in_at ? new Date(ticket.checked_in_at).toLocaleString([], {dateStyle:"medium", timeStyle:"short"}) : "Time unavailable";
  ctx.fillText(time, 70, 515);
  ctx.fillStyle = "#afcbc0";
  ctx.font = "26px Arial";
  ctx.fillText("Status: " + (ticket.status || "Waiting"), 70, 615);
  const link = document.createElement("a");
  link.download = (ticket.ticket_number || "my-ticket") + ".png";
  link.href = canvas.toDataURL("image/png");
  link.click();
});

document.getElementById("enable-browser-alerts").addEventListener("click", async () => {
  if (!("Notification" in window)) {
    notify("This browser does not support desktop notifications. Keep your ticket page open for live updates.");
    return;
  }
  const permission = await Notification.requestPermission();
  notify(permission === "granted" ? "Browser alerts enabled." : "Browser alerts were not enabled. You can still view live updates here.");
});

async function refreshPatientTicket() {
  if (!window.patientTicketToken) return;
  try {
    const response = await fetch("/api/tickets", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token: window.patientTicketToken }), cache: "no-store" });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Ticket update unavailable.");
    updatePatientTicketView(result.ticket);
  } catch (error) {
    document.getElementById("mobile-notification").textContent = "Live update temporarily unavailable. Your ticket remains saved.";
  }
}
async function refreshPublicQueue() {
  try {
    const response = await fetch("/api/public/queue", { cache: "no-store" });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Queue update unavailable.");
    const nowServing = result.now_serving && result.now_serving.length ? result.now_serving[0] : null;
    if (result.queue_open === false) {
      document.getElementById("display-current").textContent = "CLOSED";
      const closedList = document.getElementById("display-up-next");
      closedList.innerHTML = "";
      const closedMessage = document.createElement("p");
      closedMessage.className = "display-empty";
      closedMessage.textContent = "The health center queue is currently closed.";
      closedList.appendChild(closedMessage);
      document.getElementById("display-updated").textContent = "Queue closed";
      return;
    }
    document.getElementById("display-current").textContent = nowServing ? nowServing.ticket_number : "—";
    const list = document.getElementById("display-up-next");
    list.innerHTML = "";
    if (!result.up_next || !result.up_next.length) {
      const empty = document.createElement("p");
      empty.className = "display-empty";
      empty.textContent = "No patients are waiting.";
      list.appendChild(empty);
    } else {
      result.up_next.forEach((ticket, index) => {
        const row = document.createElement("div");
        row.className = "up-next-row";
        const number = document.createElement("strong");
        number.textContent = ticket.ticket_number;
        const label = document.createElement("span");
        label.textContent = index === 0 ? "Next in queue" : "Waiting";
        row.append(number, label);
        list.appendChild(row);
      });
    }
    document.getElementById("display-updated").textContent =
      `Updated ${new Date(result.updated_at).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit",second:"2-digit"})} · ${result.waiting_count} waiting`;
  } catch (error) {
    document.getElementById("display-updated").textContent = "Live queue temporarily unavailable";
  }
}
window.setInterval(() => {
  if (document.getElementById("view-display").classList.contains("active")) refreshPublicQueue();
  if (document.getElementById("view-ticket").classList.contains("active")) refreshPatientTicket();
  if (!staffQueueActionInProgress && document.getElementById("view-staff-dashboard").classList.contains("active")) refreshStaffQueue().catch(() => {});
}, 5000);

function statusLabel(status) {
  return status === "Waiting" ? "In Queue" : status === "Complete" ? "Completed" : status;
}
function statusClass(status) {
  return status === "Called" || status === "In service" ? "called" :
    status === "Missing" ? "missing" : status === "Complete" ? "complete" : "waiting";
}
function staffHeaders(extra = {}) {
  return { "Content-Type": "application/json", ...extra };
}
async function staffRequest(path, options = {}) {
  const response = await fetch(path, { ...options, headers: staffHeaders(options.headers || {}) });
  const data = await response.json().catch(() => ({}));
  if (response.status === 401) { staffAuthenticated = false; showView("staff-login"); }
  if (!response.ok) throw new Error(data.error || `Staff request failed (HTTP ${response.status}).`);
  return data;
}
function renderQueue() {
  const rows = document.getElementById("queue-rows");
  rows.innerHTML = "";
  if (!queue.length) {
    const empty = document.createElement("p");
    empty.className = "queue-empty";
    empty.textContent = "No patient records are currently in this queue cycle.";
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
  document.getElementById("queue-capacity").textContent = `${queueMetrics.total || 0} / ${queueMetrics.max_capacity || 200} patients registered`;
  document.getElementById("waiting-total").textContent = queueMetrics.waiting_count;
  document.getElementById("service-total").textContent = queueMetrics.service_count;
  document.getElementById("completed-total").textContent = queueMetrics.completed_count;
  const queueLiveStatus = document.getElementById("queue-live-status");
  queueLiveStatus.classList.toggle("queue-closed", !queueOpen);
  queueLiveStatus.innerHTML = queueOpen ? "<i></i> Queue open" : "<i></i> Queue closed";
  document.getElementById("queue-open").hidden = queueOpen;
  document.getElementById("queue-close").hidden = !queueOpen;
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
  document.getElementById("staff-complete").disabled = !queueOpen || !["Called", "In service", "Missing"].includes(ticket.status);
  document.getElementById("staff-missing").disabled = !queueOpen || ticket.status !== "Called";
  document.getElementById("staff-ticket-details").disabled = !queueOpen;
  renderQueue();
}
async function refreshStaffQueue() {
  const result = await staffRequest("/api/staff/queue");
  queue = result.queue || [];
  queueOpen = result.queue_open !== false;
  queueCycle = Number(result.queue_cycle || 1);
  queueMetrics = result;
  completed = result.completed_count || 0;
  if (!queue.some(ticket => ticket.ticket_number === selectedTicket)) selectedTicket = "";
  renderQueue();
  if (selectedTicket) {
    selectTicket(selectedTicket);
  } else {
    document.getElementById("staff-complete").disabled = true;
    document.getElementById("staff-missing").disabled = true;
    document.getElementById("staff-ticket-details").disabled = true;
    document.getElementById("selected-number").textContent = "—";
    document.getElementById("selected-time").textContent = "Choose a queue record";
    document.getElementById("selected-status").textContent = "Not selected";
    document.getElementById("selected-priority").textContent = "Priority score: —";
  }
}
document.getElementById("staff-search").addEventListener("click", async () => {
  const id = document.getElementById("staff-search-id").value.trim().toUpperCase();
  const output = document.getElementById("staff-search-result");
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
      document.getElementById("staff-complete").disabled = !queueOpen || !["Called", "In service", "Missing"].includes(ticket.status);
      document.getElementById("staff-missing").disabled = !queueOpen || ticket.status !== "Called";
      document.getElementById("staff-ticket-details").disabled = !queueOpen;
    }
  } catch (error) { output.textContent = error.message; }
});
async function applyStaffQueueAction(status) {
  if (!selectedTicket || staffQueueActionInProgress) return;
  const ticketNumber = selectedTicket;
  const actionButton = status === "Complete" ? document.getElementById("staff-complete") : document.getElementById("staff-missing");
  const originalLabel = actionButton.textContent;
  staffQueueActionInProgress = true;
  actionButton.disabled = true;
  actionButton.textContent = "Updating…";
  try {
    const result = await staffRequest("/api/staff/tickets/" + encodeURIComponent(ticketNumber) + "/status", {
      method: "PATCH", body: JSON.stringify({ status }), cache: "no-store"
    });
    selectedTicket = "";
    await refreshStaffQueue();
    notify(result.message || (status === "Complete" ? "Patient status changed to Completed." : "Patient marked Missing."));
  } catch (error) {
    await refreshStaffQueue().catch(() => {});
    notify(error.message || "Could not update patient status. Please refresh and try again.");
  } finally {
    staffQueueActionInProgress = false;
    actionButton.textContent = originalLabel;
    if (selectedTicket === ticketNumber) {
      const selected = queue.find(item => item.ticket_number === ticketNumber);
      actionButton.disabled = !queueOpen || !selected || (status === "Complete" ? !["Called", "In service", "Missing"].includes(selected.status) : selected.status !== "Called");
    }
  }
}

document.getElementById("staff-ticket-details").addEventListener("click", async () => {
  if (!selectedTicket || !queueOpen) return;
  try {
    const result = await staffRequest("/api/staff/tickets/" + encodeURIComponent(selectedTicket) + "/details");
    const ticket = result.ticket || {};
    const labels = [
      ["Patient name", [ticket.first_name, ticket.middle_name, ticket.last_name].filter(Boolean).join(" ")],
      ["Sex", ticket.sex],
      ["Date of birth", ticket.date_of_birth],
      ["Senior citizen", ticket.is_senior ? "Yes" : "No"],
      ["PWD", ticket.is_pwd ? "Yes" : "No"],
      ["Pregnant", ticket.is_pregnant ? "Yes" : "No"],
      ["Reason for visit", ticket.reason_for_visit],
      ["Priority", ticket.priority],
      ["Priority score", ticket.priority_score],
      ["Contact number", ticket.contact || ticket.mobile_number],
      ["Gmail address", ticket.email],
      ["Delivery method", ticket.notification_channel],
      ["Queue entry time", ticket.checked_in_at ? new Date(ticket.checked_in_at).toLocaleString() : ""],
      ["Ticket status", statusLabel(ticket.status)]
    ];
    const content = document.getElementById("patient-details-content");
    content.innerHTML = "";
    labels.forEach(([label, value]) => {
      const item = document.createElement("div");
      item.className = "patient-detail-item";
      const title = document.createElement("span");
      title.textContent = label;
      const detail = document.createElement("strong");
      detail.textContent = value === null || value === undefined || value === "" ? "Not provided" : String(value);
      item.append(title, detail);
      content.appendChild(item);
    });
    document.getElementById("patient-details-modal").hidden = false;
  } catch (error) {
    notify(error.message);
  }
});
document.getElementById("close-patient-details").addEventListener("click", () => {
  document.getElementById("patient-details-modal").hidden = true;
});
document.getElementById("patient-details-modal").addEventListener("click", event => {
  if (event.target.id === "patient-details-modal") event.currentTarget.hidden = true;
});
document.getElementById("queue-close").addEventListener("click", async () => {
  if (!queueOpen || !window.confirm("Close this queue? All current patient records will be permanently deleted.")) return;
  try {
    const result = await staffRequest("/api/staff/queue/close", { method: "POST" });
    selectedTicket = "";
    document.getElementById("patient-details-modal").hidden = true;
    await refreshStaffQueue();
    notify(result.message || "Queue closed.");
  } catch (error) { notify(error.message); }
});
document.getElementById("queue-open").addEventListener("click", async () => {
  if (queueOpen) return;
  try {
    const result = await staffRequest("/api/staff/queue/open", { method: "POST" });
    selectedTicket = "";
    await refreshStaffQueue();
    notify(result.message || "Queue opened. New tickets start at C-001.");
  } catch (error) { notify(error.message); }
});

document.getElementById("staff-complete").addEventListener("click", () => applyStaffQueueAction("Complete"));
document.getElementById("staff-missing").addEventListener("click", () => applyStaffQueueAction("Missing"));
document.getElementById("staff-undo").addEventListener("click", async () => {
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

const staffLoginForm = document.getElementById("staff-login-form");
staffLoginForm.addEventListener("submit", async event => {
  event.preventDefault();
  const usernameInput = document.getElementById("staff-username");
  const passwordInput = document.getElementById("staff-password");
  const error = document.getElementById("staff-login-error");
  const submit = document.getElementById("staff-login-submit");
  error.textContent = "";
  submit.disabled = true;
  submit.textContent = "Signing in…";
  try {
    const response = await fetch("/api/staff/login", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: usernameInput.value.trim(), password: passwordInput.value })
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.error || "Unable to sign in. Please try again.");
    staffAuthenticated = true;
    clearStaffLoginFields();
    showView("staff-dashboard");
  } catch (loginError) {
    clearStaffLoginFields();
    error.textContent = loginError.message;
  } finally {
    submit.disabled = false;
    submit.innerHTML = 'Log in to Staff Dashboard <span>→</span>';
  }
});

document.getElementById("toggle-staff-password").addEventListener("click", event => {
  const password = document.getElementById("staff-password");
  const visible = password.type === "password";
  password.type = visible ? "text" : "password";
  event.currentTarget.textContent = visible ? "Hide" : "Show";
  event.currentTarget.setAttribute("aria-label", visible ? "Hide password" : "Show password");
  event.currentTarget.setAttribute("aria-pressed", String(visible));
});

document.getElementById("staff-logout").addEventListener("click", async () => {
  try {
    await fetch("/api/staff/logout", { method: "POST" });
  } finally {
    staffAuthenticated = false;
    selectedTicket = "";
    queue = [];
    showView("kiosk");
    notify("You have been logged out.");
  }
});

window.addEventListener("popstate", () => {
  if (!patientFlowLocked) return;
  history.pushState({ patientFlowLocked: true }, "", window.location.pathname + window.location.search + window.location.hash);
  const active = document.querySelector(".screen.active");
  if (active && ["view-kiosk", "view-form"].includes(active.id)) showView(window.patientTicketToken ? "ticket" : "issued");
});

const pageParams = new URLSearchParams(window.location.search);
if (pageParams.get("mode") === "qr") {
  showView("form");
} else if (pageParams.get("mode") === "display") {
  showView("display");
} else if (new URLSearchParams(window.location.hash.slice(1)).get("ticket")) {
  window.patientTicketToken = new URLSearchParams(window.location.hash.slice(1)).get("ticket").trim();
  setPatientFlowLocked(true);
  history.replaceState({ patientFlowLocked: true }, "", window.location.pathname + window.location.search + window.location.hash);
  document.getElementById("mobile-ticket-number").textContent = "—";
  showView("ticket");
}
renderQueue();
