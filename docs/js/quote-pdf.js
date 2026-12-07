// The quote as a PDF, made in the browser. Same layout as app/pdf_out.py, which the full version uses.

const INK = "#17211D", GREY = "#5C6963", LINE = "#CBD2CE", GREEN = "#16402F";
const MONTHS = "januari februari maart april mei juni juli augustus september oktober november december".split(" ");
const UNITS = { m2: "m²", m1: "m¹", stuk: "stuks", uur: "uur", keer: "×" };
const W = 210, M = 20, RIGHT = W - M, BOTTOM = 278;

const group = (digits) => digits.replace(/\B(?=(\d{3})+$)/g, ".");
const euro = (a) => `€ ${group(a.split(".")[0])},${a.split(".")[1]}`;
const quantity = (a) => {
  const [whole, frac] = a.split(".");
  const f = frac.replace(/0+$/, "");
  return group(whole) + (f ? `,${f}` : "");
};
const unitOf = (l) => (l.unit === "stuk" && l.qty === "1.00" ? "stuk" : UNITS[l.unit]);
const longDate = (iso) => { const [y, m, d] = iso.split("-").map(Number); return `${d} ${MONTHS[m - 1]} ${y}`; };
const at = (path) => new URL(`../${path}`, import.meta.url).href;

let ready;
const load = () => (ready ||= (async () => {
  await new Promise((ok, fail) => {
    const s = document.createElement("script");
    Object.assign(s, { src: at("vendor/jspdf.umd.min.js"), onload: ok, onerror: fail });
    document.head.append(s);
  });
  return Promise.all(["sofia-sans-400", "sofia-sans-700", "sofia-sans-condensed-800"].map(async (name) => {
    const bytes = new Uint8Array(await (await fetch(at(`pdf-fonts/${name}.ttf`))).arrayBuffer());
    let text = "";
    for (const b of bytes) text += String.fromCharCode(b);
    return btoa(text);
  }));
})());

export async function quotePdf(q) {
  const [regular, bold, head] = await load();
  const doc = new window.jspdf.jsPDF({ unit: "mm", format: "a4", compress: true });
  for (const [file, font, style, b64] of [["r.ttf", "Sofia", "normal", regular], ["b.ttf", "Sofia", "bold", bold], ["h.ttf", "Head", "normal", head]]) {
    doc.addFileToVFS(file, b64);
    doc.addFont(file, font, style);
  }
  doc.setProperties({ title: `Offerte ${q.number}`, author: q.company.name });

  const text = (s, x, y, { size = 9.5, font = "Sofia", style = "normal", color = INK, right = false } = {}) =>
    doc.setFont(font, style).setFontSize(size).setTextColor(color).text(s, x, y, { align: right ? "right" : "left" });
  const rule = (y, color, width, x1 = M, x2 = RIGHT) => doc.setDrawColor(color).setLineWidth(width).line(x1, y, x2, y);
  const wrap = (s, width, size = 9.5, style = "normal") => doc.setFont("Sofia", style).setFontSize(size).splitTextToSize(s, width);

  const letterhead = () => {
    const c = q.company;
    doc.setFillColor(GREEN).rect(0, 0, W, 27, "F");
    text(c.name, M, 15.8, { size: 21, font: "Head", color: "#FFFFFF" });
    text(`${c.street}, ${c.city}`, RIGHT, 12.6, { size: 8.5, color: "#FFFFFF", right: true });
    text(`${c.phone}  ·  ${c.email}`, RIGHT, 17, { size: 8.5, color: "#FFFFFF", right: true });
    text(`KvK ${c.kvk}  ·  Btw ${c.btw}  ·  Voorbeeld: bedrijf, klant en prijzen zijn verzonnen.`, M, 286, { size: 7.5, color: GREY });
    text(`Offerte ${q.number}  ·  pagina ${doc.getNumberOfPages()}`, RIGHT, 286, { size: 7.5, color: GREY, right: true });
  };
  let y;
  const newPage = () => { doc.addPage(); letterhead(); y = 40; };

  letterhead();
  text("Offerte", M, 48, { size: 32, font: "Head", color: GREEN });
  [["Offertenummer", q.number], ["Datum", longDate(q.date)], ["Geldig tot en met", longDate(q.valid_until)]].forEach(([k, v], i) => {
    text(k, 118, 59.5 + i * 5.6, { size: 8.5, color: GREY });
    text(v, RIGHT, 59.5 + i * 5.6, { right: true });
  });
  y = 59.5;
  for (const [s, style] of [[q.customer_name, "bold"], [q.address, "normal"], [q.contact, "normal"]]) {
    if (!s) continue;
    for (const row of wrap(s, 88, 9.5, style)) { text(row, M, y, { style }); y += 4.9; }
  }
  y = Math.max(y, 72) + 10;
  for (const row of wrap(`Beste ${q.customer_name},`, RIGHT - M)) { text(row, M, y); y += 4.9; }
  y += 1.5;
  text("Bedankt voor uw aanvraag. Graag doen wij u hieronder een prijsopgave voor het gevraagde werk.", M, y);
  y += 12.5;

  const cols = [110, 138, 156, RIGHT]; // right edges: quantity, price, VAT, amount
  const heads = () => {
    text("Omschrijving", M, y, { size: 8.5, style: "bold", color: GREY });
    ["Aantal", "Prijs", "Btw", "Bedrag"].forEach((s, i) => text(s, cols[i], y, { size: 8.5, style: "bold", color: GREY, right: true }));
    y += 2.6;
    rule(y, INK, 0.42);
  };
  heads();
  for (const line of q.lines) {
    const rows = wrap(line.name_nl + (line.room ? ` (${line.room})` : ""), 66);
    if (y + 4 + rows.length * 4.9 > BOTTOM) { newPage(); heads(); }
    const top = y + 5.4;
    rows.forEach((row, i) => text(row, M, top + i * 4.9));
    [`${quantity(line.qty)} ${unitOf(line)}`, euro(line.unit_price), `${line.vat}%`, euro(line.amount)].forEach((s, i) => text(s, cols[i], top, { right: true }));
    y = top + (rows.length - 1) * 4.9 + 2.9;
    rule(y, LINE, 0.18);
  }

  if (y + 92 > BOTTOM) newPage();
  y += 8.5;
  if (q.timing) {
    text("Gewenste uitvoering", M, y, { size: 8.5, style: "bold", color: GREY });
    wrap(q.timing, 76).forEach((row, i) => text(row, M, y + 4.6 + i * 4.9));
  }
  const sums = [["Totaal exclusief btw", q.totals.net], ...q.totals.vat.map((v) => [`Btw ${v.rate}% over ${euro(v.base)}`, v.amount])];
  for (const [k, v] of sums) {
    text(k, 105, y);
    text(euro(v), RIGHT - 3, y, { right: true });
    y += 7;
  }
  doc.setFillColor(GREEN).rect(102, y - 3.4, RIGHT - 102, 11.4, "F");
  text("Totaal inclusief btw", 105, y + 3.6, { size: 11, style: "bold", color: "#FFFFFF" });
  text(euro(q.totals.gross), RIGHT - 3, y + 3.8, { size: 13, style: "bold", color: "#FFFFFF", right: true });
  y += 20;
  text("De hoeveelheden komen uit uw aanvraag. Wijken ze af na het inmeten, dan passen wij de offerte in overleg aan.", M, y, { size: 8.5, color: GREY });
  text(`Deze offerte is geldig tot en met ${longDate(q.valid_until)}.`, M, y + 4.4, { size: 8.5, color: GREY });
  y += 15.5;
  text("Voor akkoord", M, y, { style: "bold" });
  y += 3;
  doc.setDrawColor(LINE).setLineWidth(0.18);
  ["Naam", "Datum", "Handtekening"].forEach((s, i) => {
    const x = M + i * ((RIGHT - M) / 3);
    doc.rect(x, y, (RIGHT - M) / 3, 17);
    text(s, x + 2.5, y + 4.4, { size: 8.5, color: GREY });
  });
  return doc;
}
