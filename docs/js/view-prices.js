import { h, options, say } from "./dom.js";
import { plain, unitOptions } from "./format.js";
import { t } from "./i18n.js";

export async function pricesView(api) {
  let list = await api.prices();
  const rows = h("div", { class: "services" });
  const saved = h("span", { class: "unsaved", hidden: true }, t("p_unsaved"));
  const dirty = () => (saved.hidden = false);

  function row(s) {
    const input = (key, props) => {
      const el = h("input", { value: s[key], maxlength: 200, autocomplete: "off", ...props });
      el.addEventListener("input", () => { s[key] = el.value; dirty(); });
      return el;
    };
    const pick = (key, pairs) => {
      const el = h("select", {}, options(pairs, s[key]));
      el.addEventListener("change", () => { s[key] = el.value; dirty(); });
      return el;
    };
    const always = h("input", { type: "checkbox", checked: s.always });
    always.addEventListener("change", () => { s.always = always.checked; dirty(); });
    const price = input("price", { value: /^\d+\.\d\d$/.test(s.price) ? plain(s.price, true) : s.price, inputmode: "decimal", maxlength: 14, class: "listed" });
    const cell = (cls, key, el) => h("label", { class: `cell ${cls}` }, h("span", {}, t(key)), el);
    return h("div", { class: "service" },
      cell("nl", "p_name_nl", input("name_nl", { maxlength: 80 })),
      cell("en", "p_name_en", input("name_en", { maxlength: 80 })),
      cell("u", "p_unit", pick("unit", unitOptions())),
      cell("p", "p_price", h("span", { class: "with-unit" }, h("span", { class: "unit" }, "€"), price)),
      cell("v", "p_vat", pick("vat", [...(s.vat ? [] : [["", t("choose")]]), ["9", "9%"], ["21", "21%"]])),
      cell("a", "p_always", always),
      h("button", { class: "icon", type: "button", title: t("remove"), "aria-label": t("p_remove", { name: s.name_nl }), onclick: () => { list = list.filter((x) => x !== s); draw(); dirty(); } }, "×"),
      h("details", {}, h("summary", {}, t("p_question")),
        cell("q", "p_question_nl", input("question_nl", {})), cell("q", "p_question_en", input("question_en", {}))));
  }
  const draw = () => rows.replaceChildren(...list.map(row));
  draw();

  async function save(e) {
    e.preventDefault();
    try {
      list = await api.savePrices(list);
      draw();
      saved.hidden = true;
      say(t("p_saved"));
    } catch (err) {
      say(err.detail === "offline" ? t("err_offline") : t("p_bad"), true);
    }
  }
  return h("form", { class: "prices", onsubmit: save },
    h("h1", {}, t("prices_title")), h("p", { class: "lead" }, t("prices_lead")),
    h("div", { class: "sheet" }, rows,
      h("button", { type: "button", class: "add", onclick: () => {
        list.push({ id: "", name_nl: "", name_en: "", unit: "m2", price: "", vat: "", always: false, question_nl: "", question_en: "" });
        draw();
        dirty();
        rows.lastChild.querySelector("input").focus();
      } }, `+ ${t("p_add")}`)),
    h("div", { class: "savebar" }, h("button", { class: "primary" }, t("p_save")), saved),
    h("section", { class: "vat-help open" }, h("h2", {}, t("vat_help")), h("p", {}, t("vat_help_1")), h("p", {}, t("vat_help_2")), h("p", {}, t("vat_help_3"))));
}
