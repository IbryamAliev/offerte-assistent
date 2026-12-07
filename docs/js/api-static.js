// Stands in for the server in the static demo. Same answers as app/main.py, kept in memory until you reload.

import data from "./data.js";
import { compute, parseDecimal, toText } from "./engine.js";

class ApiError extends Error {
  constructor(status, detail) {
    super(`${status}`);
    this.status = status;
    this.detail = detail;
  }
}

let services, requests, numbers;
function start() {
  services = structuredClone(data.services);
  numbers = 0;
  requests = structuredClone(data.requests).map((r) => ({
    ...r, created_at: new Date(Date.now() - r.hours_ago * 3600e3).toISOString(),
    content: r.read ? structuredClone(r.prepared) : null, read_by: r.read ? "demo" : null, approved: null, number: null,
  }));
}
start();

function find(id) {
  const record = requests.find((r) => r.id === Number(id));
  if (!record) throw new ApiError(404);
  return record;
}
function findOpen(id) {
  const record = find(id);
  if (record.approved) throw new ApiError(409, "approved");
  return record;
}
function quoteOf(r) {
  if (r.approved) return { lines: r.approved.lines, totals: r.approved.totals, blockers: [], questions: [], ready: true };
  return r.content ? compute(r.content.draft, services) : null;
}
function statusOf(r, quote) {
  if (r.approved) return "approved";
  if (!r.content) return "new";
  return quote.ready ? "review" : "missing";
}
function view(r) {
  const quote = quoteOf(r);
  const { id, created_at, channel, text, read_by, approved } = r;
  return structuredClone({
    id, created_at, channel, text, read_by, approved, read_error: null, has_file: Boolean(r.file),
    ...(r.content || { facts: [], flags: [], draft: null }), quote, status: statusOf(r, quote),
  });
}
const day = (date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;

export const api = {
  state: async () => ({ mode: "demo", model: null, company: data.company }),
  reset: async () => start(),
  list: async () => requests.map((r) => {
    const quote = quoteOf(r);
    return {
      id: r.id, created_at: r.created_at, channel: r.channel, status: statusOf(r, quote),
      customer: r.content?.draft.customer_name || "", excerpt: r.text.split(/\s+/).join(" ").slice(0, 160),
      total: quote?.totals?.gross ?? null, flagged: Boolean(r.content?.flags.some((f) => f.code === "steering")),
    };
  }).sort((a, b) => b.created_at.localeCompare(a.created_at)),
  get: async (id) => view(find(id)),
  read: async (id) => {
    const r = findOpen(id);
    r.content = structuredClone(r.prepared);
    r.read_by = "demo";
    return view(r);
  },
  manual: async (id) => {
    const r = findOpen(id);
    const lines = services.filter((s) => s.always).map((s, i) => ({ id: `a${i + 1}`, origin: "always", service_id: s.id, label: "", room: "", unit: s.unit, qty: "1", unit_price: "", vat: "" }));
    r.content = { facts: [], flags: [], draft: { lang: "nl", customer_name: "", address: "", contact: "", timing: "", vat_checked: false, lines } };
    r.read_by = "hand";
    return view(r);
  },
  saveDraft: async (id, draft) => {
    const r = findOpen(id);
    r.content.draft = structuredClone(draft);
    return view(r);
  },
  approve: async (id) => {
    const r = findOpen(id);
    const { draft } = r.content;
    const quote = compute(draft, services);
    const blockers = [...quote.blockers, ...(draft.vat_checked ? [] : ["vat_unchecked"])];
    if (blockers.length) throw new ApiError(409, blockers);
    const today = new Date();
    const until = new Date(today.getFullYear(), today.getMonth(), today.getDate() + 30);
    r.number ||= `${today.getFullYear()}-${String(++numbers).padStart(3, "0")}`;
    const { customer_name, address, contact, timing } = draft;
    r.approved = { number: r.number, date: day(today), valid_until: day(until), company: data.company, customer_name, address, contact, timing, lines: quote.lines, totals: quote.totals };
    return view(r);
  },
  reopen: async (id) => {
    const r = find(id);
    r.approved = null;
    r.content.draft.vat_checked = false;
    return view(r);
  },
  prices: async () => structuredClone(services),
  savePrices: async (list) => {
    const saved = list.map((s, i) => {
      const price = parseDecimal(s.price);
      if (price === null || !s.name_nl.trim() || !s.vat) throw new ApiError(422, "bad");
      return { ...s, id: s.id || `s_${Date.now()}_${i}`, name_en: s.name_en.trim() || s.name_nl, price: toText(price) };
    });
    services = saved;
    return structuredClone(saved);
  },
  originalUrl: (request) => `files/${find(request.id).file}`,
  async downloadQuote(request) {
    const { quotePdf } = await import("./quote-pdf.js");
    (await quotePdf(request.approved)).save(`offerte-${request.approved.number}.pdf`);
  },
};
