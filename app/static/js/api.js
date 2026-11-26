export async function api(path, { method = "GET", body } = {}) {
  const response = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (response.status === 204) return null;
  let data = null;
  try {
    data = await response.json();
  } catch {
    /* пустой ответ */
  }
  if (!response.ok) {
    const detail = data?.detail;
    const message = Array.isArray(detail)
      ? detail.map((d) => `${(d.loc || []).slice(1).join(".")}: ${d.msg}`).join("; ")
      : detail || `Ошибка ${response.status}`;
    throw new Error(message);
  }
  return data;
}

export function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

export function debounce(fn, ms) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
}

let toastTimer;
export function toast(message, kind = "info") {
  let el = document.getElementById("toast");
  if (!el) {
    el = document.createElement("div");
    el.id = "toast";
    document.body.appendChild(el);
  }
  el.textContent = message;
  el.className = `show ${kind}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (el.className = kind), kind === "error" ? 6000 : 3000);
}

export async function warnIfNoApiKey(container) {
  try {
    const settings = await api("/api/settings");
    if (!settings.api_key_set) {
      container.insertAdjacentHTML(
        "afterbegin",
        `<div class="alert">Не задан <span class="mono">KEITARO_API_KEY</span>. Скопируйте ключ из админки Keitaro (кнопка «API ключ») в файл <span class="mono">.env</span> и перезапустите сервер.</div>`,
      );
    }
    return settings;
  } catch {
    return null;
  }
}
