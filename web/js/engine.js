// The price engine, for the static demo. Same rules as app/engine.py; tests/vectors.json checks both.
// Money is whole cents in BigInt, so nothing is ever a floating point number.

const VAT_RATES = ["9", "21"];
export const UNIT_LABELS = { m2: "m²", m1: "m¹", stuk: "stuks", uur: "uur", keer: "keer" };

const QUESTIONS = {
  customer_name: { nl: "Op welke naam mogen wij de offerte zetten?", en: "What name should we put on the quote?" },
  timing: { nl: "Wanneer wilt u het werk laten uitvoeren?", en: "When would you like the work to be done?" },
  no_work: { nl: "Welk werk wilt u laten uitvoeren?", en: "What work would you like done?" },
  quantity: { nl: "Hoeveel {unit} is het voor: {name}?", en: "How many {unit} for: {name}?" },
};

/** "12,5" -> 1250n (hundredths). null when the text is not one clear number. */
export function parseDecimal(text) {
  if (text === null || text === undefined) return null;
  if (typeof text !== "string") throw new TypeError("amounts are strings, never floats");
  const s = text.replace(/[\s€]/g, "");
  if (!/^[0-9]+(?:[.,][0-9]+)*$/.test(s)) return null;
  const seps = s.match(/[.,]/g) || [];
  const grouped = /^[0-9]{1,3}(?:[.,][0-9]{3})+$/;
  let whole = s;
  let frac = "";
  if (new Set(seps).size === 2) {
    const last = seps[seps.length - 1];
    if (seps.filter((c) => c === last).length !== 1) return null;
    [whole, frac] = s.split(last);
    if (!grouped.test(whole)) return null;
  } else if (seps.length > 1) {
    if (!grouped.test(s)) return null;
  } else if (seps.length === 1) {
    [whole, frac] = s.split(seps[0]);
  }
  whole = whole.replace(/[.,]/g, "");
  if (frac.length > 2 || whole.length > 9) return null;
  return BigInt(whole + frac.padEnd(2, "0"));
}

/** 218708n -> "2187.08" */
export function toText(cents) {
  const s = cents.toString().padStart(3, "0");
  return `${s.slice(0, -2)}.${s.slice(-2)}`;
}

const roundHalfUp = (n) => (n + 50n) / 100n;

function quantityQuestion(line, service, lang) {
  const unit = UNIT_LABELS[service.unit] || "";
  let text = service["question_" + lang] ||
    QUESTIONS.quantity[lang].replace("{unit}", () => unit).replace("{name}", () => service["name_" + lang] || line.label || "?");
  const room = (line.room || "").trim();
  if (room) text = `${text.replace(/\?+$/, "")} (${room})?`;
  return text;
}

export function compute(draft, services) {
  const lang = draft.lang === "en" ? "en" : "nl";
  const lines = [];
  const blockers = [];
  const questions = [];
  const groups = {};
  let hasWork = false;

  for (const raw of draft.lines) {
    const service = services.find((s) => s.id === raw.service_id) || null;
    const typed = (raw.unit_price || "").trim();
    const price = typed ? parseDecimal(typed) : service ? parseDecimal(service.price) : null;
    let qty = parseDecimal(raw.qty);
    if (qty === 0n) qty = null;
    const vat = raw.vat || (service ? service.vat : null);
    if (!(service && service.always)) hasWork = true;

    const issues = [];
    if (!service && !typed) issues.push("not_in_list");
    else if (price === null) issues.push("price");
    if (qty === null) {
      issues.push("quantity");
      if (service) questions.push({ key: "quantity", text: quantityQuestion(raw, service, lang), blocking: true });
    }
    if (!VAT_RATES.includes(vat)) issues.push("vat");
    blockers.push(...issues.map((i) => `${i}:${raw.id}`));

    const amount = qty !== null && price !== null ? roundHalfUp(qty * price) : null;
    if (amount !== null && vat) groups[vat] = (groups[vat] || 0n) + amount;
    lines.push({
      id: raw.id,
      name_nl: service ? service.name_nl : raw.label || "",
      name_en: service ? service.name_en : raw.label || "",
      room: raw.room || "",
      unit: service ? service.unit : raw.unit || "m2",
      qty: qty === null ? null : toText(qty),
      unit_price: price === null ? null : toText(price),
      price_source: typed ? "typed" : service ? "list" : null,
      vat: VAT_RATES.includes(vat) ? vat : null,
      amount: amount === null ? null : toText(amount),
      issues,
    });
  }

  if (!hasWork) {
    blockers.push("no_work");
    questions.push({ key: "no_work", text: QUESTIONS.no_work[lang], blocking: true });
  }

  let totals = null;
  if (!blockers.length) {
    let net = 0n;
    let gross = 0n;
    const vat = [];
    for (const rate of VAT_RATES) {
      if (groups[rate] === undefined) continue;
      const amount = roundHalfUp(groups[rate] * BigInt(rate));
      vat.push({ rate, base: toText(groups[rate]), amount: toText(amount) });
      net += groups[rate];
      gross += groups[rate] + amount;
    }
    totals = { net: toText(net), vat, gross: toText(gross) };
  }

  // These do not change the price, so they come after the totals.
  if (!(draft.customer_name || "").trim()) {
    blockers.push("customer_name");
    questions.push({ key: "customer_name", text: QUESTIONS.customer_name[lang], blocking: true });
  }
  if (!(draft.timing || "").trim()) questions.push({ key: "timing", text: QUESTIONS.timing[lang], blocking: false });

  return { lines, totals, blockers, questions, ready: !blockers.length };
}
