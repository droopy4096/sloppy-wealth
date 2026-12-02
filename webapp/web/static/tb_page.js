// The Timeline tab (ADR-0075 decision 11). The server draws everything, fully expanded,
// as rows (web/timeline_view.py, templates/_timeline.html); each piece carries
// data-under, the items it sits under. This script only:
// - hides what sits under a collapsed card (no request: rows close up by themselves);
//   the state is kept in the tab and web.js sends it with every page, so the server
//   draws it the same way (switching items and showing switched-off lines are drawn by
//   the server, so the graph stays compact);
// - draws a trigger's arrow from where its two ends are on the page;
// - opens the overlay (a card's <template>) and brings it back after a switch made in
//   it or a refused form; highlights on hover or focus; the timelines' tooltip at once;
//   sizes the overlay's mini-cards to the widest.
// web.js calls TimelineBuilder.mount(main) each time a page is shown.
(function () {
  "use strict";
  const VIEW = "wealthPlanner.tbView";       // {open: {id: bool}, showOff: bool}
  const SVG = "http://www.w3.org/2000/svg";
  // The overlay shown, and the one to show again when the page comes back from a command
  // (a refused form, or a switch made in it); web.js replaces only <main>, so they last.
  let shownDialog = null, reopenDialog = null;

  // Expand / collapse (decision 5): hide every piece under a collapsed item.
  function apply(root, state) {
    const tops = new Set(root.dataset.tops.split(" "));
    const open = id => (id in state.open ? state.open[id] : tops.has(id));
    root.querySelectorAll("[data-under]").forEach(el => {
      const hide = el.dataset.under.split(" ").some(id => id && !open(id));
      if (hide) el.setAttribute("hidden", ""); else el.removeAttribute("hidden");
    });
    root.querySelectorAll("[data-toggle]").forEach(b => {
      const o = open(b.dataset.toggle);
      b.setAttribute("aria-expanded", o ? "true" : "false");
      b.textContent = o ? "▾" : "▸";
      const card = b.closest(".tb-card");
      if (card) card.classList.toggle("open", o);
    });
    sessionStorage.setItem(VIEW, JSON.stringify(state));
  }

  // A trigger's arrow (decision 8) while one of its two cards is hovered, focused or open:
  // from the event's node (or its end, when it fires on it) to the start or end it sets.
  // The curve leaves the node to the left and comes into its target from its near side.
  function arrows(root, id) {
    const layer = root.querySelector(".tb-arrows");
    layer.querySelectorAll("path.tb-trigger").forEach(p => p.remove());
    if (!id) return;
    const box = root.getBoundingClientRect();
    const at = (item, end) => {
      const el = root.querySelector(end ? `[data-end-of="${CSS.escape(item)}"]` : `[data-node="${CSS.escape(item)}"]`);
      if (!el || el.closest("[hidden]")) return null;
      if (el.hasAttribute("cx")) {      // a circle: its own centre (an end's has no size,
        const svg = el.ownerSVGElement.getBoundingClientRect();   // and some browsers
        return [svg.left + Number(el.getAttribute("cx")) - box.left,   // then give the
                svg.top + Number(el.getAttribute("cy")) - box.top];    // drawing's corner)
      }
      const r = el.getBoundingClientRect();
      return [r.left + r.width / 2 - box.left, r.top + r.height / 2 - box.top];
    };
    for (const t of JSON.parse(root.querySelector("#tb-triggers").textContent)) {
      if (t.event !== id && t.target !== id) continue;
      const a = at(t.event, t.onEnd), b = at(t.target, t.end);
      if (!a || !b) continue;                                  // one end is hidden
      const dx = b[0] - a[0], reach = Math.max(28, Math.abs(dx) * 0.45), side = dx < 0 ? 1 : -1;
      const path = document.createElementNS(SVG, "path");
      path.setAttribute("d", `M${a[0]},${a[1]} C${a[0] - reach},${a[1]} ${b[0] + side * reach},${b[1]} ${b[0]},${b[1]}`);
      path.setAttribute("class", "tb-trigger" + (t.off ? " off" : ""));
      path.setAttribute("marker-end", "url(#tb-arrow)");
      layer.appendChild(path);
    }
  }

  // What belongs together stands out: the card, its node and connectors, its arrows.
  function highlight(root, id) {
    root.querySelectorAll(".hot").forEach(e => e.classList.remove("hot"));
    if (id) {
      const sel = `[data-id="${CSS.escape(id)}"]`;
      root.querySelectorAll(`.tb-guide${sel}, .tb-node${sel}, .tb-card${sel}`)
        .forEach(e => e.classList.add("hot"));
    }
    arrows(root, id);
  }

  // The overlay (decision 7): a card's full contents in a modal dialog, bordered in its
  // timeline's colour; "add:<id>" / "end:<id>" / "at:<id>" is what a "(+)" at a
  // timeline's start (or header) / end / inside a one-off's diamond adds (decision 6).
  const PANEL = { start: "add", end: "end", point: "at" };
  const panel = el => `${PANEL[el.dataset.at] || "add"}:${el.dataset.add}`;
  function openDialog(main, id) {
    const dialog = main.querySelector("#tb-dialog");
    const adding = /^(add|end|at):/.exec(id);
    const template = main.querySelector(adding
      ? `#tb-${adding[1]}-${CSS.escape(id.slice(adding[0].length))}` : `#tb-detail-${CSS.escape(id)}`);
    if (!dialog || !template) return;
    const body = dialog.querySelector(".tb-dialog-body");
    body.replaceChildren(template.content.cloneNode(true));
    dialog.style.borderColor = template.dataset.colour || "";
    shownDialog = id;
    if (!dialog.open) dialog.showModal();
    sizeMiniCards(body);                     // measured once the dialog is laid out
    window.WebApp.wire();
    if (!adding) highlight(main.querySelector("#tb-root"), id);
  }

  // One size for every mini-card: the widest one's contents.
  function sizeMiniCards(body) {
    const box = body.querySelector(".tb-linked");
    if (!box) return;
    box.classList.add("measuring");
    const widths = [...box.querySelectorAll(".tb-mini")].map(m => m.getBoundingClientRect().width);
    box.classList.remove("measuring");
    box.style.setProperty("--mini-w", `${Math.ceil(Math.min(Math.max(...widths, 0) + 2, box.clientWidth))}px`);
  }

  function wireDialog(main, root) {
    const dialog = main.querySelector("#tb-dialog");
    dialog.addEventListener("close", () => {
      dialog.querySelector(".tb-dialog-body").replaceChildren();
      highlight(root, null);
      shownDialog = null;
    });
    dialog.addEventListener("click", event => {
      if (event.target === dialog || event.target.closest(".tb-close")) { dialog.close(); return; }
      const mini = event.target.closest(".tb-mini-open[data-open]");
      if (mini) { openDialog(main, mini.dataset.open); return; }   // replaces this one
      // The title line is not a switch here: the card stays open.
      if (event.target.closest("summary") && !event.target.closest("button, a, input, form"))
        event.preventDefault();
    });
    // A switch made in the overlay (a tick or its own checkbox): it comes back open.
    dialog.addEventListener("submit", () => { reopenDialog = shownDialog; }, true);
  }

  function mount(main) {
    const root = main && main.querySelector("#tb-root");
    if (!root) return;
    // The server's view state (ids this scenario does not have are dropped).
    const state = Object.assign({ open: {} }, JSON.parse(root.dataset.view));
    sessionStorage.setItem(VIEW, JSON.stringify(state));
    const lanes = JSON.parse(root.querySelector("#tb-tips").textContent);   // lane -> [tip, type, card, colour]
    wireDialog(main, root);
    const showOff = main.querySelector("#tb-show-off");
    // Switched-off lines take columns when shown: the server draws the page again.
    showOff.addEventListener("change", () => {
      state.showOff = showOff.checked;
      sessionStorage.setItem(VIEW, JSON.stringify(state));
      window.WebApp.reload();
    });
    root.addEventListener("click", event => {
      if (event.target.closest("form")) return;                    // a tick: web.js sends it
      const toggle = event.target.closest("[data-toggle]");
      if (toggle) {
        state.open[toggle.dataset.toggle] = toggle.getAttribute("aria-expanded") !== "true";
        apply(root, state);
        return;
      }
      const add = event.target.closest("[data-add]");
      if (add) { openDialog(main, panel(add)); return; }
      // A card, a header, a node, or a timeline itself opens the card.
      const card = event.target.closest(".tb-card, .tb-head, .tb-node");
      if (card) { openDialog(main, card.dataset.id); return; }
      const lane = lineAt(event);
      if (lane) openDialog(main, lanes[lane][2]);
    });
    // Keyboard: Enter or Space on a focused card, header or "(+)" acts as a click.
    root.addEventListener("keydown", event => {
      const target = event.target.closest(".tb-card, .tb-head, .tb-plus-node");
      if ((event.key !== "Enter" && event.key !== " ") || !target || event.target !== target) return;
      event.preventDefault();
      openDialog(main, target.dataset.add ? panel(target) : target.dataset.id);
    });
    // Hover or focus on a card or its node (decision 10).
    const thing = target => target.closest && target.closest(".tb-card, .tb-node");
    root.addEventListener("mouseover", event => { const t = thing(event.target); if (t) highlight(root, t.dataset.id); });
    root.addEventListener("mouseout", event => {
      const t = thing(event.target);
      if (t && !(event.relatedTarget && t.contains(event.relatedTarget))) highlight(root, null);
    });
    root.addEventListener("focusin", event => { const t = thing(event.target); if (t) highlight(root, t.dataset.id); });
    root.addEventListener("focusout", () => highlight(root, null));
    // The timelines' tooltip: right away (the browser's own has a delay), with the icon.
    // The line under the pointer: the nearest shown one in that row, within half a column.
    const lineAt = event => {
      const svg = event.target.closest && event.target.closest(".tb-g");
      if (!svg) return null;
      const x = event.clientX - svg.getBoundingClientRect().left;
      let best = null;
      for (const g of svg.querySelectorAll("g.p")) {
        if (g.closest("[hidden]") || !g.getClientRects().length) continue;
        const d = Math.abs(Number(g.dataset.x) - x);
        if (d <= 7 && (!best || d < best.d)) best = { d, lane: g.dataset.lane };   // half a column
      }
      return best && best.lane;
    };
    const tip = main.querySelector("#tb-tip");
    root.addEventListener("mousemove", event => {
      const lane = lineAt(event);
      root.classList.toggle("on-line", !!lane);
      if (!lane) { tip.hidden = true; return; }
      if (tip.dataset.for !== lane) {
        const [text, type, , colour] = lanes[lane];
        tip.querySelector(".tb-tip-dot").style.background = colour;   // the line's colour
        tip.querySelector("use").setAttribute("href", `#tb-ic-${type}`);
        tip.querySelector(".tb-tip-text").textContent = text;
        tip.dataset.for = lane;
      }
      tip.style.left = `${event.clientX + 14}px`;
      tip.style.top = `${event.clientY + 14}px`;
      tip.hidden = false;
    });
    root.addEventListener("mouseleave", () => { tip.hidden = true; });
    const again = main.hasAttribute("data-refused") ? shownDialog : reopenDialog;
    shownDialog = reopenDialog = null;
    if (again) openDialog(main, again);      // a refused form, or after a switch in it
  }

  window.TimelineBuilder = { mount };
})();
