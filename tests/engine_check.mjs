// Runs tests/vectors.json against the browser copy of the price engine. Called by test_web.py.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { compute, parseDecimal, toText } from "../web/js/engine.js";

const v = JSON.parse(readFileSync(new URL("./vectors.json", import.meta.url), "utf8"));
for (const [text, expected] of v.parse_decimal) {
  const n = parseDecimal(text);
  assert.equal(n === null ? null : toText(n), expected, `parse ${JSON.stringify(text)}`);
}
for (const c of v.compute) {
  const r = compute(c.draft, v.services);
  assert.deepEqual(r.lines.map((l) => l.amount), c.amounts, c.name);
  assert.deepEqual(r.totals, c.totals, c.name);
  assert.deepEqual(r.blockers, c.blockers, c.name);
  assert.deepEqual(r.questions.map((q) => q.text), c.questions, c.name);
  assert.equal(r.ready, c.ready, c.name);
}
assert.throws(() => parseDecimal(22.5), TypeError);
console.log(`${v.parse_decimal.length + v.compute.length} checks passed`);
