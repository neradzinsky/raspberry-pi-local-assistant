const state = { conversationId: null, controller: null };
const $ = (selector) => document.querySelector(selector);

async function api(path, options = {}) {
  const response = await fetch(path, { headers: { "Content-Type": "application/json", ...(options.headers || {}) }, ...options });
  if (response.status === 204) return null;
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.detail || "Request failed");
  return body;
}

function addMessage(role, content) {
  const article = document.createElement("article");
  article.className = `message ${role}`;
  article.innerHTML = `<p></p>`;
  article.querySelector("p").textContent = content;
  $("#chat").append(article);
  $("#chat").scrollTop = $("#chat").scrollHeight;
}

async function refreshStatus() {
  try {
    const status = await api("/api/system/status");
    const temp = status.temperature_c === null ? "Pi status" : `${status.temperature_c}°C`;
    $("#system-status").textContent = temp;
    $("#system-status").onclick = () => addMessage("assistant", JSON.stringify(status, null, 2));
  } catch { $("#system-status").textContent = "Status unavailable"; }
}

$("#chat-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const field = $("#message"); const message = field.value.trim();
  if (!message) return;
  addMessage("user", message); field.value = ""; $("#send").disabled = true; $("#stop").hidden = false; state.controller = new AbortController();
  try {
    const result = await api("/api/chat", { method: "POST", body: JSON.stringify({ message, conversation_id: state.conversationId }), signal: state.controller.signal });
    state.conversationId = result.conversation_id; addMessage("assistant", result.content);
  } catch (error) { if (error.name !== "AbortError") addMessage("assistant", `Error: ${error.message}`); }
  finally { state.controller = null; $("#send").disabled = false; $("#stop").hidden = true; field.focus(); }
});

$("#stop").onclick = () => state.controller?.abort();

$("#history-button").onclick = async () => { $("#history-dialog").showModal(); const list = $("#history-list"); list.innerHTML = ""; const conversations = await api("/api/conversations"); conversations.forEach((conversation) => { const button = document.createElement("button"); button.className = "history-entry"; button.textContent = conversation.title; button.onclick = async () => { const detail = await api(`/api/conversations/${conversation.id}`); state.conversationId = conversation.id; $("#chat").innerHTML = ""; detail.messages.forEach((message) => addMessage(message.role === "user" ? "user" : "assistant", message.content)); $("#history-dialog").close(); }; list.append(button); }); };
$("#notes-button").onclick = async () => { $("#notes-dialog").showModal(); await loadNotes(); };
$("#admin-button").onclick = () => $("#admin-dialog").showModal();
document.querySelectorAll("[data-close]").forEach((button) => button.onclick = () => document.getElementById(button.dataset.close).close());

async function loadNotes() {
  const notes = await api("/api/notes"); const list = $("#notes-list"); list.innerHTML = "";
  notes.forEach((note) => { const row = document.createElement("div"); row.className = "note"; row.innerHTML = `<span></span><button aria-label="Delete note">Delete</button>`; row.querySelector("span").textContent = note.content; row.querySelector("button").onclick = async () => { await api(`/api/notes/${note.id}`, { method: "DELETE" }); loadNotes(); }; list.append(row); });
}
$("#note-form").addEventListener("submit", async (event) => { event.preventDefault(); const field = $("#note-content"); if (!field.value.trim()) return; await api("/api/notes", { method: "POST", body: JSON.stringify({ content: field.value }) }); field.value = ""; loadNotes(); });

function output(value) { $("#admin-output").textContent = typeof value === "string" ? value : JSON.stringify(value, null, 2); }
$("#login-form").addEventListener("submit", async (event) => { event.preventDefault(); try { await api("/api/admin/login", { method: "POST", body: JSON.stringify({ password: $("#admin-password").value }) }); $("#login-panel").hidden = true; $("#admin-panel").hidden = false; await deployStatus(); } catch (error) { output(error.message); } });
async function deployStatus() { try { const status = await api("/api/deploy/status"); $("#deploy-status").textContent = `Active release: ${status.active_release || "none"}`; output(status); } catch (error) { output(error.message); } }
$("#check-updates").onclick = async () => output(await api("/api/deploy/check", { method: "POST" }));
$("#deploy-update").onclick = async () => { const tag = prompt("Git tag to deploy (example: v0.1.0)"); if (tag) output(await api("/api/deploy/apply", { method: "POST", body: JSON.stringify({ tag }) })); };
$("#rollback").onclick = async () => output(await api("/api/deploy/rollback", { method: "POST" }));
$("#restart").onclick = async () => output(await api("/api/deploy/restart", { method: "POST" }));
$("#view-logs").onclick = async () => output(await api("/api/deploy/logs"));
$("#restore-file").onchange = async (event) => { const file = event.target.files[0]; if (!file || !confirm("Restore this backup? Current data will be replaced.")) return; try { output(await api("/api/admin/restore", { method: "POST", body: await file.arrayBuffer(), headers: { "Content-Type": "application/octet-stream" } })); } catch (error) { output(error.message); } };
refreshStatus();
