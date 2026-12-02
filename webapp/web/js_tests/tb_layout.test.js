// The timeline builder's layout (ADR-0075). Run: cd webapp && node --test web/js_tests
"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { layout } = require("../static/tb_layout.js");

const Y = year => year * 12;
const card = (children = []) => ({ children });

// Main and Alex; Alex has a salary (with a bonus) and a retirement; main has a house
// bought before the horizon, a car, and the house a property tax.
function model() {
  return {
    start: Y(2027), end: Y(2040) + 11,
    timelines: [
      { id: "main", kind: "main", parent: null, card: "scenario" },
      { id: "alex", kind: "person", parent: null, card: "alex" },
      { id: "house", kind: "item", parent: "main", first: Y(2020), last: Y(2040) + 11,
        before: true, card: "house" },
      { id: "tax", kind: "item", parent: "house", first: Y(2020), last: Y(2040) + 11,
        before: true, card: "tax" },
      { id: "car", kind: "item", parent: "main", first: Y(2030), last: Y(2034), before: false,
        card: "car" },
      { id: "pay", kind: "item", parent: "alex", first: Y(2027), last: Y(2035) - 1,
        before: false, card: "pay" },
      { id: "bonus", kind: "item", parent: "pay", first: Y(2028), last: Y(2035) - 1,
        before: false, card: "bonus" },
    ],
    nodes: [{ id: "ret", parent: "alex", month: Y(2035), before: false }],
    cards: { scenario: card(["house", "car"]), alex: card(["pay", "ret"]),
             house: card(["tax"]), tax: card(), car: card(), pay: card(["bonus"]),
             bonus: card(), ret: card() },
  };
}

const entries = out => out.rows.filter(r => r.kind === "entry").map(r => r.id);

test("collapsed cards hide their children; heads are open", () => {
  const out = layout(model(), {});
  assert.deepStrictEqual(entries(out), ["house", "pay", "car", "ret"]);
  const opened = layout(model(), { house: true, pay: true });
  assert.deepStrictEqual(entries(opened), ["house", "tax", "pay", "bonus", "car", "ret"]);
  assert.deepStrictEqual(entries(layout(model(), { alex: false })), ["house", "car"]);
});

test("before band first, then time order with 5-year marks", () => {
  const out = layout(model(), { house: true, pay: true });
  const kinds = out.rows.map(r => r.kind === "entry" ? r.id : r.label);
  assert.deepStrictEqual(kinds, ["before 2027-01", "house", "tax", "2027", "pay", "bonus",
                                 "2030", "car", "2035", "ret", "2040", "2040-12 (end)"]);
  // Rows never overlap: each starts where the previous one ends.
  for (let i = 1; i < out.rows.length; i++)
    assert.strictEqual(out.rows[i].y, out.rows[i - 1].y + out.rows[i - 1].h);
});

test("branches sit right of their parent, in their group, without overlapping", () => {
  const out = layout(model(), { house: true, pay: true });
  const lane = id => out.lanes.find(l => l.id === id);
  const head = id => out.heads.find(h => h.id === id);
  assert.ok(lane("house").x > lane("main").x);
  assert.ok(lane("tax").x > lane("house").x);
  assert.ok(lane("bonus").x > lane("pay").x && lane("pay").x > lane("alex").x);
  // The car overlaps the house in time, so it takes another column.
  assert.notStrictEqual(lane("car").x, lane("house").x);
  // Groups do not overlap: main's columns end before Alex's start.
  const mainLanes = out.lanes.filter(l => ["main", "house", "tax", "car"].includes(l.id));
  assert.ok(Math.max(...mainLanes.map(l => l.x)) < head("alex").x);
  // Cards are right of every line.
  assert.ok(out.cards.every(c => c.x > Math.max(...out.lanes.map(l => l.x))));
});

test("a branch that ends merges back where its end month begins", () => {
  const out = layout(model(), {});
  const car = out.lanes.find(l => l.id === "car");
  assert.ok(car.merge);
  assert.strictEqual(car.y2, out.yMonth(Y(2034) + 1));
  const house = out.lanes.find(l => l.id === "house");
  assert.ok(house.open && !house.merge);
});

test("a node sits on its parent's line", () => {
  const out = layout(model(), {});
  const ret = out.points.find(p => p.id === "ret");
  assert.strictEqual(ret.x, out.lanes.find(l => l.id === "alex").x);
  assert.strictEqual(ret.kind, "node");
});

test("in one month, an event comes before what it starts", () => {
  const m = model();
  // A pension starting the month Alex retires (e.g. set by a trigger).
  m.timelines.push({ id: "pension", kind: "item", parent: "alex", first: Y(2035),
                     last: Y(2040) + 11, before: false, card: "pension" });
  m.cards.pension = card();
  m.cards.alex.children.splice(1, 0, "pension");      // before ret in tree order
  const order = entries(layout(m, {}));
  assert.ok(order.indexOf("ret") < order.indexOf("pension"), order.join(","));
  // The salary that ends at retirement merges back before the retirement row (here at
  // the 2035 mark, where that month begins), not after it.
  const out = layout(m, {});
  const ret = out.rows.find(r => r.id === "ret");
  const pay = out.lanes.find(l => l.id === "pay");
  assert.strictEqual(pay.y2, out.yMonth(Y(2035)));
  assert.ok(pay.y2 <= ret.y);
});

test("a one-off on a line that starts the same month comes after the line", () => {
  const m = model();
  m.nodes.push({ id: "closing", parent: "car", month: Y(2030), before: false });
  m.cards.closing = card();
  m.cards.car.children.push("closing");
  const order = entries(layout(m, { car: true }));
  assert.ok(order.indexOf("car") < order.indexOf("closing"), order.join(","));
});

test("hideOff: a switched-off item keeps its card but has no line, node or column", () => {
  const m = model();
  m.cards.car.off = true;
  const shown = layout(m, {});
  const hid = layout(m, {}, { hideOff: true });
  assert.deepStrictEqual(entries(hid), entries(shown));            // same rows and cards
  assert.ok(shown.lanes.some(l => l.id === "car"));
  assert.ok(!hid.lanes.some(l => l.id === "car"));
  assert.ok(!hid.points.some(p => p.id === "car"));
  assert.ok(hid.cards.some(c => c.id === "car"));
  // Its column is free: main's group is no wider than without the car.
  const width = out => out.heads.find(h => h.id === "main").w;
  assert.ok(width(hid) <= width(shown));
});

test("a line runs on past one-offs drawn on it after its last month", () => {
  const m = model();
  // The car's sale and a selling cost, the month after its last month.
  m.nodes.push({ id: "sold", parent: "car", month: Y(2034) + 1, before: false },
               { id: "fee", parent: "car", month: Y(2034) + 1, before: false });
  m.cards.sold = card(); m.cards.fee = card();
  m.cards.car.children.push("sold", "fee");
  const out = layout(m, { car: true });
  const car = out.lanes.find(l => l.id === "car");
  const fee = out.rows.find(r => r.id === "fee");
  assert.ok(car.merge);
  assert.ok(car.y2 >= fee.y + fee.h, `${car.y2} < ${fee.y + fee.h}`);
  // Collapsed, the one-offs are hidden and the line merges where its end month begins.
  assert.strictEqual(layout(m, {}).lanes.find(l => l.id === "car").y2, layout(m, {}).yMonth(Y(2034) + 1));
});

test("cards carry their depth under the main or a person's timeline", () => {
  const out = layout(model(), { house: true, pay: true });
  const depth = id => out.cards.find(c => c.id === id).depth;
  assert.deepStrictEqual(["house", "tax", "pay", "bonus", "ret"].map(depth), [0, 1, 0, 1, 0]);
});
