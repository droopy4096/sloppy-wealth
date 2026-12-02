// The Timeline tab (ADR-0075; built on the server since 2026-12-02). The server draws
// everything (web/timeline_view.py, templates/_timeline.html); this script only:
// - asks for a new drawing when a card is expanded or collapsed, or switched-off lines
//   are shown or hidden, posting back the model the page carries (no engine run);
// - opens the overlay (a card's <template>) and brings it back after a switch made in
//   it or a refused form;
// - shows what belongs together on hover or focus (connector, node, trigger arrows) and
//   the timelines' tooltip at once;
// - sizes the overlay's mini-cards to the widest one.
// web.js calls TimelineBuilder.mount(main) each time a page is shown.
(function () {
  "use strict";
  const VIEW = "wealthPlanner.tbView";       // {open: {id: bool}, showOff: bool}; web.js sends it
  // The overlay shown, and the one to show again when the page comes back from a command
  // (a refused form, or a switch made in it); web.js replaces only <main>, so they last.
  let shownDialog = null, reopenDialog = null;

  const view = () => { try { return JSON.parse(sessionStorage.getItem(VIEW)) || {}; } catch (e) { return {}; } };

  // A new drawing for a changed view (decision 5, instant enough: no engine run).
  async function redraw(main, change) {
    const state = Object.assign({ open: {} }, view());
    change(state);
    sessionStorage.setItem(VIEW, JSON.stringify(state));
    const body = new FormData();
    body.set("scenario", window.WebApp.scenario());
    body.set("model", main.querySelector("#tb-model").textContent);
    body.set("view", JSON.stringify(state));
    const response = await fetch("/timeline/draw", { method: "POST", body });
    if (!response.ok) return;
    const fresh = new DOMParser().parseFromString(await response.text(), "text/html")
      .querySelector("#tb-root");
    if (fresh) main.querySelector("#tb-root").replaceWith(fresh);
    window.WebApp.wire();                    // its switch forms
  }

  // What belongs together stands out: the card, its node and connector, its arrows.
  function highlight(main, id) {
    main.querySelectorAll("#tb-root .hot, #tb-root .tb-trigger.show")
      .forEach(e => e.classList.remove("hot", "show"));
    if (!id) return;
    const sel = `[data-id="${CSS.escape(id)}"]`;
    main.querySelectorAll(`.tb-guide${sel}, .tb-node${sel}, .tb-card${sel}`)
      .forEach(e => e.classList.add("hot"));
    main.querySelectorAll(`.tb-trigger[data-ends~="${CSS.escape(id)}"]`)
      .forEach(e => e.classList.add("show"));
  }

  // The overlay (decision 6): a card's full contents in a modal dialog, bordered in its
  // timeline's colour; "add:<id>" is what that timeline's "(+)" adds.
  function openDialog(main, id) {
    const dialog = main.querySelector("#tb-dialog");
    const template = main.querySelector(id.startsWith("add:")
      ? `#tb-add-${CSS.escape(id.slice(4))}` : `#tb-detail-${CSS.escape(id)}`);
    if (!dialog || !template) return;
    const body = dialog.querySelector(".tb-dialog-body");
    body.replaceChildren(template.content.cloneNode(true));
    dialog.style.borderColor = template.dataset.colour || "";
    shownDialog = id;
    if (!dialog.open) dialog.showModal();
    sizeMiniCards(body);                     // measured once the dialog is laid out
    window.WebApp.wire();
    if (!id.startsWith("add:")) highlight(main, id);
  }

  // One size for every mini-card (owner's request): the widest one's contents.
  function sizeMiniCards(body) {
    const box = body.querySelector(".tb-linked");
    if (!box) return;
    box.classList.add("measuring");
    const widths = [...box.querySelectorAll(".tb-mini")].map(m => m.getBoundingClientRect().width);
    box.classList.remove("measuring");
    box.style.setProperty("--mini-w", `${Math.ceil(Math.min(Math.max(...widths, 0) + 2, box.clientWidth))}px`);
  }

  function wireDialog(main) {
    const dialog = main.querySelector("#tb-dialog");
    dialog.addEventListener("close", () => {
      dialog.querySelector(".tb-dialog-body").replaceChildren();
      highlight(main, null);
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
    const area = main && main.querySelector(".tb-scroll");
    if (!area) return;
    // The server's view state, with ids this scenario does not have dropped.
    sessionStorage.setItem(VIEW, main.querySelector("#tb-root").dataset.view);
    wireDialog(main);
    main.querySelector("#tb-show-off").addEventListener("change", event =>
      redraw(main, state => { state.showOff = event.target.checked; }));
    area.addEventListener("click", event => {
      if (event.target.closest("form")) return;                    // a tick: web.js sends it
      const toggle = event.target.closest("[data-toggle]");
      if (toggle) {
        const id = toggle.dataset.toggle, open = toggle.getAttribute("aria-expanded") === "true";
        redraw(main, state => { state.open[id] = !open; });
        return;
      }
      const add = event.target.closest("[data-add]");
      if (add) { openDialog(main, "add:" + add.dataset.add); return; }
      // A card, a header, a node, or a timeline itself (owner's request) opens the card.
      const card = event.target.closest(".tb-card, .tb-head, .tb-node, .tb-hit");
      if (card) openDialog(main, card.dataset.id);
    });
    // Keyboard: Enter or Space on a focused card, header or "(+)" acts as a click.
    area.addEventListener("keydown", event => {
      const target = event.target.closest(".tb-card, .tb-head, .tb-plus-node");
      if ((event.key !== "Enter" && event.key !== " ") || !target || event.target !== target) return;
      event.preventDefault();
      openDialog(main, target.dataset.add ? "add:" + target.dataset.add : target.dataset.id);
    });
    // Hover or focus on a card or its node (decision 7).
    const thing = target => target.closest && target.closest(".tb-card, .tb-node");
    area.addEventListener("mouseover", event => { const t = thing(event.target); if (t) highlight(main, t.dataset.id); });
    area.addEventListener("mouseout", event => {
      const t = thing(event.target);
      if (t && !(event.relatedTarget && t.contains(event.relatedTarget))) highlight(main, null);
    });
    area.addEventListener("focusin", event => { const t = thing(event.target); if (t) highlight(main, t.dataset.id); });
    area.addEventListener("focusout", () => highlight(main, null));
    // The timelines' tooltip: right away (the browser's own has a delay), with the icon.
    const tip = main.querySelector("#tb-tip");
    area.addEventListener("mousemove", event => {
      const hit = event.target.closest && event.target.closest(".tb-hit");
      if (!hit) { tip.hidden = true; return; }
      if (tip.dataset.for !== hit.dataset.tip) {
        tip.querySelector("use").setAttribute("href", `#tb-ic-${hit.dataset.type}`);
        tip.querySelector("span").textContent = hit.dataset.tip;
        tip.dataset.for = hit.dataset.tip;
      }
      tip.style.left = `${event.clientX + 14}px`;
      tip.style.top = `${event.clientY + 14}px`;
      tip.hidden = false;
    });
    area.addEventListener("mouseleave", () => { tip.hidden = true; });
    const again = main.hasAttribute("data-refused") ? shownDialog : reopenDialog;
    shownDialog = reopenDialog = null;
    if (again) openDialog(main, again);      // a refused form, or after a switch in it
  }

  window.TimelineBuilder = { mount };
})();
