"use strict";
const $ = id => document.getElementById(id);
const tabs = ["assistant", "planner", "library"];
let workspace = {items: [], documents: [], history: []};
const notified = new Set();
let noticeTimer;

function el(tag, value, className) {
  const node = document.createElement(tag);
  node.textContent = value;
  if (className) node.className = className;
  return node;
}
function notify(text) {
  clearTimeout(noticeTimer);
  $("notice").textContent = text;
  $("notice").hidden = false;
  noticeTimer = setTimeout(() => { $("notice").hidden = true; }, 15000);
}
async function api(path, options) {
  const response = await fetch(path, options);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : "The request failed. Please try again.");
  }
  return response.json();
}
function navigate() {
  const tab = tabs.includes(location.hash.slice(1)) ? location.hash.slice(1) : "assistant";
  tabs.forEach(name => { $(name).hidden = tab !== name; });
  document.querySelectorAll("[data-tab]").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.tab === tab);
    if (btn.dataset.tab === tab) btn.setAttribute("aria-current", "page");
    else btn.removeAttribute("aria-current");
  });
  $("crumb").textContent = tab[0].toUpperCase() + tab.slice(1);
}
function promptUser(text, doc = "") {
  location.hash = "assistant";
  navigate();
  $("context").value = doc;
  $("message").value = text;
  $("message").focus();
}
function row(label, caption, action, callback) {
  const node = el("div", "", "row");
  const title = el("span", label);
  if (caption) title.append(el("small", caption));
  node.append(title);
  if (action) {
    const button = el("button", action);
    button.onclick = async () => {
      button.disabled = true;
      try { await callback(); } catch (err) { notify(err.message); }
      finally { button.disabled = false; }
    };
    node.append(button);
  }
  return node;
}
function render() {
  $("model").textContent = workspace.model;
  const context = $("context").value;
  $("context").replaceChildren(new Option("Personal workspace", ""));
  $("docs").replaceChildren();
  for (const doc of workspace.documents) {
    $("context").add(new Option(doc.name, String(doc.id)));
    $("docs").append(row(doc.name, doc.pages + (doc.pages === 1 ? " page" : " pages"),
      "Ask PDF ↗", () => promptUser("", String(doc.id))));
  }
  $("context").value = context;
  if (!workspace.documents.length) $("docs").append(el("p", "Your uploaded PDFs will appear here.", "empty"));
  $("items").replaceChildren();
  for (const [kind, label] of [["task","Tasks"], ["reminder","Reminders"], ["preference","Preferences"]]) {
    $("items").append(el("h2", label));
    const items = workspace.items.filter(i => i.kind === kind);
    if (!items.length) $("items").append(el("p", "No " + label.toLowerCase() + " yet.", "empty"));
    for (const item of items) {
      const time = item.due ? new Date(item.due).toLocaleString() : "";
      let status = item.done ? "Completed" : "";
      if (item.due && !item.done && Date.parse(item.due) <= Date.now()) status = "Due";
      $("items").append(row(item.title, [time, status].filter(Boolean).join(" · "),
        item.done || kind === "preference" ? "" : "Complete", async () => {
          await api("/api/items/" + item.id + "/complete", {method:"POST"});
          await refresh();
        }));
    }
  }
  $("history").replaceChildren();
  for (const turn of workspace.history) {
    const box = el("article", "", "turn");
    box.append(el("p", turn.question, "question"));
    const response = el("div", turn.answer, "reply");
    turn.sources.forEach((source, index) => {
      const detail = el("details", "", "source");
      detail.append(el("summary", "[" + (index + 1) + "] " + source.document + " · p. " + source.page),
        el("p", source.text));
      response.append(detail);
    });
    box.append(response);
    $("history").append(box);
  }
}
function checkDue() {
  const due = workspace.items.filter(i => i.kind === "reminder" && !i.done &&
    !notified.has(i.id) && Date.parse(i.due) <= Date.now());
  if (due.length) {
    due.forEach(i => notified.add(i.id));
    notify("Reminder · " + due.map(i => i.title).join(" · "));
    render();
  }
}
async function refresh() {
  workspace = await api("/api/state");
  render();
  checkDue();
}
document.querySelectorAll("[data-tab]").forEach(btn => btn.onclick = () => { location.hash = btn.dataset.tab; });
document.querySelectorAll("[data-prompt]").forEach(btn => btn.onclick = () => promptUser(btn.dataset.prompt));
window.addEventListener("hashchange", navigate);
$("compose").onsubmit = async event => {
  event.preventDefault();
  const text = $("message").value.trim();
  if (!text || $("send").disabled) return;
  const doc = $("context").value;
  $("send").disabled = true;
  $("send").textContent = "Thinking…";
  try {
    await api("/api/chat", {method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({text, document_id:doc ? Number(doc) : null, utc_offset_minutes:-new Date().getTimezoneOffset()})});
    if ($("message").value.trim() === text) $("message").value = "";
    await refresh();
    $("compose").scrollIntoView({block:"nearest"});
  } catch (err) { notify(err.message); }
  finally { $("send").disabled = false; $("send").textContent = "Send ↗"; }
};
$("message").onkeydown = event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    $("compose").requestSubmit();
  }
};
$("upload").onsubmit = async event => {
  event.preventDefault();
  const input = $("pdf"), file = input.files[0], button = event.currentTarget.querySelector("button");
  if (!file) return;
  if (file.size > 10 * 1024 * 1024) return notify("Choose a PDF smaller than 10 MB.");
  button.disabled = true;
  button.textContent = "Indexing…";
  try {
    const data = new FormData();
    data.append("file", file);
    const doc = await api("/api/documents", {method:"POST", body:data});
    input.value = "";
    await refresh();
    promptUser("", String(doc.id));
    notify("Ready to answer questions about " + doc.name);
  } catch (err) { notify(err.message); }
  finally { button.disabled = false; button.textContent = "Add to library"; }
};
const ctx = $("wave").getContext("2d");
for (let band = 0; band < 65; band++) {
  ctx.beginPath();
  for (let x = 0; x <= 620; x += 3) {
    const t = x / 620, u = band / 64;
    const y = 154 + 64 * Math.sin(6.5*t - 1 + 1.8*u) +
      72*Math.sin(5*t + 2.7*u) * Math.sin(Math.PI*t) + (u-.5)*(95+50*Math.cos(8*t));
    if (x === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  }
  ctx.strokeStyle = "rgba(93,66,139,.60)";
  ctx.lineWidth = 1.15;
  ctx.stroke();
}
$("today").textContent = new Date().toLocaleDateString(undefined,{month:"short",day:"numeric",year:"numeric"});
navigate();
refresh().catch(err => notify(err.message));
setInterval(checkDue, 5000);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) refresh().catch(err => notify(err.message));
});
