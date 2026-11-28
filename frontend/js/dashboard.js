// Dashboard page. All text is shown with textContent, never innerHTML.
function cell(text, className) {
  const td = document.createElement("td");
  td.textContent = text ?? "—";
  if (className) td.className = className;
  return td;
}

function outcomeClass(outcome) {
  return "badge " + outcome.toLowerCase().replace(/[^a-z]+/g, "-");
}

async function loadConversations() {
  const rows = await api.getConversations();
  const tbody = document.getElementById("conversations");
  tbody.replaceChildren();
  const counts = {};
  for (const c of rows) {
    counts[c.outcome] = (counts[c.outcome] || 0) + 1;
    const tr = document.createElement("tr");
    tr.append(
      cell(c.id), cell(c.created_at.replace("T", " ").slice(0, 19)), cell(c.user_id),
      cell(c.masked_message, "msg"), cell(c.outcome, outcomeClass(c.outcome)),
      cell(c.category), cell(c.priority), cell(c.article_id), cell(c.ticket_id),
      cell(c.reason, "reason"),
    );
    tbody.appendChild(tr);
  }
  document.getElementById("summary").textContent =
    `${rows.length} total · ` + Object.entries(counts).map(([k, v]) => `${k}: ${v}`).join(" · ");
}

async function loadTickets() {
  const rows = await api.getTickets();
  const tbody = document.getElementById("tickets");
  tbody.replaceChildren();
  for (const t of rows) {
    const tr = document.createElement("tr");
    tr.append(cell(t.ticket_id), cell(t.user_id), cell(t.category), cell(t.priority),
      cell(t.status), cell(t.summary, "msg"), cell(t.created_at.replace("T", " ").slice(0, 19)));
    tbody.appendChild(tr);
  }
}

async function loadAudit() {
  const rows = await api.getAudit();
  const tbody = document.getElementById("audit");
  tbody.replaceChildren();
  for (const a of rows) {
    const tr = document.createElement("tr");
    tr.append(cell(a.at.replace("T", " ").slice(0, 19)), cell(a.conversation_id), cell(a.actor),
      cell(a.action), cell(a.field), cell(a.old_value), cell(a.new_value), cell(a.reason, "reason"));
    tbody.appendChild(tr);
  }
}

async function refresh() {
  try {
    await Promise.all([loadConversations(), loadTickets(), loadAudit()]);
  } catch (err) {
    document.getElementById("summary").textContent = `Error: ${err.message}`;
  }
}

// ---- Override form: allowed values come from the backend config ----
let options = {};
const fieldSel = document.getElementById("ov-field");
const valueSel = document.getElementById("ov-value");

function fillValues() {
  valueSel.replaceChildren();
  for (const v of options[fieldSel.value] || []) {
    const opt = document.createElement("option");
    opt.value = v;
    opt.textContent = v;
    valueSel.appendChild(opt);
  }
}

fieldSel.addEventListener("change", fillValues);
document.getElementById("override-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const status = document.getElementById("ov-status");
  try {
    await api.override(document.getElementById("ov-id").value, fieldSel.value, valueSel.value,
      document.getElementById("ov-reason").value);
    status.textContent = "Saved.";
    document.getElementById("ov-reason").value = "";
    refresh();
  } catch (err) {
    status.textContent = `Error: ${err.message}`;
  }
});

api.getOptions().then((o) => { options = o; fillValues(); });
document.getElementById("refresh").addEventListener("click", refresh);
refresh();
