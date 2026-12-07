import { h, say } from "./dom.js";
import { lang, setLang, t } from "./i18n.js";
import { listView } from "./view-list.js";
import { pricesView } from "./view-prices.js";
import { reviewView } from "./view-review.js";

const isStatic = document.documentElement.dataset.mode === "static";
const { api } = await import(isStatic ? "./api-static.js" : "./api-server.js");
const state = { ...(await api.state()), isStatic };
const $ = (id) => document.getElementById(id);

function frame(route) {
  document.documentElement.lang = lang();
  const strip = state.isStatic ? t("strip_static") : state.mode === "demo" ? t("strip_demo") : t("strip_live", { model: state.model });
  $("strip").replaceChildren(h("p", {}, strip));
  const link = (href, label, on) => h("a", { href, "aria-current": on ? "page" : null }, label);
  $("top").replaceChildren(
    h("a", { class: "brand", href: "#/" }, "Offerte-assistent"),
    h("nav", {}, link("#/", t("nav_requests"), route !== "prices"), link("#/prices", t("nav_prices"), route === "prices")),
    h("div", { class: "langs" }, ["en", "nl"].map((l) =>
      h("button", { type: "button", "aria-pressed": String(l === lang()), onclick: () => { setLang(l); show(); } }, l.toUpperCase()))),
  );
  $("foot").replaceChildren(
    h("p", {}, t("foot")),
    state.mode === "demo" ? h("button", {
      type: "button", class: "link", onclick: async () => {
        if (!confirm(t("reset_sure"))) return;
        await api.reset();
        say(t("reset_done"));
        location.hash = "#/";
        show();
      },
    }, t("reset")) : "",
  );
}

let turn = 0;
async function show(moved = false) {
  const mine = ++turn;
  const [, page = "", id] = location.hash.split("/");
  frame(page);
  let view;
  try {
    view = page === "prices" ? await pricesView(api, state)
      : page === "request" ? await reviewView(api, state, id)
      : await listView(api, state);
  } catch (e) {
    console.warn(e);
    view = h("p", { class: "lost" }, e.status === 404 || e.status === 422 ? t("not_found") : t("err_offline"));
  }
  if (mine !== turn) return; // the user already moved on
  $("main").replaceChildren(view);
  if (moved) {
    scrollTo(0, 0);
    $("main").focus({ preventScroll: true });
  }
}

addEventListener("hashchange", () => show(true));
show();
