import { api, esc, toast, warnIfNoApiKey } from "./api.js";
import { offerPicker } from "./offer-picker.js";

const form = document.getElementById("create-form");
const nameInput = document.getElementById("name");
const geoInput = document.getElementById("geo");
const geoChips = document.getElementById("geo-chips");
const submit = document.getElementById("submit");
const status = document.getElementById("status");
const result = document.getElementById("result");
const selects = {
  domain_id: document.getElementById("domain"),
  group_id: document.getElementById("group"),
  traffic_source_id: document.getElementById("source"),
};

const picker = offerPicker(document.getElementById("offer-picker"));

function parseGeo(raw) {
  return [...new Set(raw.split(/[\s,;]+/).map((c) => c.trim().toUpperCase()).filter(Boolean))];
}

geoInput.addEventListener("input", () => {
  geoChips.innerHTML = parseGeo(geoInput.value)
    .map((code) => `<span class="chip mono">${esc(code)}</span>`)
    .join("");
});

function fillSelect(select, items, defaultId) {
  const options = items.length ? items : [{ id: defaultId, name: "" }];
  select.innerHTML = options
    .map((i) => `<option value="${esc(i.id)}" ${i.id === defaultId ? "selected" : ""}>${esc(i.name || "—")} (id ${esc(i.id)})</option>`)
    .join("");
}

async function init() {
  const settings = await warnIfNoApiKey(document.getElementById("main"));
  if (!settings) return;
  document.getElementById("prefix").textContent = settings.campaign_prefix;
  document.getElementById("redirect-url").textContent = settings.geo_redirect_url;
  const defaults = settings.defaults;
  fillSelect(selects.domain_id, [], defaults.domain_id);
  fillSelect(selects.group_id, [], defaults.group_id);
  fillSelect(selects.traffic_source_id, [], defaults.traffic_source_id);
  if (!settings.api_key_set) return;
  try {
    const dict = await api("/api/dictionaries");
    fillSelect(selects.domain_id, dict.domains, defaults.domain_id);
    fillSelect(selects.group_id, dict.groups, defaults.group_id);
    fillSelect(selects.traffic_source_id, dict.traffic_sources, defaults.traffic_source_id);
  } catch (error) {
    toast(`Справочники не загрузились: ${error.message}`, "error");
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const offer = picker.value;
  if (!nameInput.value.trim()) return toast("Укажите название кампании", "error");
  if (!parseGeo(geoInput.value).length) return toast("Укажите хотя бы одну страну", "error");
  if (!offer) return toast("Выберите оффер из списка", "error");

  submit.disabled = true;
  status.textContent = "Создаю кампанию и потоки…";
  try {
    const campaign = await api("/api/campaigns", {
      method: "POST",
      body: {
        name: nameInput.value,
        geo: geoInput.value,
        offer_id: offer.id,
        domain_id: Number(selects.domain_id.value) || null,
        group_id: Number(selects.group_id.value) || null,
        traffic_source_id: Number(selects.traffic_source_id.value) || null,
      },
    });
    result.innerHTML = `
      <div class="card">
        <div class="alert ok">Кампания создана</div>
        <div class="form">
          <label>Кампания</label><div><b>${esc(campaign.name)}</b> <span class="muted">id ${esc(campaign.id)}${campaign.alias ? `, alias ${esc(campaign.alias)}` : ""}</span></div>
          <label>Поток 1</label><div>${campaign.countries.map((c) => `<span class="chip mono">${esc(c)}</span>`).join(" ")} → ${esc(document.getElementById("redirect-url").textContent)} <span class="muted small">(id ${esc(campaign.streams.geo)})</span></div>
          <label>Поток 2</label><div>остальные → #${esc(campaign.offer.id)} ${esc(campaign.offer.name)}, 100% <span class="muted small">(id ${esc(campaign.streams.offers)})</span></div>
        </div>
        <div class="row" style="margin-top:16px">
          <a class="btn primary" href="/campaigns/${esc(campaign.id)}">Открыть в редакторе</a>
          <a class="btn" href="${esc(campaign.admin_url)}" target="_blank" rel="noopener">Открыть в Keitaro</a>
        </div>
      </div>`;
    form.reset();
    picker.clear();
    geoChips.innerHTML = "";
    result.scrollIntoView({ behavior: "smooth", block: "start" });
    toast("Кампания создана");
  } catch (error) {
    toast(error.message, "error");
  } finally {
    submit.disabled = false;
    status.textContent = "";
  }
});

init();
