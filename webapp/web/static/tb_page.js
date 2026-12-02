// The builder on the timeline (ADR-0075): draws the API's model (embedded in the page
// as <script id="tb-model">) with the positions from tb_layout.js: an SVG of the
// timelines on the left, one-line cards in a column on the right (decision 4).
// web.js calls TimelineBuilder.mount(main) each time a page is shown.
(function () {
  "use strict";
  const GUTTER = 64;                         // the year labels, left of the timelines
  const OPEN = "wealthPlanner.tbOpen";       // which cards are expanded (decision 5)
  const SHOW_OFF = "wealthPlanner.tbShowOff"; // draw switched-off items' timelines too
  const DIALOG = "wealthPlanner.tbDialog";   // the overlay shown (decision 6)
  const REOPEN = "wealthPlanner.tbReopen";   // the overlay to show again after a switch

  // sessionStorage that never throws (it can be unavailable, e.g. in private mode).
  const store = {
    get: key => { try { return sessionStorage.getItem(key); } catch (e) { return null; } },
    set: (key, value) => { try { sessionStorage.setItem(key, value); } catch (e) { /* */ } },
    remove: key => { try { sessionStorage.removeItem(key); } catch (e) { /* */ } },
  };
  const showOff = () => store.get(SHOW_OFF) === "1";
  // Each item timeline gets its own colour (owner's request: no repeats side by side), in
  // the model's tree order so it stays the same when cards are expanded or collapsed;
  // the main and person timelines are dark grey. A one-off takes its timeline's colour.
  const PALETTE = ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd", "#17becf",
    "#8c564b", "#e377c2", "#7f7f00", "#393b79", "#e6550d", "#00876c", "#843c39", "#6b6ecf",
    "#bd9e39", "#a55194", "#3182bd", "#637939", "#ce6dbd", "#b5452b", "#5254a3", "#d6616b",
    "#31a354", "#8ca252"];
  const TOP_COLOR = "#555";
  const INDENT = 14;                         // px a child card is indented per level
  const BRACKET_GAP = 9;                     // px between bracket columns right of the cards
  const CARD_ICON = 23;                      // px; icons on cards and headers (owner's request)

  function colours(model) {
    const colour = new Map();
    let n = 0;
    for (const t of model.timelines)
      colour.set(t.id, t.kind === "item" ? PALETTE[n++ % PALETTE.length] : TOP_COLOR);
    const parent = new Map(model.nodes.map(x => [x.id, x.parent]));
    for (const x of model.nodes) {
      let p = x.parent;
      while (p && !colour.has(p)) p = parent.get(p);
      colour.set(x.id, colour.get(p) || TOP_COLOR);
    }
    return id => colour.get(id) || TOP_COLOR;
  }
  const SVG = "http://www.w3.org/2000/svg";

  function readOpen() {
    try { return JSON.parse(store.get(OPEN) || "{}"); } catch (e) { return {}; }
  }

  function el(tag, attrs, parent, ns) {
    const node = ns ? document.createElementNS(SVG, tag) : document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === "text") node.textContent = v; else node.setAttribute(k, v);
    }
    if (parent) parent.appendChild(node);
    return node;
  }
  const svgEl = (tag, attrs, parent) => el(tag, attrs, parent, true);

  function money(value) {
    const n = Number(value);
    const text = Math.abs(n).toLocaleString("en-US", { maximumFractionDigits: 0 });
    return (n > 0 ? "+" : n < 0 ? "-" : "") + text;
  }

  // The figure a compact card shows: the total of what it hides while collapsed (Σ),
  // else its own estimate (as the card view's figure).
  function figure(card, collapsed) {
    if (collapsed && card.children.length && card.total !== null)
      return { text: `Σ ${money(card.total)}/mo`, tip: "the item and everything under it, per month (estimate)" };
    const e = card.estimate || {};
    if (e.monthly !== null && e.monthly !== undefined) return { text: `${money(e.monthly)}/mo` };
    if (e.oneOff !== null && e.oneOff !== undefined) return { text: `one-off ${money(e.oneOff)}` };
    if (e.later) return { text: `from ${e.later.at}: ${money(e.later.monthly)}/mo` };
    // "from" / "until" notes repeat the card's dates: left out.
    return { text: /^(from|until|no start)/.test(e.note || "") ? "" : (e.note || "") };
  }

  // The item type's icon (tb_icons.js, coloured by what the item does), titled with the type.
  // Timeline cards and headers use a larger icon (CARD_ICON) than the overlay.
  function typeIcon(parent, type, size) {
    if (!window.TBIcons) return null;
    const svg = window.TBIcons.icon(type, size || 16);
    const title = document.createElementNS(SVG, "title");
    title.textContent = type;
    svg.appendChild(title);
    parent.appendChild(svg);
    return svg;
  }

  function laneTip(model, timelines, t) {
    const card = model.cards[t.card] || {};
    if (t.kind === "main") return `${card.name}: the household's timeline (shared items)`;
    if (t.kind === "person") return `${card.name}'s timeline (their own items)`;
    const parent = model.cards[(timelines.get(t.parent) || {}).card || t.parent];
    return `${card.name} (${card.type}) · ${card.dates}` +
           (parent ? ` · belongs to ${parent.name}` : "") + (card.off ? " · switched off" : "");
  }

  // An expanded card is joined to its shown children by a bracket on the right of the
  // card column (owner's request; a line through the middle of the column, tried first,
  // ran behind unrelated cards): a vertical line in the card's colour with a short tie
  // from the right edge of the card and of each child. Brackets whose spans overlap get
  // separate columns (owner's report: Dalcastle's and Tundra's lay on top of each other);
  // taken in order of their top, so an enclosing group is left of the groups inside it.
  function groupBrackets(model, L) {
    const shown = new Map(L.cards.map(c => [c.id, c]));
    const mid = c => c.y + c.h / 2;
    const list = [];
    for (const c of L.cards) {
      const kids = ((model.cards[c.id] || {}).children || []).map(k => shown.get(k)).filter(Boolean);
      if (!c.open || !kids.length) continue;
      const ties = kids.map(mid);
      list.push({ id: c.id, top: mid(c), bottom: Math.max(...ties), ties });
    }
    list.sort((a, b) => a.top - b.top);
    const used = [];                            // per column: [[top, bottom], ...]
    for (const b of list) {
      let col = 0;
      while ((used[col] || []).some(([t, e]) => b.top <= e + 6 && b.bottom >= t - 6)) col++;
      (used[col] = used[col] || []).push([b.top, b.bottom]);
      b.column = col;
    }
    return { list, columns: used.length };
  }

  function plus(g, x, y, id, name) {
    const button = svgEl("g", { class: "tb-plus-node", "data-add": id, role: "button",
                                tabindex: 0, "aria-label": `add to ${name}` }, g);
    svgEl("title", { text: `add to ${name}` }, button);
    svgEl("circle", { cx: x, cy: y, r: 5.5 }, button);
    svgEl("path", { d: `M${x - 3},${y} H${x + 3} M${x},${y - 3} V${y + 3}` }, button);
  }

  function draw(root, model) {
    const open = readOpen();
    // Switched-off items keep their card; their line and node are drawn only on request.
    const L = window.TBLayout.layout(model, open, { hideOff: !showOff() });
    root.textContent = "";
    root.style.position = "relative";
    root.style.height = L.height + "px";
    const timelines = new Map(model.timelines.map(t => [t.id, t]));
    const brackets = groupBrackets(model, L);
    const bracketW = 16 + brackets.columns * BRACKET_GAP;
    root.style.minWidth = (L.width + GUTTER + bracketW) + "px";
    const svg = svgEl("svg", { width: L.width + GUTTER + bracketW, height: L.height, class: "tb-graph" }, root);
    const g = svgEl("g", { transform: `translate(${GUTTER},0)` }, svg);
    const right = L.cardsX - 8;
    const colorOf = colours(model);
    root._tb = { L, g, model, colorOf, timelines,
                 lanes: new Map(L.lanes.filter(l => !l.top).map(l => [l.id, l])),
                 points: new Map(L.points.map(p => [p.id, p])) };
    const defs = svgEl("defs", {}, svg);
    const marker = svgEl("marker", { id: "tb-arrow", viewBox: "0 0 10 10", refX: 9, refY: 5,
                                     markerWidth: 7, markerHeight: 7,
                                     orient: "auto-start-reverse" }, defs);
    svgEl("path", { d: "M0,0 L10,5 L0,10 z", class: "tb-arrowhead" }, marker);

    // Year marks and the "before" band.
    for (const r of L.rows) {
      if (r.kind === "entry") continue;
      svgEl("line", { x1: 0, x2: right, y1: r.y + r.h / 2, y2: r.y + r.h / 2,
                      class: "tb-mark" + (r.kind === "band" ? " band" : "") }, g);
      const text = r.kind === "end" ? "end" : r.kind === "band" ? "before" : r.label;
      const t = svgEl("text", { x: -6, y: r.y + r.h / 2 + 4, "text-anchor": "end",
                                class: "tb-year", text }, g);
      svgEl("title", { text: r.label }, t);
    }
    // Lines: top-level straight down; branches curve off their parent and back.
    // Each line has a tooltip saying whose timeline it is (owner's request), on a wider
    // invisible stroke so a thin line is easy to hover.
    for (const lane of L.lanes) {
      const attrs = { class: "tb-lane" + (lane.off ? " off" : ""), stroke: colorOf(lane.id), fill: "none" };
      // The tooltip is the page's own (shown at once, with the icon), not a <title>,
      // whose delay the browser sets (owner's request).
      const t = timelines.get(lane.id) || {};
      const tip = { class: "tb-hit", "data-tip": laneTip(model, timelines, t),
                    "data-id": t.card || lane.id, "data-type": (model.cards[t.card] || {}).type || "" };
      if (lane.top) {
        svgEl("line", Object.assign({ x1: lane.x, x2: lane.x, y1: lane.y1, y2: lane.y2 }, attrs), g);
        svgEl("line", Object.assign({ x1: lane.x, x2: lane.x, y1: lane.y1, y2: lane.y2 }, tip), g);
        continue;
      }
      let d = `M${lane.px},${lane.y1 - 12} C${lane.px},${lane.y1} ${lane.x},${lane.y1 - 12} ${lane.x},${lane.y1}`;
      d += ` L${lane.x},${lane.merge ? lane.y2 - 12 : lane.y2}`;
      if (lane.merge) d += ` C${lane.x},${lane.y2} ${lane.px},${lane.y2 - 12} ${lane.px},${lane.y2}`;
      svgEl("path", Object.assign({ d }, attrs), g);
      svgEl("path", Object.assign({ d }, tip), g);
      if (lane.open)
        svgEl("path", Object.assign({ d: `M${lane.x - 4},${lane.y2 - 6} L${lane.x},${lane.y2} L${lane.x + 4},${lane.y2 - 6}` }, attrs), g);
    }
    // Nodes, and a faint guide to their card.
    for (const p of L.points) {
      const card = model.cards[p.id] || {};
      // The connector to the card, highlighted while the card is hovered.
      svgEl("line", { x1: p.x + 6, x2: L.cardsX + p.depth * INDENT, y1: p.y, y2: p.y, class: "tb-guide",
                      "data-id": p.id, stroke: colorOf(p.id) }, g);
      const attrs = { class: "tb-node" + (card.off ? " off" : ""), "data-id": p.id,
                      stroke: colorOf(p.id) };
      if (p.kind === "line") svgEl("circle", Object.assign({ cx: p.x, cy: p.y, r: 5, fill: colorOf(p.id) }, attrs), g);
      else svgEl("path", Object.assign({ d: `M${p.x},${p.y - 6} L${p.x + 6},${p.y} L${p.x},${p.y + 6} L${p.x - 6},${p.y} Z`, fill: "#fff" }, attrs), g);
      // "(+)" on a timeline (decision 2), just under its start.
      if (p.kind === "line" && (card.adds || []).length) plus(g, p.x, p.y + 15, p.id, card.name);
    }
    // Headers: the Scenario card and each person card (decision 8).
    for (const h of L.heads) {
      const card = model.cards[h.card];
      const head = el("div", { class: "tb-head", "data-id": h.card, title: card.name, tabindex: 0,
                               style: `left:${GUTTER + h.x}px;width:${h.w}px;height:${L.headH - 8}px` }, root);
      if (card.children.length) toggler(head, h.id, h.open, card.name, "everything on this timeline");
      typeIcon(head, card.type, CARD_ICON);
      el("b", { text: card.name }, head);
      if ((card.adds || []).length)
        el("button", { type: "button", class: "icon add tb-plus", "data-add": h.card,
                       title: `add to ${card.name}`, "aria-label": `add to ${card.name}`,
                       text: "+" }, head);
      const f = figure(card, false);
      el("span", { class: "estimate", text: card.total !== null ? `Σ ${money(card.total)}/mo` : f.text,
                   title: "everything on this timeline, per month (estimate)" }, head);
    }
    // Cards (decision 4): as wide as the page leaves room for, L.cardMin to L.cardW.
    const room = (root.parentElement ? root.parentElement.clientWidth : 0) - GUTTER - L.cardsX
                 - bracketW - 4;
    const cardWidth = Math.max(L.cardMin, Math.min(L.cardW, room || L.cardW));
    // Brackets (groupBrackets): each in its own column right of the cards.
    const edge = L.cardsX + cardWidth;
    for (const b of brackets.list) {
      const x = edge + 8 + b.column * BRACKET_GAP;
      const colour = colorOf(b.id);
      const attrs = { stroke: colour, fill: "none", class: "tb-family" };
      svgEl("line", Object.assign({ x1: x, x2: x, y1: b.top, y2: b.bottom }, attrs), g);
      for (const y of [b.top].concat(b.ties)) {
        svgEl("line", Object.assign({ x1: edge, x2: x, y1: y, y2: y }, attrs), g);
      }
      for (const y of b.ties) svgEl("circle", { cx: edge + 2, cy: y, r: 3, fill: colour, class: "tb-family" }, g);
    }
    for (const c of L.cards) {
      const card = model.cards[c.id];
      // A child card is indented by its depth (owner's request), its right edge in line.
      const indent = c.depth * INDENT;
      const box = el("div", { class: "tb-card" + (card.off ? " off" : ""), "data-id": c.id, tabindex: 0,
                              style: `left:${GUTTER + c.x + indent}px;top:${c.y + 4}px;height:${c.h - 8}px;` +
                                     `line-height:${c.h - 12}px;width:${cardWidth - indent}px;` +
                                     `border-color:${colorOf(c.id)}` }, root);
      tick(box, c.id, card.off, card.name);
      // The card's left edge, in its timeline's colour, is its expand / collapse handle
      // (owner's request: the ▸ next to the tick was too easy to miss-hit).
      box.prepend(grip(c.id, c.hasChildren, c.open, card.name, colorOf(c.id)));
      typeIcon(box, card.type, CARD_ICON);
      el("b", { text: card.name }, box);
      const f = figure(card, c.hasChildren && !c.open);
      el("span", { class: "estimate", text: f.text, title: f.tip || "estimate per month; the run gives the exact amounts" }, box);
      const dates = withTriggers(card);
      el("span", { class: "muted tb-dates", text: dates }, box);
      const set = [card.starts_by && `starts: ⚡ ${card.starts_by}`,
                   card.ends_by && `ends: ⚡ ${card.ends_by}`].filter(Boolean).join("; ");
      box.title = `${card.name} · ${card.type} · ${f.text ? f.text + " · " : ""}${dates}` +
                  (set ? ` (${set})` : "");
    }
  }

  // Expanding or collapsing is instant: the state changes and the page is drawn again
  // (decision 9); it is kept for the tab (decision 5). Main and person timelines are
  // expanded unless collapsed; item cards are collapsed unless expanded.
  function toggle(id, model) {
    const state = readOpen();
    const top = model.timelines.some(t => t.id === id && t.kind !== "item");
    state[id] = !(id in state ? !!state[id] : top);
    store.set(OPEN, JSON.stringify(state));
  }

  // Decision 7: "⚡" on a date a trigger sets; the trigger's arrow only while one of
  // its two cards is hovered or open in the overlay.
  function withTriggers(card) {
    const parts = card.dates.split(" → ");
    if (card.starts_by && parts[0]) parts[0] = "⚡" + parts[0];
    if (card.ends_by && parts.length > 1) parts[1] = "⚡" + parts[1];
    return parts.join(" → ");
  }

  function showArrows(root, id) {
    const tb = root._tb;
    if (!tb) return;
    clearArrows(root);
    const group = svgEl("g", { class: "tb-arrows" }, tb.g);
    // An end is where the branch merges back into its parent's line (owner's request),
    // or the bottom of a branch still running at the horizon end; a start is its node.
    const at = (item, end) => {
      const lane = end && tb.lanes.get(item);
      if (lane) return { x: lane.merge ? lane.px : lane.x, y: lane.y2 };
      const p = tb.points.get(item);
      return p ? { x: p.x, y: p.y } : null;
    };
    for (const t of tb.model.triggers) {
      if (t.event !== id && t.target !== id) continue;
      // From the event's end when the trigger fires on it (e.g. "when the loan ends").
      const event = tb.timelines.get(t.event);
      const from = at(t.event, !!event && event.kind === "item" && t.from === event.last + 1);
      const to = at(t.target, t.end);
      if (!from || !to) continue;                      // one end is hidden (collapsed)
      // The curve leaves the event's node to the left (owner's request) and comes into its
      // target from the side facing the node, in a long easy turn: no overshoot and hook
      // when the target is far to the left (owner's report).
      const dx = to.x - from.x;
      const reach = Math.max(28, Math.abs(dx) * 0.45);
      const side = dx < 0 ? 1 : -1;                    // target left: come in from its right
      const path = svgEl("path", { d: `M${from.x},${from.y} C${from.x - reach},${from.y} ` +
                                      `${to.x + side * reach},${to.y} ${to.x},${to.y}`,
                                   class: "tb-trigger" + (t.off ? " off" : ""),
                                   "marker-end": "url(#tb-arrow)" }, group);
      svgEl("title", { text: `⚡ ${t.name}` }, path);
    }
  }

  // The hovered card's connector and node stand out (owner's request).
  function highlight(root, id) {
    root.querySelectorAll(".hot").forEach(e => e.classList.remove("hot"));
    if (!id) return;
    const sel = `[data-id="${CSS.escape(id)}"]`;
    root.querySelectorAll(`.tb-guide${sel}, .tb-node${sel}, .tb-card${sel}`)
      .forEach(e => e.classList.add("hot"));
  }

  function clearArrows(root) {
    root.querySelectorAll(".tb-arrows").forEach(a => a.remove());
  }

  // The overlay (decision 6): a card's full contents (its <template>, rendered by the
  // server with the card view's building blocks) in a modal dialog. Saving a form
  // replaces the page (and the dialog with it); a refused form comes back with the
  // dialog reopened, so web.js can put back what was typed (ADR-0070 amendment).
  function openDialog(main, id) {
    const dialog = main.querySelector("#tb-dialog");
    // "add:<id>": what that timeline's "(+)" adds; else the card's details.
    const template = id.startsWith("add:")
      ? main.querySelector(`#tb-add-${CSS.escape(id.slice(4))}`)
      : main.querySelector(`#tb-detail-${CSS.escape(id)}`);
    if (!dialog || !template) return;
    const body = dialog.querySelector(".tb-dialog-body");
    body.textContent = "";
    body.appendChild(template.content.cloneNode(true));
    store.set(DIALOG, id);
    // The overlay's border has its card's colour (owner's request); a header's is grey
    // (an item's timeline has its id; the Scenario and person cards get the grey).
    const root = main.querySelector("#tb-root");
    const card = id.startsWith("add:") ? id.slice(4) : id;
    dialog.style.borderColor = root && root._tb ? root._tb.colorOf(card) : "";
    const title = body.querySelector("summary > b, .tb-add h3");
    const info = root && root._tb && root._tb.model.cards[card];
    if (title && info) {
      const svg = typeIcon(document.createDocumentFragment(), info.type);
      if (svg) title.before(svg);
    }
    if (root && root._tb) miniCards(body, root._tb);
    if (!dialog.open) dialog.showModal();
    sizeMiniCards(body);                    // measured once the dialog is laid out
    if (window.WebApp) window.WebApp.wire();
    if (root && !id.startsWith("add:")) showArrows(root, id);
  }

  // The on/off tick of a card or mini-card (owner's request): clicking it switches the
  // item (ADR-0064) without opening it.
  function tick(parent, id, off, name) {
    const t = el("button", { type: "button", class: "tb-tick" + (off ? " off" : ""),
                             "data-switch": id, "aria-pressed": off ? "false" : "true",
                             "aria-label": `switch ${name}`, text: off ? "☐" : "✓",
                             title: off ? `switched off: click to switch ${name} on`
                                        : `on: click to switch ${name} off (what belongs to it follows)` }, null);
    parent.prepend(t);
    return t;
  }

  // A card's left edge: a strip in its timeline's colour; for a card with children a
  // button showing ▸ / ▾ that expands or collapses it (decision 5).
  function grip(id, hasChildren, open, name, colour) {
    if (!hasChildren) return el("span", { class: "tb-grip", style: `background:${colour}` }, null);
    return el("button", { type: "button", class: "tb-grip", "data-toggle": id,
                          style: `background:${colour}`, "aria-expanded": open ? "true" : "false",
                          "aria-label": `${open ? "collapse" : "expand"} ${name}`,
                          title: open ? "collapse: hide what belongs to it" : "expand: show what belongs to it",
                          text: open ? "▾" : "▸" }, null);
  }

  // ▸ / ▾: expand or collapse ``what`` (decision 5).
  function toggler(parent, id, open, name, what) {
    return el("button", { type: "button", class: "tb-toggle", "data-toggle": id,
                          "aria-expanded": open ? "true" : "false",
                          "aria-label": `${open ? "collapse" : "expand"} ${name}`,
                          title: `${open ? "collapse: hide" : "expand: show"} ${what}`,
                          text: open ? "▾" : "▸" }, parent);
  }

  // Switch an item on or off; ``reopen``: the overlay to show again on the new page.
  function switchItem(id, reopen) {
    if (!window.WebApp || !window.WebApp.post) return;
    if (reopen) store.set(REOPEN, reopen); else store.remove(REOPEN);
    window.WebApp.post(`/items/${encodeURIComponent(id)}/toggle`, "toggle");
  }

  // Linked items in the overlay as mini-cards: tick, icon, name, figure, the card's colour.
  function miniCards(body, tb) {
    body.querySelectorAll(".tb-mini").forEach(mini => {
      const button = mini.querySelector(".tb-mini-open");
      const id = button.dataset.open;
      const card = tb.model.cards[id];
      // The item it switches: the trigger itself, or the linked item (not a person or
      // the household, which have no switch).
      const item = mini.dataset.item || (card && !card.head ? id : null);
      const off = mini.dataset.item ? mini.hasAttribute("data-off") : !!(card && card.off);
      if (off) mini.classList.add("off");
      if (!mini.classList.contains("trigger") && card) {
        const f = figure(card, true);
        if (f.text) el("span", { class: "estimate", text: f.text }, button);
      }
      if (id) mini.style.borderColor = tb.colorOf(id);
      const svg = typeIcon(document.createDocumentFragment(), mini.dataset.type || (card && card.type));
      if (svg) button.prepend(svg);
      const name = (mini.querySelector(".tb-mini-name") || mini).textContent.trim();
      if (item) tick(mini, item, off, name);
    });
  }

  // One size for every mini-card in the overlay (owner's request): as wide as the widest
  // one's contents, at most the overlay's width; laid out in a grid of that width.
  function sizeMiniCards(body) {
    const box = body.querySelector(".tb-linked");
    if (!box) return;
    box.classList.add("measuring");
    const widths = [...box.querySelectorAll(".tb-mini")].map(m => m.getBoundingClientRect().width);
    box.classList.remove("measuring");
    const widest = Math.min(Math.max(...widths, 0) + 2, box.clientWidth || Infinity);
    box.style.setProperty("--mini-w", `${Math.ceil(widest)}px`);
  }

  function closeDialog(dialog) {
    if (dialog.open) dialog.close();
  }

  function wireDialog(main) {
    const dialog = main.querySelector("#tb-dialog");
    if (!dialog) return;
    dialog.addEventListener("close", () => {
      dialog.querySelector(".tb-dialog-body").textContent = "";
      const root = main.querySelector("#tb-root");
      if (root) clearArrows(root);
      store.remove(DIALOG);
    });
    dialog.addEventListener("click", event => {
      if (event.target === dialog) { closeDialog(dialog); return; }   // the backdrop
      if (event.target.closest(".tb-close")) { closeDialog(dialog); return; }
      const sw = event.target.closest("[data-switch]");
      if (sw) { event.preventDefault(); switchItem(sw.dataset.switch, store.get(DIALOG)); return; }
      const mini = event.target.closest(".tb-mini-open[data-open]");
      if (mini) { openDialog(main, mini.dataset.open); return; }   // replaces this one
      // The title line is not a switch here: the card stays open.
      const summary = event.target.closest("summary");
      if (summary && !event.target.closest("button, a, input, form")) event.preventDefault();
    });
    // The card's own switch in the overlay: the overlay stays open on the new page.
    dialog.addEventListener("change", event => {
      if (!event.target.matches("input.check")) return;
      store.set(REOPEN, store.get(DIALOG) || "");
    });
  }

  function mount(main) {
    const data = main && main.querySelector("#tb-model");
    const root = main && main.querySelector("#tb-root");
    if (!data || !root) return;
    const model = JSON.parse(data.textContent);
    // Expanded state of ids this scenario no longer has is dropped (another scenario
    // loaded in the tab may reuse ids).
    const state = readOpen();
    const known = new Set(Object.keys(model.cards).concat(model.timelines.map(t => t.id)));
    store.set(OPEN, JSON.stringify(Object.fromEntries(
      Object.entries(state).filter(([id]) => known.has(id)))));
    draw(root, model);
    current = { root, model };
    wireDialog(main);
    const toggleOff = main.querySelector("#tb-show-off");
    if (toggleOff) {
      toggleOff.checked = showOff();
      toggleOff.addEventListener("change", () => {
        store.set(SHOW_OFF, toggleOff.checked ? "1" : "0");
        draw(root, model);
      });
    }
    root.addEventListener("click", event => {
      const sw = event.target.closest("[data-switch]");
      if (sw) { event.stopPropagation(); switchItem(sw.dataset.switch, null); return; }
      const t = event.target.closest("[data-toggle]");
      if (t && t.dataset.toggle) {
        event.stopPropagation();
        toggle(t.dataset.toggle, model);
        draw(root, model);
        return;
      }
      const add = event.target.closest("[data-add]");
      if (add) { event.stopPropagation(); openDialog(main, "add:" + add.dataset.add); return; }
      // A card, a header, a node, or a timeline itself (owner's request) opens the card.
      const card = event.target.closest(".tb-card, .tb-head, .tb-node, .tb-hit");
      if (card) openDialog(main, card.dataset.id);
    });
    // Keyboard: Enter or Space on a focused card, header or "(+)" acts as a click.
    root.addEventListener("keydown", event => {
      if (event.key !== "Enter" && event.key !== " ") return;
      const target = event.target.closest(".tb-card, .tb-head, .tb-plus-node");
      if (!target || event.target !== target) return;        // its own buttons do their part
      event.preventDefault();
      if (target.dataset.add) openDialog(main, "add:" + target.dataset.add);
      else openDialog(main, target.dataset.id);
    });
    // Focusing a card shows what hovering does (decision 7: the arrows on focus).
    root.addEventListener("focusin", event => {
      const card = event.target.closest(".tb-card");
      if (card) { highlight(root, card.dataset.id); showArrows(root, card.dataset.id); }
    });
    root.addEventListener("focusout", () => { highlight(root, null); clearArrows(root); });
    // Hovering a card or its node highlights both and the connector between them.
    const hovered = target => target.closest && target.closest(".tb-card, .tb-node");
    // The timelines' tooltip: right away, next to the pointer, with the item's icon.
    root.addEventListener("mousemove", event => {
      const hit = event.target.closest && event.target.closest(".tb-hit");
      let box = root.querySelector(".tb-tip");
      if (!hit) { if (box) box.hidden = true; return; }
      if (!box) box = el("div", { class: "tb-tip", role: "tooltip" }, root);
      if (box.dataset.for !== hit.dataset.tip) {
        box.textContent = "";
        typeIcon(box, hit.dataset.type);
        el("span", { text: hit.dataset.tip }, box);
        box.dataset.for = hit.dataset.tip;
      }
      const at = root.getBoundingClientRect();
      box.style.left = `${event.clientX - at.left + 14}px`;
      box.style.top = `${event.clientY - at.top + 14}px`;
      box.hidden = false;
    });
    root.addEventListener("mouseleave", () => {
      const box = root.querySelector(".tb-tip");
      if (box) box.hidden = true;
    });
    root.addEventListener("mouseover", event => {
      const thing = hovered(event.target);
      if (thing && thing.dataset.id !== root._hover) {
        root._hover = thing.dataset.id;
        highlight(root, thing.dataset.id);
        showArrows(root, thing.dataset.id);
      }
    });
    root.addEventListener("mouseout", event => {
      const thing = hovered(event.target);
      if (thing && !(event.relatedTarget && thing.contains(event.relatedTarget))) {
        root._hover = null;
        highlight(root, null);
        clearArrows(root);
      }
    });
    const last = store.get(DIALOG), reopen = store.get(REOPEN);
    store.remove(REOPEN);
    if (last && main.hasAttribute("data-refused")) openDialog(main, last);
    else if (reopen) openDialog(main, reopen);         // after a switch from the overlay
    else store.remove(DIALOG);
  }

  // The page shown; drawn again when the window is resized (the cards fit its width).
  let current = null;
  let resizing = null;
  if (typeof window !== "undefined") {
    window.addEventListener("resize", () => {
      clearTimeout(resizing);
      resizing = setTimeout(() => {
        if (current && current.root.isConnected) draw(current.root, current.model);
      }, 150);
    });
    window.TimelineBuilder = { mount };
  }
  // The pure helpers, for the tests (node --test web/js_tests).
  if (typeof module !== "undefined" && module.exports) module.exports = { figure, withTriggers, money };
})();
