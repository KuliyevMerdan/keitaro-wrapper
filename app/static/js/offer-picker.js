import { api, debounce, esc } from "./api.js";

/** Поле с автодополнением по офферам Keitaro: ищет по ID и по названию. */
export function offerPicker(root, { onSelect, placeholder = "ID или название оффера" } = {}) {
  root.classList.add("picker");
  root.innerHTML = `<input type="text" class="input" autocomplete="off" placeholder="${esc(placeholder)}"><ul class="picker-list" hidden></ul>`;
  const input = root.querySelector("input");
  const list = root.querySelector("ul");
  let items = [];
  let active = -1;
  let selected = null;
  let requestNo = 0; // ответы на старые запросы игнорируем, если пользователь успел допечатать

  const render = () => {
    list.innerHTML = items.length
      ? items
          .map(
            (o, i) =>
              `<li data-i="${i}" class="${i === active ? "active" : ""}"><span class="muted mono">#${esc(o.id)}</span> ${esc(o.name)}${
                o.state && o.state !== "active" ? ` <span class="badge">${esc(o.state)}</span>` : ""
              }</li>`,
          )
          .join("")
      : `<li class="empty">Ничего не найдено</li>`;
    list.hidden = false;
  };

  const search = debounce(async () => {
    const current = ++requestNo;
    try {
      const found = await api(`/api/offers?q=${encodeURIComponent(input.value)}&limit=20`);
      if (current !== requestNo || selected) return;
      items = found;
      active = items.length ? 0 : -1;
      render();
    } catch (error) {
      if (current !== requestNo) return;
      items = [];
      list.innerHTML = `<li class="empty">${esc(error.message)}</li>`;
      list.hidden = false;
    }
  }, 200);

  const choose = (offer) => {
    selected = offer;
    input.value = `#${offer.id} ${offer.name}`;
    list.hidden = true;
    onSelect?.(offer);
  };

  input.addEventListener("input", () => {
    if (selected) onSelect?.(null);
    selected = null;
    search();
  });
  input.addEventListener("focus", () => {
    if (!selected) search();
  });
  input.addEventListener("blur", () => setTimeout(() => (list.hidden = true), 150));
  input.addEventListener("keydown", (event) => {
    if (list.hidden || !items.length) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      active = (active + (event.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
      render();
    } else if (event.key === "Enter" && active >= 0) {
      event.preventDefault();
      choose(items[active]);
    } else if (event.key === "Escape") {
      list.hidden = true;
    }
  });
  list.addEventListener("mousedown", (event) => {
    const li = event.target.closest("li[data-i]");
    if (!li) return;
    event.preventDefault();
    choose(items[Number(li.dataset.i)]);
  });

  return {
    /** Выбранный оффер; если из списка не выбирали, но в поле ровно ID из найденных — он. */
    get value() {
      if (selected) return selected;
      const typed = input.value.trim().replace(/^#/, "");
      return items.find((o) => String(o.id) === typed) ?? null;
    },
    clear() {
      selected = null;
      input.value = "";
      list.hidden = true;
    },
    focus() {
      input.focus();
    },
  };
}
