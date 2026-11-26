import { api, esc, warnIfNoApiKey } from "./api.js";

const rows = document.getElementById("rows");
const search = document.getElementById("search");
let campaigns = [];

function render() {
  const q = search.value.trim().toLowerCase();
  const visible = campaigns.filter((c) => !q || String(c.id) === q || String(c.name || "").toLowerCase().includes(q));
  rows.innerHTML = visible.length
    ? visible
        .map(
          (c) => `
      <tr class="clickable" data-id="${esc(c.id)}">
        <td class="mono">${esc(c.id)}</td>
        <td><a href="/campaigns/${esc(c.id)}">${esc(c.name)}</a> ${c.created_here ? '<span class="badge ok">создана здесь</span>' : ""}</td>
        <td class="mono muted">${esc(c.alias)}</td>
        <td>${esc(c.state)}</td>
        <td class="muted small">${esc(c.updated_at)}</td>
      </tr>`,
        )
        .join("")
    : `<tr><td colspan="5" class="muted">${campaigns.length ? "Ничего не найдено" : "Кампаний пока нет"}</td></tr>`;
}

rows.addEventListener("click", (event) => {
  const tr = event.target.closest("tr[data-id]");
  if (tr && !event.target.closest("a")) location.href = `/campaigns/${tr.dataset.id}`;
});
search.addEventListener("input", render);

async function init() {
  await warnIfNoApiKey(document.getElementById("main"));
  try {
    campaigns = await api("/api/campaigns");
    render();
  } catch (error) {
    rows.innerHTML = `<tr><td colspan="5" class="alert error">${esc(error.message)}</td></tr>`;
  }
}

init();
