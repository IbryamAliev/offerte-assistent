// Small helpers for building the page. Text always goes in as text, never as HTML.

export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "value" || key === "checked" || key === "disabled") el[key] = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  el.append(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
  return el;
}

export const options = (pairs, selected) =>
  pairs.map(([value, label]) => {
    const option = h("option", { value }, label);
    option.selected = value === selected;
    return option;
  });

let timer;
export function say(text, isError = false) {
  const el = document.getElementById("status");
  el.textContent = text;
  el.className = isError ? "show error" : "show";
  clearTimeout(timer);
  timer = setTimeout(() => (el.className = ""), isError ? 6000 : 2200);
}
