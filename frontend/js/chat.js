// Chat page. All text is shown with textContent, never innerHTML.
const userSelect = document.getElementById("user");
const userInfo = document.getElementById("user-info");
const messages = document.getElementById("messages");
const form = document.getElementById("chat-form");
const input = document.getElementById("message");
const sendBtn = document.getElementById("send");

function addBubble(text, who, meta) {
  const div = document.createElement("div");
  div.className = `bubble ${who}`;
  const body = document.createElement("p");
  body.textContent = text;
  div.appendChild(body);
  if (meta) {
    const small = document.createElement("small");
    small.textContent = meta;
    div.appendChild(small);
  }
  messages.appendChild(div);
  messages.scrollTop = messages.scrollHeight;
}

async function loadUserInfo() {
  try {
    const me = await api.getMe(userSelect.value);
    const open = me.open_tickets.map((t) => `${t.ticket_id} (${t.summary})`).join(", ") || "none";
    userInfo.textContent = `Department: ${me.department} | Open tickets: ${open}`;
  } catch (err) {
    userInfo.textContent = err.message;
  }
}

async function init() {
  const users = await api.getUsers();
  for (const u of users) {
    const opt = document.createElement("option");
    opt.value = u.id;
    opt.textContent = `${u.id} (${u.department})`;
    userSelect.appendChild(opt);
  }
  userSelect.addEventListener("change", () => {
    messages.replaceChildren();
    loadUserInfo();
  });
  loadUserInfo();
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = input.value.trim();
  if (!text) return;
  sendBtn.disabled = true;
  input.value = "";
  try {
    const r = await api.sendMessage(userSelect.value, text);
    addBubble(r.masked_message, "user"); // show the masked copy, never the raw text
    const meta = [r.outcome, r.category, `priority ${r.priority}`,
      r.article_id && `article ${r.article_id}`, r.ticket_id && `ticket ${r.ticket_id}`]
      .filter(Boolean).join(" · ");
    addBubble(r.reply, "bot", meta);
    loadUserInfo();
  } catch (err) {
    addBubble(`Error: ${err.message}`, "bot error");
  } finally {
    sendBtn.disabled = false;
  }
});

init().catch((err) => addBubble(`Could not load users: ${err.message}`, "bot error"));
