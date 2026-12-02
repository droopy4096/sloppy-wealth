// Layout of the builder on the timeline (ADR-0075): a pure function from the API's model
// (timeline_builder.py) and the cards that are expanded to positions; tb_page.js draws
// them. Tested with `node --test web/js_tests` (decision 10).
//
// - Time runs down (decision 1): an "entry" row for each start of an item that lasts
//   and each one-off node that is shown, in order of month; a mark row every 5 years
//   (and the horizon's first year); nothing else, so empty years shrink to their mark.
// - Items that start before the horizon or have no date in it sit in a band at the top
//   (decision 8).
// - Columns: the main timeline, then each person's, each followed by the branches that
//   belong to it (decision 2). A branch takes the first free column to the right of its
//   parent's, free meaning no other branch there overlaps it in time; so lines never
//   cross one another's columns, and every card has its own row (no overlaps).
// - A card's children are shown only while it is expanded (decision 5); the main and
//   person timelines are expanded unless collapsed.
(function (root) {
  "use strict";

  // cardW / cardMin: the widest and narrowest a card is drawn (tb_page.js fits it between).
  const DEFAULTS = { rowH: 50, markH: 22, headH: 58, colW: 20, groupMin: 156, gap: 24,
                     cardW: 650, cardMin: 430, bottomPad: 24 };

  function label(month) {
    return `${Math.floor(month / 12)}-${String((month % 12) + 1).padStart(2, "0")}`;
  }

  function layout(model, expanded, options) {
    const C = Object.assign({}, DEFAULTS, options || {});
    // options.hideOff: switched-off items keep their card (and its row) but get no
    // line, node or column (owner's request; a page toggle shows them again).
    const hidden = id => !!C.hideOff && !!(model.cards[id] || {}).off;
    const open = expanded || {};
    const lines = new Map(model.timelines.map(t => [t.id, t]));
    const nodes = new Map(model.nodes.map(n => [n.id, n]));
    const tops = model.timelines.filter(t => t.kind !== "item");
    const parentOf = id => (lines.get(id) || nodes.get(id) || {}).parent || null;
    const isOpen = id => {
      const t = lines.get(id);
      const top = t && t.kind !== "item";
      return id in open ? !!open[id] : top;
    };
    // Shown: every ancestor is expanded.
    const shown = id => {
      for (let p = parentOf(id); p; p = parentOf(p)) if (!isOpen(p)) return false;
      return true;
    };
    // Tree order: depth first from main and each person, children in their card's order.
    const seq = new Map();
    const walk = id => {
      seq.set(id, seq.size);
      const card = model.cards[(lines.get(id) || {}).card || id];
      for (const child of (card && card.children) || []) if (!seq.has(child)) walk(child);
    };
    tops.forEach(t => walk(t.id));
    // The timeline a node or branch is drawn from: its nearest ancestor that is a line.
    const lineOf = id => {
      let p = parentOf(id);
      while (p && !lines.has(p)) p = parentOf(p);
      return p;
    };
    const topOf = id => {
      let t = id;
      while (parentOf(t)) t = parentOf(t);
      return t;
    };
    // How many items a card sits under (0 right under the main or a person's timeline).
    const depth = id => {
      let n = -1;
      for (let p = id; parentOf(p); p = parentOf(p)) n++;
      return Math.max(n, 0);
    };

    const entries = [];
    for (const t of model.timelines) {
      if (t.kind === "item" && shown(t.id))
        entries.push({ id: t.id, kind: "line", month: t.first, before: t.before });
    }
    for (const n of model.nodes) {
      if (shown(n.id)) entries.push({ id: n.id, kind: "node", month: n.month, before: n.before });
    }
    const key = e => seq.has(e.id) ? seq.get(e.id) : 1e9;
    const early = entries.filter(e => e.before).sort((a, b) => key(a) - key(b));
    // Within a month, one-off events (a retirement, a sale) come first, so what they
    // start or end that month is drawn after them; then the starts of lines; then
    // one-offs on a line that starts that same month (e.g. a cost at a purchase).
    const rank = e => {
      if (e.kind === "line") return 1;
      const host = lines.get(lineOf(e.id));
      return host && host.kind === "item" && host.first !== undefined && host.first >= e.month ? 2 : 0;
    };
    const later = entries.filter(e => !e.before)
      .sort((a, b) => (a.month - b.month) || (rank(a) - rank(b)) || (key(a) - key(b)));

    // Rows.
    const rows = [];
    let y = C.headH;
    const push = row => { rows.push(Object.assign(row, { y })); y += row.h; };
    if (early.length) {
      push({ kind: "band", h: C.markH, label: `before ${label(model.start)}` });
      early.forEach(e => push({ kind: "entry", h: C.rowH, id: e.id, entry: e }));
    }
    const firstYear = Math.floor(model.start / 12), lastYear = Math.floor(model.end / 12);
    const marks = [firstYear];
    for (let year = Math.ceil((firstYear + 1) / 5) * 5; year <= lastYear; year += 5) marks.push(year);
    let m = 0;
    for (const e of later) {
      while (m < marks.length && Math.max(marks[m] * 12, model.start) <= e.month) {
        push({ kind: "mark", h: C.markH, month: Math.max(marks[m] * 12, model.start),
               label: String(marks[m]) });
        m++;
      }
      push({ kind: "entry", h: C.rowH, id: e.id, month: e.month, entry: e });
    }
    for (; m < marks.length; m++)
      push({ kind: "mark", h: C.markH, month: Math.max(marks[m] * 12, model.start),
             label: String(marks[m]) });
    const bottom = y;
    push({ kind: "end", h: C.markH, month: model.end + 1, label: `${label(model.end)} (end)` });

    const center = r => r.y + r.h / 2;
    // The y where a month begins: the first dated row at or after it.
    const yMonth = month => {
      const r = rows.find(r => r.kind !== "band" && r.month !== undefined && r.month >= month);
      return r ? r.y : bottom;
    };

    // Columns.
    const slots = new Map();               // line id -> column within its group
    const busy = new Map();                // group id -> [[y1, y2], ...] per column
    const ends = new Map();                // line id -> [y1, y2]
    const ordered = rows.filter(r => r.kind === "entry" && r.entry.kind === "line");
    for (const t of tops) { slots.set(t.id, 0); busy.set(t.id, [[[-Infinity, Infinity]]]); }
    // A line runs on past the last one-off drawn on it (e.g. a house's sale and selling
    // costs, the month after its last month) and merges back only below it (owner's
    // report: they were left hanging after the line had merged).
    const tail = new Map();
    for (const r of rows) {
      if (r.kind !== "entry" || r.entry.kind !== "node" || hidden(r.id)) continue;
      const host = lineOf(r.id);
      if (host) tail.set(host, Math.max(tail.get(host) || 0, r.y + r.h));
    }
    for (const r of ordered) {
      if (hidden(r.id)) continue;
      const t = lines.get(r.id);
      const group = topOf(t.id);
      const parent = lineOf(t.id) || group;
      const y1 = r.y;
      const y2 = t.last >= model.end ? bottom : Math.max(yMonth(t.last + 1), tail.get(t.id) || 0);
      ends.set(t.id, [center(r), Math.max(y2, center(r) + C.rowH / 2)]);
      const columns = busy.get(group);
      let s = (slots.get(parent) || 0) + 1;
      const free = col => (columns[col] || []).every(([a, b]) => y2 <= a || y1 >= b);
      while (!free(s)) s++;
      (columns[s] = columns[s] || []).push([y1, y2 + 1]);
      slots.set(t.id, s);
    }
    const heads = [];
    let x = 0;
    for (const t of tops) {
      const width = Math.max(busy.get(t.id).length * C.colW, C.groupMin);
      heads.push({ id: t.id, card: t.card, x, w: width, open: isOpen(t.id) });
      x += width + C.gap;
    }
    const groupX = new Map(heads.map(h => [h.id, h.x]));
    const xOf = id => groupX.get(topOf(id)) + C.colW / 2 + slots.get(id) * C.colW;
    const cardsX = x;

    const lanes = tops.map(t => ({ id: t.id, x: xOf(t.id), y1: C.headH, y2: bottom,
                                   top: true, off: !!t.off }));
    const points = [], cards = [];
    for (const r of rows) {
      if (r.kind !== "entry") continue;
      const e = r.entry;
      cards.push({ id: e.id, x: cardsX, y: r.y, h: r.h, depth: depth(e.id),
                   hasChildren: !!((model.cards[e.id] || {}).children || []).length,
                   open: isOpen(e.id) });
      if (hidden(e.id)) continue;                 // its card only
      let px = xOf(lineOf(e.id) || topOf(e.id));
      if (e.kind === "line") {
        const t = lines.get(e.id);
        const [y1, y2] = ends.get(e.id);
        const lx = xOf(e.id);
        lanes.push({ id: e.id, x: lx, px, y1, y2, top: false, off: !!t.off,
                     merge: t.last < model.end, open: t.last >= model.end });
        px = lx;
      }
      points.push({ id: e.id, x: px, y: center(r), kind: e.kind, depth: depth(e.id) });
    }
    // yMonth is returned for the tests (where a month begins).
    return { width: cardsX + C.cardW, height: y + C.bottomPad, headH: C.headH, rows, lanes,
             points, cards, heads, cardsX, cardW: C.cardW, cardMin: C.cardMin, yMonth };
  }

  const api = { layout };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.TBLayout = api;
})(typeof window !== "undefined" ? window : globalThis);
