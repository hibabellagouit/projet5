const API = "/api";
let token = localStorage.getItem("token");
let currentUser = null;

const $ = (id) => document.getElementById(id);

function showToast(msg, isError = false) {
  const t = $("toast");
  t.textContent = msg;
  t.style.background = isError ? "#991b1b" : "#1e293b";
  t.classList.remove("hidden");
  setTimeout(() => t.classList.add("hidden"), 3500);
}

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(`${API}${path}`, { ...options, headers });
  let data = null;
  try { data = await res.json(); } catch { /* empty */ }
  if (!res.ok) {
    const detail = data?.detail;
    const msg = typeof detail === "string" ? detail : JSON.stringify(detail) || res.statusText;
    throw new Error(msg);
  }
  return data;
}

function formatDateTime(iso) {
  const d = new Date(iso);
  return d.toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" });
}

function formatHour(iso) {
  return new Date(iso).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
}

function maxBookableDate() {
  const d = new Date();
  d.setDate(d.getDate() + 7);
  return d.toISOString().slice(0, 10);
}

function minBookableDate() {
  return new Date().toISOString().slice(0, 10);
}

function statusLabel(s) {
  const map = { pending: "En attente", confirmed: "Confirmée", refused: "Refusée", cancelled: "Annulée" };
  return map[s] || s;
}

async function login(email, password) {
  const data = await api("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  token = data.access_token;
  localStorage.setItem("token", token);
  currentUser = await api("/auth/me");
  showApp();
}

function logout() {
  token = null;
  currentUser = null;
  localStorage.removeItem("token");
  $("login-section").classList.remove("hidden");
  $("app-section").classList.add("hidden");
}

function showApp() {
  $("login-section").classList.add("hidden");
  $("app-section").classList.remove("hidden");
  $("user-badge").textContent = currentUser.full_name;
  $("role-badge").textContent = currentUser.role === "manager" ? "Responsable" : "Étudiant";

  $("student-panel").classList.toggle("hidden", currentUser.role !== "student");
  $("manager-panel").classList.toggle("hidden", currentUser.role !== "manager");

  const dateInput = $("avail-date");
  dateInput.min = minBookableDate();
  dateInput.max = maxBookableDate();
  dateInput.value = minBookableDate();

  if (currentUser.role === "student") {
    loadRoomsSelect();
    loadMyReservations();
  } else {
    loadRoomsAdmin();
    loadPlanning();
    loadPending();
  }
}

async function loadRoomsSelect() {
  const rooms = await api("/rooms");
  const sel = $("room-select");
  sel.innerHTML = rooms.map((r) => `<option value="${r.id}">${r.name} (${r.capacity} pers.)</option>`).join("");
}

async function loadSlots() {
  const roomId = $("room-select").value;
  const day = $("avail-date").value;
  if (!day) return showToast("Choisissez une date", true);

  const data = await api(`/rooms/${roomId}/availability?day=${day}`);
  const grid = $("slots-grid");
  grid.innerHTML = data.slots.map((s) => {
    const cls = s.available ? "slot free" : "slot busy";
    const label = s.available ? formatHour(s.start_time) : `${formatHour(s.start_time)} ✗`;
    const click = s.available ? `data-start="${s.start_time}"` : "";
    return `<button type="button" class="${cls}" ${click} ${s.available ? "" : "disabled"}>${label}</button>`;
  }).join("");

  grid.querySelectorAll(".slot.free").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await api("/reservations", {
          method: "POST",
          body: JSON.stringify({ room_id: Number(roomId), start_time: btn.dataset.start }),
        });
        showToast("Réservation demandée — en attente de validation");
        loadSlots();
        loadMyReservations();
      } catch (e) {
        showToast(e.message, true);
      }
    });
  });
}

async function loadMyReservations() {
  const rows = await api("/reservations/mine");
  const el = $("my-reservations");
  if (!rows.length) {
    el.innerHTML = "<p>Aucune réservation.</p>";
    return;
  }
  el.innerHTML = `
    <table>
      <thead><tr><th>Salle</th><th>Créneau</th><th>Statut</th><th></th></tr></thead>
      <tbody>
        ${rows.map((r) => `
          <tr>
            <td>${r.room_name}</td>
            <td>${formatDateTime(r.start_time)}</td>
            <td><span class="status ${r.status}">${statusLabel(r.status)}</span></td>
            <td class="actions">
              ${["pending", "confirmed"].includes(r.status)
                ? `<button class="btn danger btn-sm" data-cancel="${r.id}">Annuler</button>` : ""}
            </td>
          </tr>
        `).join("")}
      </tbody>
    </table>`;

  el.querySelectorAll("[data-cancel]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await api(`/reservations/${btn.dataset.cancel}`, { method: "DELETE" });
        showToast("Réservation annulée");
        loadMyReservations();
        loadSlots();
      } catch (e) {
        showToast(e.message, true);
      }
    });
  });
}

async function loadRoomsAdmin() {
  const rooms = await api("/rooms?active_only=false");
  $("rooms-admin").innerHTML = `
    <table>
      <thead><tr><th>Nom</th><th>Capacité</th><th>Active</th><th></th></tr></thead>
      <tbody>
        ${rooms.map((r) => `
          <tr>
            <td>${r.name}</td>
            <td>${r.capacity}</td>
            <td>${r.active ? "Oui" : "Non"}</td>
            <td>${r.active ? `<button class="btn danger btn-sm" data-del="${r.id}">Désactiver</button>` : ""}</td>
          </tr>
        `).join("")}
      </tbody>
    </table>`;

  $("rooms-admin").querySelectorAll("[data-del]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!confirm("Désactiver cette salle ?")) return;
      try {
        await api(`/rooms/${btn.dataset.del}`, { method: "DELETE" });
        showToast("Salle désactivée");
        loadRoomsAdmin();
      } catch (e) {
        showToast(e.message, true);
      }
    });
  });
}

async function loadPlanning() {
  const from = $("plan-from")?.value;
  const to = $("plan-to")?.value;
  let q = "/planning";
  const params = [];
  if (from) params.push(`from_date=${from}`);
  if (to) params.push(`to_date=${to}`);
  if (params.length) q += "?" + params.join("&");

  const rows = await api(q);
  $("planning-table").innerHTML = rows.length ? `
    <table>
      <thead><tr><th>Salle</th><th>Étudiant</th><th>Créneau</th><th>Statut</th></tr></thead>
      <tbody>
        ${rows.map((r) => `
          <tr>
            <td>${r.room_name}</td>
            <td>${r.user_name}</td>
            <td>${formatDateTime(r.start_time)}</td>
            <td><span class="status ${r.status}">${statusLabel(r.status)}</span></td>
          </tr>
        `).join("")}
      </tbody>
    </table>` : "<p>Aucune réservation sur cette période.</p>";
}

async function loadPending() {
  const rows = await api("/planning?status_filter=pending");
  $("pending-list").innerHTML = rows.length ? `
    <table>
      <thead><tr><th>Salle</th><th>Étudiant</th><th>Créneau</th><th>Actions</th></tr></thead>
      <tbody>
        ${rows.map((r) => `
          <tr>
            <td>${r.room_name}</td>
            <td>${r.user_email}</td>
            <td>${formatDateTime(r.start_time)}</td>
            <td class="actions">
              <button class="btn success" data-ok="${r.id}">Valider</button>
              <button class="btn danger" data-no="${r.id}">Refuser</button>
            </td>
          </tr>
        `).join("")}
      </tbody>
    </table>` : "<p>Aucune demande en attente.</p>";

  $("pending-list").querySelectorAll("[data-ok]").forEach((btn) => {
    btn.addEventListener("click", () => setStatus(btn.dataset.ok, "confirmed"));
  });
  $("pending-list").querySelectorAll("[data-no]").forEach((btn) => {
    btn.addEventListener("click", () => setStatus(btn.dataset.no, "refused"));
  });
}

async function setStatus(id, status) {
  try {
    await api(`/reservations/${id}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
    showToast(status === "confirmed" ? "Réservation validée" : "Réservation refusée");
    loadPending();
    loadPlanning();
  } catch (e) {
    showToast(e.message, true);
  }
}

$("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await login($("email").value, $("password").value);
  } catch (err) {
    showToast(err.message, true);
  }
});

document.querySelectorAll("[data-email]").forEach((btn) => {
  btn.addEventListener("click", () => {
    $("email").value = btn.dataset.email;
    $("password").value = btn.dataset.pass;
  });
});

$("logout-btn").addEventListener("click", logout);
$("load-slots-btn").addEventListener("click", loadSlots);
$("load-planning-btn")?.addEventListener("click", loadPlanning);

$("room-form")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/rooms", {
      method: "POST",
      body: JSON.stringify({
        name: $("room-name").value,
        capacity: Number($("room-capacity").value),
      }),
    });
    $("room-name").value = "";
    showToast("Salle ajoutée");
    loadRoomsAdmin();
  } catch (err) {
    showToast(err.message, true);
  }
});

(async function init() {
  if (token) {
    try {
      currentUser = await api("/auth/me");
      showApp();
    } catch {
      logout();
    }
  }
})();
