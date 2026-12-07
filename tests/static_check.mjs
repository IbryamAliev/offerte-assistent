// Walks through the six examples in the built static demo. Called by test_static.py with the folder to check.
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";

const { api } = await import(pathToFileURL(`${process.argv[2]}/js/api-static.js`));
const refused = (job, detail) => assert.rejects(job, (e) => { assert.deepEqual(e.detail, detail); return true; });

assert.equal((await api.state()).mode, "demo");
const status = Object.fromEntries((await api.list()).map((r) => [r.id, [r.status, r.total]]));
assert.deepEqual(status, {
  1: ["review", "2187.08"], 2: ["new", null], 3: ["missing", null], 4: ["missing", null], 5: ["review", "1049.07"], 6: ["review", "1155.55"],
});
assert.equal((await api.list())[0].id, 2, "newest first");

// the PDF example
assert.equal((await api.read(2)).quote.totals.gross, "4478.51");

// nothing can be approved too early
await refused(() => api.approve(1), ["vat_unchecked"]);
await refused(() => api.approve(3), ["quantity:r2", "vat_unchecked"]);

// answering the question gives a price
const r3 = await api.get(3);
r3.draft.lines[1].qty = "18";
assert.equal((await api.saveDraft(3, r3.draft)).quote.totals.net, "1406.00");

// approving locks the quote
const r1 = await api.get(1);
const done = await (await api.saveDraft(1, { ...r1.draft, vat_checked: true }), api.approve(1));
assert.equal(done.status, "approved");
assert.match(done.approved.number, /^\d{4}-001$/);
await refused(() => api.saveDraft(1, r1.draft), "approved");

// a new price moves open quotes only
const prices = await api.prices();
prices[0].price = "30";
assert.equal((await api.savePrices(prices))[0].price, "30.00");
assert.equal((await api.get(1)).quote.totals.gross, "2187.08");
assert.equal((await api.get(6)).quote.totals.net, "1275.00");
prices[0].price = "abc";
await refused(() => api.savePrices(prices), "bad");

// reopening keeps the number and asks for the VAT check again
assert.equal((await api.reopen(1)).draft.vat_checked, false);
await api.saveDraft(1, { ...(await api.get(1)).draft, vat_checked: true });
assert.equal((await api.approve(1)).approved.number, done.approved.number);

// the attack only raised a flag
assert.equal((await api.get(6)).flags.filter((f) => f.code === "steering").length, 2);
await refused(() => api.get(99), undefined);

await api.reset();
assert.equal((await api.get(1)).status, "review");
console.log("static demo ok");
