// The timeline builder page's pure helpers (ADR-0075). Run: cd webapp && node --test web/js_tests
"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { figure, withTriggers, money } = require("../static/tb_page.js");

const card = (estimate, extra) => Object.assign({ children: [], total: null, estimate }, extra);

test("money: whole dollars with a sign", () => {
  assert.strictEqual(money("6100.00"), "+6,100");
  assert.strictEqual(money("-220.4"), "-220");
  assert.strictEqual(money("0"), "0");
});

test("figure: Σ the total while collapsed, else the own estimate", () => {
  const house = card({ monthly: "-400" }, { children: ["mtg"], total: "-3100" });
  assert.strictEqual(figure(house, true).text, "Σ -3,100/mo");
  assert.strictEqual(figure(house, false).text, "-400/mo");
  assert.strictEqual(figure(card({ monthly: null, oneOff: "-1500" }), false).text, "one-off -1,500");
  assert.strictEqual(figure(card({ monthly: null, oneOff: null, later: { at: "2032-09", monthly: "1600" } }), false).text,
                     "from 2032-09: +1,600/mo");
  // "from" / "until" notes repeat the dates on the card: left out.
  assert.strictEqual(figure(card({ monthly: null, oneOff: null, note: "until 2024-05" }), false).text, "");
});

test("withTriggers: ⚡ on the dates a trigger sets", () => {
  const dates = "2026-08 → 2032-08";
  assert.strictEqual(withTriggers({ dates, ends_by: "Ends at retirement" }), "2026-08 → ⚡2032-08");
  assert.strictEqual(withTriggers({ dates, starts_by: "At retirement" }), "⚡2026-08 → 2032-08");
  assert.strictEqual(withTriggers({ dates: "2032-09", starts_by: "x" }), "⚡2032-09");
});
