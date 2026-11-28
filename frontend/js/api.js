// All calls to the backend live here. The frontend makes no decisions.
const api = {
  async request(path, options = {}) {
    const res = await fetch(path, options);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
    return data;
  },
  getUsers() {
    return this.request("/api/users");
  },
  // MOCK LOGIN: the selected user travels in a header, separate from the message.
  getMe(userId) {
    return this.request("/api/me", { headers: { "X-Mock-User": userId } });
  },
  sendMessage(userId, message) {
    return this.request("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Mock-User": userId },
      body: JSON.stringify({ message }),
    });
  },
  getConversations() {
    return this.request("/api/conversations");
  },
  getTickets() {
    return this.request("/api/tickets");
  },
  getOptions() {
    return this.request("/api/options");
  },
  getAudit() {
    return this.request("/api/audit");
  },
  // MOCK agent login: the dashboard acts as "helpdesk.lead".
  override(conversationId, field, value, reason) {
    return this.request(`/api/conversations/${encodeURIComponent(conversationId)}/override`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Mock-Agent": "helpdesk.lead" },
      body: JSON.stringify({ field, value, reason }),
    });
  },
};
