import { h, say } from "./dom.js";
import { ago, euro } from "./format.js";
import { has, t } from "./i18n.js";

export const statusTag = (status) => h("span", { class: `swatch ${status}` }, t(`status_${status}`));
export const errorText = (code) => t(has(`err_${code}`) ? `err_${code}` : "err_failed");

function row(r) {
  return h("li", {}, h("a", { class: "row", href: `#/request/${r.id}` },
    statusTag(r.status),
    h("span", { class: "who" },
      h("strong", {}, r.customer || t(r.status === "new" ? "unread" : "unnamed")),
      r.flagged ? h("em", { class: "flagged" }, t("flagged")) : ""),
    h("span", { class: "excerpt" }, r.excerpt),
    h("span", { class: "when" }, `${t(`channel_${r.channel}`)}, ${ago(r.created_at)}`),
    h("span", { class: r.total ? "sum" : "sum none" }, r.total ? euro(r.total) : r.status === "new" ? "" : t("no_total"))));
}

function composer(api, state) {
  const text = h("textarea", { id: "text", rows: 7, maxlength: 20000, required: true });
  const channel = h("select", { id: "channel" }, h("option", { value: "email" }, t("channel_email")), h("option", { value: "whatsapp" }, t("channel_whatsapp")));
  const button = h("button", { class: "primary" }, t("add_button"));
  const file = h("input", { type: "file", id: "file", accept: "application/pdf,.pdf" });

  async function send(job) {
    button.disabled = file.disabled = true;
    button.textContent = t("add_busy");
    try {
      location.hash = `#/request/${(await job()).id}`;
    } catch (e) {
      say(errorText(e.detail), true);
      button.disabled = file.disabled = false;
      button.textContent = t("add_button");
      file.value = "";
    }
  }
  file.addEventListener("change", () => file.files[0] && send(() => api.addPdf(file.files[0])));
  return h("form", { class: "sheet composer", onsubmit: (e) => { e.preventDefault(); if (text.value.trim()) send(() => api.addText(text.value, channel.value)); } },
    h("h2", {}, t("add_title")),
    h("label", { for: "text" }, t("add_label")), text,
    h("div", { class: "pair" }, h("label", { for: "channel" }, t("add_channel")), channel),
    button,
    h("label", { class: "file", for: "file" }, t("add_pdf"), file),
    state.mode === "demo" ? h("p", { class: "note" }, t("add_demo")) : "");
}

const tryIt = () => h("aside", { class: "sheet composer" },
  h("h2", {}, t("static_title")),
  h("ol", {}, h("li", {}, t("static_1")), h("li", {}, t("static_2")), h("li", {}, t("static_3"))),
  h("p", { class: "note" }, t("static_note")));

export async function listView(api, state) {
  const rows = await api.list();
  const part = (cls, value, label) => h("div", { class: `part ${cls}` }, h("span", { class: "big" }, value), h("span", { class: "cap" }, label));
  return h("div", {},
    h("section", { class: "intro" },
      h("div", {}, h("h1", {}, t("title")), h("p", {}, t("lead"))),
      h("div", { class: "equation" },
        part("said", "60 m²", t("eq_qty")), h("span", { class: "op" }, "×"),
        part("listed", euro("22.00"), t("eq_price")), h("span", { class: "op" }, "="),
        part("result", euro("1320.00"), t("eq_sum")))),
    h("div", { class: "home" },
      h("ul", { class: "requests sheet" }, rows.map(row)),
      state.isStatic ? tryIt() : composer(api, state)));
}
