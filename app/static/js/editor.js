import { api, esc, toast, warnIfNoApiKey } from "./api.js";
import { offerPicker } from "./offer-picker.js";

const campaignId = Number(location.pathname.split("/").filter(Boolean).pop());
const streamsEl = document.getElementById("streams");

/** streamId -> { stream, original, rows, total, error, editing, busy, picker } */
const drafts = new Map();

const clone = (rows) => rows.map((r) => ({ ...r }));
const activeTotal = (rows) => rows.filter((r) => !r.removed).reduce((sum, r) => sum + r.share, 0);
const fingerprint = (rows) => JSON.stringify(rows.map((r) => [r.offer_id, r.share, r.removed, r.pinned]));
const isDirty = (d) => fingerprint(d.rows) !== fingerprint(d.original);
const anyDirty = () => [...drafts.values()].some(isDirty);
const toPayload = (r) => ({ offer_id: r.offer_id, share: r.share, pinned: r.pinned, removed: r.removed });

function localError(rows) {
  if (!rows.some((r) => !r.removed)) return "В потоке должен остаться хотя бы один оффер";
  const total = activeTotal(rows);
  return total === 100 ? null : `Сумма долей ${total}%, а должна быть 100%`;
}

// ---------- отрисовка ----------

function filtersText(filters) {
  if (!filters.length) return "без фильтров";
  return filters
    .map((f) => {
      const payload = Array.isArray(f.payload) ? f.payload.join(", ") : JSON.stringify(f.payload);
      return `${esc(f.name)} ${f.mode === "reject" ? "отклонять" : "принимать"}: <span class="mono">${esc(payload)}</span>`;
    })
    .join("; ");
}

function streamSkeleton(stream) {
  const meta = `#${esc(stream.position)} · ${esc(stream.type)} · ${esc(stream.schema)} · id ${esc(stream.id)}`;
  const body = stream.editable
    ? `<div data-slot="table"></div>
       <div class="row" style="margin-top:10px">
         <span data-slot="total"></span>
         <span class="spacer"></span>
         <button class="btn small ghost" type="button" data-act="evenly">Поровну, снять закрепления</button>
       </div>
       <div class="add-row"><div data-slot="picker"></div><button class="btn" type="button" data-act="add">Добавить</button></div>`
    : `<p style="margin:12px 0 4px">Редирект → <a href="${esc(stream.action_payload)}" target="_blank" rel="noopener">${esc(stream.action_payload)}</a></p>
       <p class="muted small" style="margin:0">Фильтры: ${filtersText(stream.filters)}</p>`;
  return `
    <section class="card stream" data-stream="${esc(stream.id)}">
      <div data-slot="draft"></div>
      <div class="stream-head">
        <h2>${esc(stream.name)}</h2>
        <span class="muted small">${meta}</span>
        ${stream.editable && stream.filters.length ? `<span class="muted small">· ${filtersText(stream.filters)}</span>` : ""}
      </div>
      <div class="stream-body">${body}</div>
    </section>`;
}

function rowHtml(r, editing) {
  const badges = [
    r.removed ? '<span class="badge">удалён</span>' : "",
    r.isNew ? '<span class="badge">новый</span>' : "",
    !r.removed && r.state && r.state !== "active" ? `<span class="badge">${esc(r.state)}</span>` : "",
  ].join(" ");
  const share =
    editing === r.offer_id
      ? `<input class="input share-input" type="number" min="0" max="100" step="1" value="${esc(r.share)}" data-share-input>`
      : `<button class="share-btn" type="button" data-act="edit" ${r.removed ? "disabled" : ""} title="Изменить долю">${esc(r.share)}%</button>`;
  return `
    <tr class="${r.removed ? "removed" : ""} ${r.isNew ? "new" : ""}" data-offer="${esc(r.offer_id)}">
      <td><span class="mono muted">#${esc(r.offer_id)}</span> ${esc(r.name)} ${badges}</td>
      <td class="share">${share}</td>
      <td class="pin"><button class="pin-btn ${r.pinned ? "on" : ""}" type="button" data-act="pin" ${r.removed ? "disabled" : ""}
          title="${r.pinned ? "Открепить долю" : "Закрепить долю: она не изменится при пересчёте"}">📌</button></td>
      <td class="actions">${
        r.removed
          ? `<button class="btn small" type="button" data-act="restore">↺ Вернуть</button>`
          : `<button class="btn small danger" type="button" data-act="remove">Удалить</button>`
      }</td>
    </tr>`;
}

function renderStream(streamId) {
  const d = drafts.get(streamId);
  const card = streamsEl.querySelector(`[data-stream="${streamId}"]`);
  const dirty = isDirty(d);
  card.classList.toggle("dirty", dirty);

  card.querySelector('[data-slot="draft"]').innerHTML = dirty
    ? `<div class="draft-bar">
         <b>Черновик</b><span class="muted small">изменения ещё не отправлены в Keitaro</span>
         <span class="spacer"></span>
         <button class="btn primary small" type="button" data-act="push" ${d.error || d.busy ? "disabled" : ""}>Отправить в Keitaro</button>
         <button class="btn small" type="button" data-act="cancel" ${d.busy ? "disabled" : ""}>Отменить</button>
       </div>`
    : "";

  card.querySelector('[data-slot="table"]').innerHTML = `
    <table class="offers">
      <thead><tr><th>Оффер</th><th>Доля</th><th title="Закреплённая доля">📌</th><th></th></tr></thead>
      <tbody>${d.rows.map((r) => rowHtml(r, d.editing)).join("") || '<tr><td colspan="4" class="muted">Офферов нет</td></tr>'}</tbody>
    </table>`;

  card.querySelector('[data-slot="total"]').innerHTML = `
    <span class="total ${d.error ? "bad" : "ok"}">Итого: ${esc(d.total)}%</span>
    ${d.error ? `<span class="small" style="color:var(--danger)">${esc(d.error)}</span>` : ""}`;

  const input = card.querySelector("[data-share-input]");
  if (input) {
    input.focus();
    input.select();
  }
}

function resetDraft(stream) {
  const prev = drafts.get(stream.id);
  const original = clone(stream.offers);
  drafts.set(stream.id, {
    stream,
    original,
    rows: clone(original),
    total: activeTotal(original),
    error: localError(original),
    editing: null,
    busy: false,
    picker: prev?.picker ?? null,
  });
}

function mountStreams(view) {
  streamsEl.innerHTML = view.streams.map(streamSkeleton).join("") || '<div class="card muted">В кампании нет потоков</div>';
  drafts.clear();
  for (const stream of view.streams) {
    if (!stream.editable) continue;
    resetDraft(stream);
    const card = streamsEl.querySelector(`[data-stream="${stream.id}"]`);
    drafts.get(stream.id).picker = offerPicker(card.querySelector('[data-slot="picker"]'), { placeholder: "Добавить оффер: ID или название" });
    renderStream(stream.id);
  }
}

// ---------- действия ----------

async function applyChange(streamId, mutate) {
  const d = drafts.get(streamId);
  const next = clone(d.rows);
  mutate(next);
  try {
    const res = await api("/api/shares/rebalance", { method: "POST", body: { offers: next.map(toPayload) } });
    const shares = new Map(res.offers.map((o) => [o.offer_id, o.share]));
    next.forEach((r) => (r.share = shares.get(r.offer_id) ?? r.share));
    d.rows = next;
    d.total = res.total;
    d.error = res.error;
  } catch (error) {
    toast(error.message, "error");
  }
  d.editing = null;
  renderStream(streamId);
}

function findRow(rows, offerId) {
  return rows.find((r) => r.offer_id === offerId);
}

const actions = {
  remove(streamId, offerId) {
    return applyChange(streamId, (rows) => {
      const i = rows.findIndex((r) => r.offer_id === offerId);
      if (rows[i].isNew) rows.splice(i, 1);
      else rows[i].removed = true;
    });
  },

  restore(streamId, offerId) {
    return applyChange(streamId, (rows) => (findRow(rows, offerId).removed = false));
  },

  async pin(streamId, offerId) {
    const d = drafts.get(streamId);
    const row = findRow(d.rows, offerId);
    const pinned = !row.pinned;
    try {
      // Закрепление живёт только в обёртке, поэтому сохраняем сразу, без «Отправить»
      await api(`/api/campaigns/${campaignId}/streams/${streamId}/offers/${offerId}/pin`, {
        method: "PUT",
        body: { pinned, share: row.share },
      });
    } catch (error) {
      return toast(error.message, "error");
    }
    const originalRow = findRow(d.original, offerId);
    if (originalRow) originalRow.pinned = pinned;
    return applyChange(streamId, (rows) => (findRow(rows, offerId).pinned = pinned));
  },

  edit(streamId, offerId) {
    const d = drafts.get(streamId);
    d.editing = offerId;
    renderStream(streamId);
  },

  evenly(streamId) {
    return applyChange(streamId, (rows) => rows.forEach((r) => (r.pinned = false)));
  },

  add(streamId) {
    const d = drafts.get(streamId);
    const offer = d.picker.value;
    if (!offer) return toast("Выберите оффер из списка", "error");
    const existing = findRow(d.rows, offer.id);
    if (existing && !existing.removed) return toast(`Оффер #${offer.id} уже есть в потоке`, "error");
    d.picker.clear();
    return applyChange(streamId, (rows) => {
      const row = findRow(rows, offer.id);
      if (row) row.removed = false;
      else rows.push({ offer_id: offer.id, name: offer.name, share: 0, state: "active", pinned: false, removed: false, isNew: true });
    });
  },

  cancel(streamId) {
    const d = drafts.get(streamId);
    d.rows = clone(d.original);
    d.total = activeTotal(d.rows);
    d.error = localError(d.rows);
    d.editing = null;
    renderStream(streamId);
  },

  async push(streamId) {
    const d = drafts.get(streamId);
    d.busy = true;
    renderStream(streamId);
    try {
      const stream = await api(`/api/campaigns/${campaignId}/streams/${streamId}/push`, {
        method: "POST",
        body: {
          offers: d.rows.map(toPayload),
          base: d.original.filter((r) => !r.removed).map((r) => ({ offer_id: r.offer_id, share: r.share })),
        },
      });
      resetDraft(stream);
      toast("Изменения отправлены в Keitaro");
      loadHistory();
    } catch (error) {
      d.busy = false;
      toast(error.message, "error");
    }
    renderStream(streamId);
  },
};

function commitShareEdit(input) {
  const card = input.closest("[data-stream]");
  const streamId = Number(card.dataset.stream);
  const offerId = Number(input.closest("[data-offer]").dataset.offer);
  const d = drafts.get(streamId);
  if (d.editing !== offerId) return;
  const value = Number(input.value);
  if (!Number.isInteger(value) || value < 0 || value > 100) {
    toast("Доля — целое число от 0 до 100", "error");
    d.editing = null;
    return renderStream(streamId);
  }
  d.editing = null; // Enter и потеря фокуса не должны применить правку дважды
  // Долю, заданную руками, закрепляем, иначе пересчёт её тут же перезапишет
  applyChange(streamId, (rows) => {
    const row = findRow(rows, offerId);
    row.share = value;
    row.pinned = true;
  });
}

streamsEl.addEventListener("click", (event) => {
  const button = event.target.closest("[data-act]");
  if (!button || button.disabled) return;
  const streamId = Number(button.closest("[data-stream]").dataset.stream);
  const offerEl = button.closest("[data-offer]");
  actions[button.dataset.act]?.(streamId, offerEl ? Number(offerEl.dataset.offer) : null);
});

streamsEl.addEventListener("keydown", (event) => {
  const input = event.target.closest("[data-share-input]");
  if (!input) return;
  if (event.key === "Enter") {
    event.preventDefault();
    commitShareEdit(input);
  } else if (event.key === "Escape") {
    const streamId = Number(input.closest("[data-stream]").dataset.stream);
    drafts.get(streamId).editing = null;
    renderStream(streamId);
  }
});

streamsEl.addEventListener("focusout", (event) => {
  const input = event.target.closest("[data-share-input]");
  if (input) commitShareEdit(input);
});

window.addEventListener("beforeunload", (event) => {
  if (anyDirty()) event.preventDefault();
});

// ---------- загрузка ----------

const ACTIONS = { create_campaign: "кампания создана", update_offers: "офферы изменены" };

function historyLine(op) {
  const when = op.created_at ? new Date(op.created_at.endsWith("Z") || op.created_at.includes("+") ? op.created_at : `${op.created_at}Z`).toLocaleString() : "";
  const d = op.details || {};
  let text = "";
  if (op.action === "create_campaign") {
    text = `страны ${esc((d.countries || []).join(", "))}, оффер #${esc(d.offer_id)}`;
  } else if (op.action === "update_offers") {
    const parts = [];
    if (d.added?.length) parts.push(`добавлены ${d.added.map((id) => `#${esc(id)}`).join(", ")}`);
    if (d.removed?.length) parts.push(`удалены ${d.removed.map((id) => `#${esc(id)}`).join(", ")}`);
    const shares = Object.entries(d.after || {}).map(([id, share]) => `#${esc(id)} ${esc(share)}%`);
    parts.push(`доли: ${shares.join(", ")}`);
    text = parts.join("; ");
  }
  return `<li><span class="muted">${esc(when)}</span> · <b>${esc(ACTIONS[op.action] || op.action)}</b>${op.stream_id ? ` <span class="muted">(поток ${esc(op.stream_id)})</span>` : ""} — ${text}</li>`;
}

async function loadHistory() {
  try {
    const ops = await api(`/api/campaigns/${campaignId}/history`);
    document.getElementById("history").innerHTML = ops.length ? ops.map(historyLine).join("") : '<li class="muted">Пока пусто</li>';
  } catch {
    /* история не критична */
  }
}

async function load() {
  try {
    const view = await api(`/api/campaigns/${campaignId}`);
    const c = view.campaign;
    document.title = `${c.name} · Keitaro wrapper`;
    document.getElementById("title").textContent = c.name;
    document.getElementById("subtitle").textContent = `id ${c.id}${c.alias ? ` · alias ${c.alias}` : ""}${c.state ? ` · ${c.state}` : ""}`;
    document.getElementById("admin-link").href = view.admin_url;
    mountStreams(view);
  } catch (error) {
    document.getElementById("title").textContent = "Не удалось загрузить кампанию";
    streamsEl.innerHTML = `<div class="alert error">${esc(error.message)}</div>`;
  }
  loadHistory();
}

document.getElementById("refresh").addEventListener("click", () => {
  if (anyDirty()) return toast("Сначала отправьте или отмените черновики потоков", "error");
  load();
});

warnIfNoApiKey(document.getElementById("main"));
load();
