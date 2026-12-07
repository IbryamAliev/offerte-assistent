import { h, options, say } from "./dom.js";
import { euro, longDate, plain, unit, unitOptions } from "./format.js";
import { customerMessage, lang, t } from "./i18n.js";
import { errorText, statusTag } from "./view-list.js";

const VAT_RULES = "https://www.belastingdienst.nl/wps/wcm/connect/bldcontentnl/belastingdienst/zakelijk/btw/tarieven_en_vrijstellingen/diensten_9_btw/werkzaamheden_aan_woningen/werkzaamheden_aan_woningen";
const nameOf = (o) => o[`name_${lang()}`] || o.name_nl;

/** The customer's text, with the words that were used marked. */
function original(request) {
  const chars = Array.from(request.text); // positions from the server count whole characters, emoji included
  const spans = [
    ...request.facts.map((f, i) => ({ from: (f.focus || f.span)[0], to: (f.focus || f.span)[1], fact: i })),
    ...request.flags.filter((f) => f.code === "steering").map((f) => ({ from: f.span[0], to: f.span[1], bad: true })),
  ];
  const edges = [...new Set([0, chars.length, ...spans.flatMap((s) => [s.from, s.to])])].sort((a, b) => a - b);
  return edges.slice(0, -1).map((from, i) => {
    const text = chars.slice(from, edges[i + 1]).join("");
    const here = spans.filter((s) => s.from <= from && from < s.to);
    if (!here.length) return text;
    const bad = here.some((s) => s.bad);
    return h("mark", { class: bad ? "bad" : "said", "data-facts": here.map((s) => s.fact).filter((n) => n !== undefined).join(" ") }, text);
  });
}

export async function reviewView(api, state, id) {
  let request = await api.get(id);
  const services = await api.prices();
  const root = h("article", { class: "review" });

  const draw = (next) => { request = next; root.replaceChildren(...build()); };
  const attempt = async (job, done) => {
    try { done(await job()); } catch (e) { say(e.detail === "offline" ? t("err_offline") : t("err_save"), true); }
  };

  function build() {
    const head = h("header", { class: "review-head" },
      h("a", { class: "back", href: "#/" }, t("back")),
      h("h1", {}, request.draft ? request.draft.customer_name || t("unnamed") : t("unread")),
      statusTag(request.status), h("p", { class: "head-sum" }, h("output", { class: "head-total" }), h("small", { hidden: true }, t("incl_vat"))));
    const letter = h("section", { class: "letter sheet" },
      h("div", { class: "bar" }, h("h2", {}, t("original")),
        request.has_file ? h("a", { href: api.originalUrl(request), target: "_blank", rel: "noopener" }, t("open_pdf")) : h("span", {}, t(`channel_${request.channel}`))),
      h("div", { class: "text" }, original(request)),
      request.read_by ? h("p", { class: "note" },
        request.read_by === "demo" ? t("read_by_demo") : request.read_by === "hand" ? t("read_by_hand") : t("read_by", { model: request.read_by }),
        state.mode === "live" && request.status !== "approved" ? [" ", h("button", { class: "link", onclick: again }, t("read_again"))] : "") : "");
    return [head, h("div", { class: "columns" }, letter, request.draft ? editor(head) : unread())];
  }

  async function again(e) {
    if (!confirm(t("read_again_sure"))) return;
    e.currentTarget.disabled = true;
    await attempt(() => api.read(request.id), (next) => { draw(next); if (next.read_error) say(errorText(next.read_error), true); });
  }

  function unread() {
    const go = async (button, job) => {
      button.disabled = true;
      await attempt(job, draw);
      button.disabled = false;
    };
    return h("section", { class: "sheet unread" },
      h("h2", {}, t("read_title")),
      request.read_error ? h("p", { class: "warn" }, errorText(request.read_error)) : "",
      h("div", { class: "buttons" },
        request.read_error === "demo_only" ? "" : h("button", { class: "primary", onclick: (e) => go(e.currentTarget, () => api.read(request.id)) }, t("read_button")),
        h("button", { onclick: (e) => go(e.currentTarget, () => api.manual(request.id)) }, t("by_hand"))));
  }

  function editor(head) {
    const draft = structuredClone(request.draft);
    const locked = request.status === "approved";
    const flags = h("div", { class: "flags" });
    const questions = h("section", { class: "sheet questions" });
    const lines = h("div", { class: "lines", role: "table", "aria-label": t("quote") });
    const totals = h("div", { class: "totals" });
    const bar = h("div", { class: "approve sheet" });
    let patches = []; // functions that refresh one line without touching its fields

    // Saves run one after another, so quick edits cannot overtake each other.
    let queue = Promise.resolve();
    const save = (rebuild = false) => {
      if (rebuild) drawLines();
      queue = queue.then(() => attempt(() => api.saveDraft(request.id, draft), (next) => { request = next; refresh(); }));
      return queue;
    };

    // --- what the customer says ---
    let pinned = -1; // the fact that was clicked stays marked
    const focusFact = (i, jump) => {
      if (jump) pinned = i;
      root.querySelectorAll("mark.on").forEach((m) => m.classList.remove("on"));
      const marks = [...root.querySelectorAll("mark[data-facts]")].filter((m) => m.dataset.facts.split(" ").includes(String(i)));
      marks.forEach((m) => m.classList.add("on"));
      if (jump) marks[0]?.scrollIntoView({ block: "center", behavior: "smooth" });
    };
    const factRow = (f, i) => {
      const line = f.line_id && request.quote.lines.find((l) => l.id === f.line_id);
      const work = line && draft.lines.find((l) => l.id === f.line_id);
      const value = f.kind !== "work" ? f.value : work?.service_id ? nameOf(line) : f.value;
      return h("li", { onmouseenter: () => focusFact(i), onmouseleave: () => focusFact(pinned) },
        h("span", { class: "kind" }, t(`fact_${f.kind}`)),
        h("span", { class: "value" }, value, f.kind !== "work" ? "" : f.quantity ? [" ", h("mark", { class: "said" }, f.quantity)] : h("small", { class: "warn" }, ` ${t("fact_no_quantity")}`)),
        h("button", { class: "source", title: t("show_source"), onclick: () => focusFact(i, true) }, f.sentence));
    };
    const facts = request.read_by === "hand" ? "" : h("section", { class: "sheet facts" }, h("h2", {}, t("facts")),
      request.facts.length ? h("ul", {}, request.facts.map(factRow)) : h("p", {}, t("fact_none")));

    // --- fields and lines ---
    const field = (key, wide) => {
      const input = h("input", { id: `f_${key}`, value: draft[key], disabled: locked, maxlength: 120, autocomplete: "off" });
      input.addEventListener("change", () => { draft[key] = input.value; save(); });
      return h("div", { class: wide ? "field wide" : "field" }, h("label", { for: `f_${key}` }, t(key === "customer_name" ? "f_name" : `f_${key}`)), input);
    };

    function lineRow(line) {
      const computed = () => request.quote.lines.find((l) => l.id === line.id);
      const service = services.find((s) => s.id === line.service_id);
      const name = service ? nameOf(service) : line.label;

      const qty = h("input", { class: line.origin === "request" ? "said" : "", inputmode: "decimal", value: shown(line.qty), disabled: locked, "aria-label": `${t("col_qty")}: ${name}` });
      const price = h("input", { inputmode: "decimal", value: shown(line.unit_price) || (service ? plain(service.price, true) : ""), disabled: locked, "aria-label": `${t("col_price")}: ${name}` });
      const vat = h("select", { disabled: locked, "aria-label": `${t("col_vat")}: ${name}` },
        options([...(service ? [] : [["", t("choose")]]), ["9", "9%"], ["21", "21%"]], line.vat || service?.vat || ""));
      const amount = h("output", { class: "amount" });
      const qtyNote = h("small", {});
      const priceNote = h("small", {});

      for (const el of [qty, price]) el.addEventListener("focus", () => el.select());
      qty.addEventListener("change", () => { line.qty = qty.value.trim(); save(); });
      price.addEventListener("change", () => {
        const typed = price.value.trim();
        line.unit_price = service && (typed === "" || typed === plain(service.price, true)) ? "" : typed;
        if (service && typed === "") price.value = plain(service.price, true);
        save();
      });
      vat.addEventListener("change", () => { line.vat = vat.value; draft.vat_checked = false; save(); });

      const unitPick = service ? h("span", { class: "unit" }, unit(service.unit)) : h("select", { class: "unit", disabled: locked, "aria-label": t("p_unit") }, options(unitOptions(), line.unit));
      if (!service) unitPick.addEventListener("change", () => { line.unit = unitPick.value; save(); });

      const what = h("div", { class: "cell what", role: "cell" });
      if (service) {
        what.append(h("strong", {}, name), line.room ? h("span", { class: "room" }, line.room) : "", line.origin === "always" ? h("small", {}, t("fixed_line")) : "");
      } else {
        const label = h("input", { value: line.label, disabled: locked, maxlength: 120, "aria-label": t("own_label"), placeholder: t("own_label") });
        label.addEventListener("change", () => { line.label = label.value; save(); });
        const link = h("select", { disabled: locked, "aria-label": t("link_service") }, options([["", t("link_service")], ...services.map((s) => [s.id, nameOf(s)])], ""));
        link.addEventListener("change", () => { line.service_id = link.value; line.unit_price = line.vat = ""; draft.vat_checked = false; save(true); });
        what.append(label, line.origin === "request" ? h("small", { class: "warn" }, t("not_in_list")) : "", locked ? "" : h("div", { class: "resolve" }, link, h("small", {}, t("or_price"))));
      }

      patches.push(() => {
        const c = computed();
        if (!c) return;
        const missing = c.issues.includes("quantity");
        amount.textContent = c.amount ? euro(c.amount) : "";
        qty.setAttribute("aria-invalid", String(missing));
        qtyNote.textContent = missing ? t(line.qty ? "check_number" : "missing") : "";
        price.setAttribute("aria-invalid", String(c.issues.includes("price") || c.issues.includes("not_in_list")));
        price.className = c.price_source === "list" ? "listed" : "";
        priceNote.textContent = c.issues.includes("price") ? t("check_number") : c.price_source === "typed" && service ? t("own_price") : "";
        vat.setAttribute("aria-invalid", String(c.issues.includes("vat")));
        vat.value = line.vat || service?.vat || "";
      });

      return h("div", { class: "line", role: "row" },
        what,
        h("div", { class: "cell qty", role: "cell" }, h("span", { class: "with-unit" }, qty, unitPick), qtyNote),
        h("div", { class: "cell price", role: "cell" }, h("span", { class: "with-unit" }, h("span", { class: "unit" }, "€"), price), priceNote),
        h("div", { class: "cell vat", role: "cell" }, vat),
        h("div", { class: "cell sum", role: "cell" }, amount),
        h("div", { class: "cell del", role: "cell" }, locked ? "" : h("button", {
          class: "icon", "aria-label": t("remove_line", { name }), title: t("remove"),
          onclick: () => { draft.lines = draft.lines.filter((l) => l !== line); save(true); },
        }, "×")));
    }

    function drawLines() {
      patches = [];
      const col = (key) => h("span", { role: "columnheader" }, t(key));
      lines.replaceChildren(
        h("div", { class: "line heads", role: "row" }, col("col_work"), col("col_qty"), col("col_price"), col("col_vat"), col("col_amount"), h("span", {})),
        ...draft.lines.map(lineRow));
      if (!locked) {
        const add = h("select", { class: "add", "aria-label": t("add_line") }, options([["", `+ ${t("add_line")}`], ...services.map((s) => [s.id, nameOf(s)]), ["own", t("add_own")]], ""));
        add.addEventListener("change", () => {
          const service = services.find((s) => s.id === add.value);
          const id = `h${Date.now().toString(36)}`;
          draft.lines.push({ id, origin: "hand", service_id: service?.id ?? null, label: "", room: "", unit: service?.unit ?? "m2", qty: service?.always ? "1" : "", unit_price: "", vat: "" });
          draft.vat_checked = false;
          save(true);
        });
        lines.append(add);
      }
      patches.forEach((p) => p());
    }

    // --- the parts that follow every change ---
    function refresh() {
      patches.forEach((p) => p());
      head.querySelector(".swatch").replaceWith(statusTag(request.status));
      head.querySelector(".head-total").textContent = request.quote.totals ? euro(request.quote.totals.gross) : t("no_total");
      head.querySelector(".head-sum small").hidden = !request.quote.totals;
      head.querySelector("h1").textContent = draft.customer_name || t("unnamed");

      const bad = request.flags.filter((f) => f.code === "steering");
      const ids = new Set(draft.lines.map((l) => l.id));
      flags.replaceChildren(
        bad.length ? h("div", { class: "flag bad" }, h("strong", {}, t("flag_steering_title")), h("p", {}, t("flag_steering"))) : "",
        ...request.flags.filter((f) => f.code !== "steering" && (!f.line_id || ids.has(f.line_id)))
          .map((f) => h("div", { class: "flag" }, h("p", {}, t(`flag_${f.code}`, f)))));

      const open = request.quote.questions;
      questions.hidden = locked || !open.some((q) => q.blocking && q.key !== "no_work");
      if (!questions.hidden) {
        const message = customerMessage(draft, open, state.company);
        questions.replaceChildren(
          h("h2", {}, t("questions")),
          h("ul", {}, open.map((q) => h("li", {}, h("strong", {}, q.text), q.blocking ? "" : h("small", {}, t("optional"))))),
          h("p", { class: "note" }, t("questions_lead")),
          h("pre", { lang: draft.lang }, message),
          h("button", { onclick: () => copy(message) }, t("copy")));
      }

      const sums = request.quote.totals;
      const sum = (cls, label, value) => h("div", { class: cls }, h("span", {}, label), h("output", {}, value));
      totals.replaceChildren(...(sums
        ? [sum("", t("net"), euro(sums.net)), ...sums.vat.map((v) => sum("", t("vat_row", { rate: v.rate, base: euro(v.base) }), euro(v.amount))), sum("gross", t("gross"), euro(sums.gross))]
        : [h("p", { class: "none" }, t("no_total_why"))]));
      drawBar();
    }

    async function copy(message) {
      try { await navigator.clipboard.writeText(message); say(t("copied")); } catch {
        getSelection().selectAllChildren(questions.querySelector("pre"));
      }
    }

    const check = h("input", { type: "checkbox", id: "vat_checked" });
    check.addEventListener("change", () => { draft.vat_checked = check.checked; save(); });
    const approve = h("button", {
      class: "primary", onclick: async () => {
        await queue; // anything typed just before is saved first
        approve.disabled = true;
        await attempt(() => api.approve(request.id), draw);
        drawBar();
      },
    }, t("approve"));
    const todo = h("ul", { class: "todo" });
    if (locked) {
      const download = h("button", {
        class: "primary", onclick: async () => {
          download.disabled = true;
          if (state.isStatic) say(t("making_pdf"));
          await attempt(() => api.downloadQuote(request), () => {});
          download.disabled = false;
        },
      }, t("download"));
      bar.append(
        h("p", { class: "done" }, t("approved_on", { number: request.approved.number, date: longDate(request.approved.date) })),
        h("div", { class: "buttons" }, download, h("button", { onclick: () => attempt(() => api.reopen(request.id), draw) }, t("reopen"))));
    } else {
      bar.append(todo, h("label", { class: "check", for: "vat_checked" }, check, h("span", {}, t("vat_checked"))), approve);
    }
    function drawBar() {
      if (locked) return;
      const kinds = [...new Set(request.quote.blockers.map((b) => b.split(":")[0]))];
      todo.replaceChildren(...kinds.map((k) => h("li", {}, t(`todo_${k}`))));
      check.checked = draft.vat_checked;
      approve.disabled = !request.quote.ready || !draft.vat_checked;
      approve.title = request.quote.ready && !draft.vat_checked ? t("todo_vat_unchecked") : "";
    }

    const allVat = locked ? "" : h("div", { class: "all-vat" }, h("span", {}, `${t("vat_all")}:`),
      ["9", "21"].map((rate) => h("button", { type: "button", onclick: () => { draft.lines.forEach((l) => (l.vat = rate)); draft.vat_checked = false; save(); patches.forEach((p) => p()); } }, `${rate}%`)));
    const help = h("details", { class: "vat-help" }, h("summary", {}, t("vat_help")),
      h("p", {}, t("vat_help_1")), h("p", {}, t("vat_help_2")), h("p", {}, t("vat_help_3")), allVat,
      h("a", { href: VAT_RULES, target: "_blank", rel: "noopener" }, t("vat_link")));

    const quote = h("section", { class: "sheet quote" }, h("h2", {}, t("quote")),
      h("div", { class: "fields" }, field("customer_name"), field("address"), field("contact"), field("timing")),
      lines, h("div", { class: "under" }, help, totals), bar);
    drawLines();
    refresh();
    return h("div", { class: "work" }, flags, facts, questions, quote);
  }

  root.append(...build());
  return root;
}

/** A stored number, in the notation of the chosen language. Anything unusual is left as typed. */
function shown(text) {
  return /^\d+([.,]\d{1,2})?$/.test(text) ? text.replace(/[.,]/, lang() === "nl" ? "," : ".") : text;
}
