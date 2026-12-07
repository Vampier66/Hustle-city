const $ = (s) => document.querySelector(s);
const chatEl = $("#chat");
const input = $("#input");
const sendBtn = $("#send");
let busy = false;

// ---------- Mini-Markdown (sicher: erst escapen, dann formatieren) ----------
function esc(s) {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}
function inline(s) {
  return s
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>")
    .replace(/(^|\W)_([^_\n]+)_(?=\W|$)/g, "$1<em>$2</em>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
}
function md(src) {
  const lines = esc(src).split("\n");
  let html = "", list = null, inCode = false, table = [];
  const closeList = () => { if (list) { html += `</${list}>`; list = null; } };
  const flushTable = () => {
    if (!table.length) return;
    const rows = table.filter((r) => !/^\|?\s*:?-{2,}/.test(r));
    html += "<table>" + rows.map((r, i) => {
      const cells = r.replace(/^\||\|$/g, "").split("|").map((c) => inline(c.trim()));
      const tag = i === 0 ? "th" : "td";
      return "<tr>" + cells.map((c) => `<${tag}>${c}</${tag}>`).join("") + "</tr>";
    }).join("") + "</table>";
    table = [];
  };
  for (const line of lines) {
    if (line.startsWith("```")) {
      closeList(); flushTable();
      html += inCode ? "</code></pre>" : "<pre><code>";
      inCode = !inCode; continue;
    }
    if (inCode) { html += line + "\n"; continue; }
    if (/^\s*\|.*\|\s*$/.test(line)) { closeList(); table.push(line.trim()); continue; }
    flushTable();
    let m;
    if ((m = line.match(/^(#{1,4})\s+(.*)/))) { closeList(); html += `<h3>${inline(m[2])}</h3>`; }
    else if ((m = line.match(/^\s*[-*•]\s+(.*)/))) {
      if (list !== "ul") { closeList(); html += "<ul>"; list = "ul"; }
      html += `<li>${inline(m[1])}</li>`;
    } else if ((m = line.match(/^\s*\d+[.)]\s+(.*)/))) {
      if (list !== "ol") { closeList(); html += "<ol>"; list = "ol"; }
      html += `<li>${inline(m[1])}</li>`;
    } else if (/^\s*(---|\*\*\*)\s*$/.test(line)) { closeList(); html += "<hr>"; }
    else if (line.trim() === "") { closeList(); }
    else { closeList(); html += `<p>${inline(line)}</p>`; }
  }
  closeList(); flushTable();
  if (inCode) html += "</code></pre>";
  return html;
}

// ---------- Chat ----------
function addMsg(role, text) {
  $("#welcome")?.remove();
  const el = document.createElement("div");
  el.className = `msg ${role}`;
  if (role === "user") el.textContent = text; else el.innerHTML = md(text);
  chatEl.appendChild(el);
  chatEl.scrollTop = chatEl.scrollHeight;
  return el;
}

async function send(text) {
  text = text.trim();
  if (!text || busy) return;
  busy = true; sendBtn.disabled = true;
  input.value = ""; autosize();
  addMsg("user", text);
  const el = addMsg("assistant", "");
  const status = document.createElement("div");
  status.className = "status"; status.textContent = "Denke nach …";
  el.appendChild(status);
  let answer = "";

  try {
    const res = await fetch("/api/chat", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text }),
    });
    const reader = res.body.getReader();
    const dec = new TextDecoder();
    let buf = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      const parts = buf.split("\n\n");
      buf = parts.pop();
      for (const p of parts) {
        if (!p.startsWith("data: ")) continue;
        const ev = JSON.parse(p.slice(6));
        if (ev.type === "text") answer += ev.text;
        else if (ev.type === "status") status.textContent = ev.text;
        else if (ev.type === "state_changed") loadState();
        else if (ev.type === "error") answer += `\n\n<<ERR>>${ev.text}`;
        render();
      }
    }
  } catch (e) {
    answer += `\n\n<<ERR>>Verbindung zum Server unterbrochen.`;
  }
  status.remove(); render(true);
  busy = false; sendBtn.disabled = false; input.focus();
  loadState();

  function render(final) {
    const [main, ...errs] = answer.split("\n\n<<ERR>>");
    el.innerHTML = md(main.trim()) + errs.map((e) => `<p class="error">⚠ ${esc(e)}</p>`).join("");
    if (!final) el.appendChild(status);
    chatEl.scrollTop = chatEl.scrollHeight;
  }
}

// ---------- Seitenleiste ----------
async function loadState() {
  const s = await (await fetch("/api/state")).json();
  const fields = Object.entries(s.profile_fields);
  const filled = fields.filter(([k]) => s.profile[k]).length;
  $("#profile-progress").textContent = `${filled}/${fields.length}`;
  $("#profile-bar").style.width = `${(filled / fields.length) * 100}%`;
  $("#profile").innerHTML = fields.map(([k, label]) => {
    const v = s.profile[k];
    return `<dt class="${v ? "filled" : "empty"}">${esc(label)}</dt>` + (v ? `<dd>${esc(v)}</dd>` : "");
  }).join("");

  const order = { in_arbeit: 0, offen: 1, erledigt: 2 };
  const prio = { hoch: 0, mittel: 1, niedrig: 2 };
  const tasks = [...s.tasks].sort((a, b) => order[a.status] - order[b.status] || prio[a.priority] - prio[b.priority]);
  const open = tasks.filter((t) => t.status !== "erledigt").length;
  $("#task-count").textContent = tasks.length ? `${open} offen` : "";
  $("#tasks").innerHTML = tasks.length ? tasks.map((t) => `
    <li class="${t.status}" title="${esc(t.details || "")}">
      <input type="checkbox" data-id="${t.id}" ${t.status === "erledigt" ? "checked" : ""}>
      <span><span class="t">${esc(t.title)}</span>
        <span class="meta"><span class="prio-${t.priority}">${t.priority}</span> · ${esc(t.category)}${t.due ? " · bis " + esc(t.due) : ""}${t.status === "in_arbeit" ? " · in Arbeit" : ""}</span>
      </span>
    </li>`).join("") : `<li class="empty-hint">Noch keine Aufgaben – frag nach einem Wachstumsplan.</li>`;

  $("#notes").innerHTML = s.notes.length ? [...s.notes].reverse().map((n) => `
    <li><details><summary>${esc(n.title)} <span class="meta">${n.created}</span></summary>
      <div class="note-body">${md(n.content)}</div></details></li>`).join("")
    : `<li class="empty-hint">Strategien und Recherchen landen hier.</li>`;
}

$("#tasks").addEventListener("change", async (e) => {
  if (e.target.type !== "checkbox") return;
  await fetch(`/api/tasks/${e.target.dataset.id}`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status: e.target.checked ? "erledigt" : "offen" }),
  });
  loadState();
});

async function loadHistory() {
  const msgs = await (await fetch("/api/history")).json();
  msgs.forEach((m) => addMsg(m.role, m.text));
}

// ---------- Eingabe ----------
function autosize() { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 200) + "px"; }
input.addEventListener("input", autosize);
input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(input.value); }
});
$("#composer").addEventListener("submit", (e) => { e.preventDefault(); send(input.value); });
document.querySelectorAll(".chips button").forEach((b) => b.addEventListener("click", () => send(b.textContent)));
$("#reset").addEventListener("click", async () => {
  if (busy || !confirm("Neues Gespräch starten? Profil, Roadmap und Notizen bleiben erhalten.")) return;
  await fetch("/api/reset", { method: "POST" });
  location.reload();
});
$("#toggle-sidebar").addEventListener("click", () => document.body.classList.toggle("sidebar-open"));

loadState();
loadHistory();
input.focus();
