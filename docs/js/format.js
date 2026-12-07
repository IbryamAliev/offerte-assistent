import { lang } from "./i18n.js";

const group = (digits, sep) => digits.replace(/\B(?=(\d{3})+$)/g, sep);

/** "2187.08" -> "€ 2.187,08" (Dutch) or "€2,187.08" (English) */
export function euro(amount) {
  const [whole, cents] = amount.split(".");
  return lang() === "nl" ? `€ ${group(whole, ".")},${cents}` : `€${group(whole, ",")}.${cents}`;
}

/** "48.50" -> "48,5" or "48.5": a number the way it is typed in a field. */
export function plain(amount, keepCents = false) {
  let [whole, cents] = amount.split(".");
  if (!keepCents) cents = cents.replace(/0+$/, "");
  return cents ? whole + (lang() === "nl" ? "," : ".") + cents : whole;
}

const UNITS = {
  nl: { m2: "m²", m1: "m¹", stuk: "stuks", uur: "uur", keer: "×" },
  en: { m2: "m²", m1: "m", stuk: "pcs", uur: "hours", keer: "×" },
};
export const unit = (u) => UNITS[lang()][u];
export const unitOptions = () => Object.entries({ ...UNITS[lang()], keer: lang() === "nl" ? "keer" : "times" });

export function ago(iso) {
  const minutes = Math.round((Date.now() - new Date(iso)) / 60000);
  const f = new Intl.RelativeTimeFormat(lang(), { numeric: "auto" });
  if (minutes < 60) return f.format(-minutes, "minute");
  if (minutes < 60 * 24) return f.format(-Math.round(minutes / 60), "hour");
  return f.format(-Math.round(minutes / 1440), "day");
}

export const longDate = (iso) =>
  new Date(iso + "T12:00:00").toLocaleDateString(lang() === "nl" ? "nl-NL" : "en-GB", { day: "numeric", month: "long", year: "numeric" });
