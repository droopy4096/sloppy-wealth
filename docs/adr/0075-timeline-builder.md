# ADR-0075: A builder on the timeline

- **Status:** Proposed (design agreed 2026-12-01, Q-52; implementation on `feature/timeline-builder`; it became the Timeline tab 2026-12-02)
- **Date:** 2026-12-01
- **Relates to:** ADR-0066 (timeline view), ADR-0070 (builder cards), ADR-0069 (pages as
  an API client), ADR-0061 (persons), ADR-0067 / ADR-0068 (associated items)

## Context
The scenario can be built as cards (ADR-0070) or as a flat list, and viewed read-only as
a timeline (ADR-0066). The owner asked for a third builder that is the timeline itself:
the scenario is built by adding items onto timelines, and each item shows as a node on
its timeline with a compact card.

The owner's request (2026-12-01):
- When the horizon is set, the **main timeline** appears on the left, with marks every
  5 years.
- Adding a person adds that **person's timeline** beside the main one (and the same for
  a second person).
- Each timeline has a **"(+)"** button to add items to it, for example:
  - on a person's timeline: a retirement (a node on that person's timeline, at its date
    on the main timeline's scale) or an income;
  - on the main timeline: an asset, e.g. a house, which starts its own timeline;
  - on an income's timeline: an associated expense or associated income.
- **Each item is a node** on the graph and has **its own card**, as in the card view.
  Cards are not nested; a card can be collapsed or expanded to hide or show its
  associated items.
- Cards show the same estimates as the card view (ADR-0070 decision 6), but are
  **compact**, since many cards and lines share the screen. The full contents of a card,
  and editing it, open in an **overlay pop-up** within the page.

## Decision
1. **An elastic time axis (Q-52a, owner 2026-12-01).** Time runs down the page in order,
   with a mark every 5 years. A year stretches to hold the nodes and cards that fall in
   it; a year with nothing in it shrinks to a small minimum height. Distances are not to
   scale. Timelines and cards never overlap one another.

2. **What each "(+)" adds: as the card view (Q-52b, owner 2026-12-01).** The grouping
   of ADR-0070 is reused (`schema.py` `HEAD_ADDS`, `CARD_ADDS`, categories):
   - the **main timeline** adds persons, properties, vehicles, household expenses and
     cash balances;
   - a **person's timeline** adds that person's retirement, incomes, pensions, accounts
     and contribution room (the person as owner);
   - an **item's timeline** adds what its card adds today (e.g. an income: adjustment,
     associated income, expense or one-off; a property: mortgage, sale, improvement,
     market adjustment, associated expense or cost; an account: contribution,
     withdrawal, transfer).

   Item timelines **branch off their parent's timeline**, git-graph style as on the
   Timeline tab, and sit next to it, not as top-level columns: a salary added on Alex's
   timeline branches off Alex's (and merges back where it ends, e.g. at Alex's
   retirement), a mortgage off its property. Only the main timeline and the persons'
   timelines are top-level.

3. **Every lasting item has its own branch; one-offs are nodes (Q-52c, owner
   2026-12-01).** As on the Timeline tab (ADR-0066): every item that lasts (a recurring
   flow, an asset, a mortgage, an account, an associated expense or income, a
   contribution, a withdrawal) is a branch from its start to its end; a one-off item
   (retirement, sale, renewal, lump sum, adjustment, associated one-off or cost, cash
   balance) is a node on its parent's timeline. A branch is shown only while its
   parent's card is **expanded**; while the parent is collapsed, its children's
   branches are folded into the parent's timeline, which stands in for them.

4. **Cards in a column to the right; one line each (Q-52d, owner 2026-12-01).** The
   timelines stay narrow on the left; the cards form one column to their right, each on
   the row of its node, joined to it by a faint guide line. A compact card is one line:
   the on/off tick (ADR-0064), an expand toggle (▸ / ▾) when the item has children, the
   name, the estimated monthly figure (ADR-0070 decision 6 and amendments) and the dates
   (e.g. "2025 → 2037", "from 2025", or the month of a one-off). Clicking the card opens
   the overlay.

5. **Collapsing hides the descendants; the card shows the total (Q-52e, owner
   2026-12-01).** A collapsed card hides the branches, nodes and cards of everything
   under it, and shows "Σ" the monthly total of itself and its descendants (as a card
   total in the card view, ADR-0070). An expanded card shows its own figure, and each
   child has its own card. Cards open collapsed; which ones are expanded is remembered in
   the tab (sessionStorage), as in the card view.

6. **One overlay for viewing, editing and adding (Q-52f, owner 2026-12-01).** A modal
   dialog over the page:
   - opened from a **card**: the item's full details (as an open card in the card view:
     its fields, its own figure and total, its linked items), its on/off switch, Edit
     (the details turn into the item's form, as the pencil in the card view), Delete
     (with the same confirmation), and its "+ Add linked" buttons;
   - opened from a timeline's **"(+)"**: the item types that timeline adds (decision 2),
     then the chosen type's form with the owner or parent filled in.

   Save updates the page and closes the dialog; Esc, ✕ or a click outside cancels; a
   refused form stays open with what was typed and the reasons (ADR-0070 amendment).

7. **Triggers: ⚡ on the card, the arrow on focus (Q-52g, owner 2026-12-01).** A date
   set by a trigger (ADR-0065) carries "⚡" on the card (e.g. "2025 → ⚡2037"), with the
   trigger in its tooltip. The dashed amber arrow from the event's node to the start or
   end it sets (as on the Timeline tab) is drawn only while one of the two cards is
   hovered or open in the overlay, so a retirement that ends many items does not draw a
   bundle of arrows.

8. **A "before" band, and persons and settings as headers (Q-52h, owner 2026-12-01).**
   A band at the top of the axis, "before <horizon start>", holds the nodes and cards of
   items that start before the horizon or are already there at its start (an account
   with an opening balance, a house bought earlier); the card shows the real date (e.g.
   "since 2015") and the branch runs down from the band. The timelines' headers are cards
   too: the main timeline's header is the Scenario card (horizon, opening cash,
   inflation, tax rates) and a person's header is their person card; clicking one opens
   its overlay. A branch still running at the horizon end leaves through the bottom
   with "→".

9. **The browser lays out and draws (Q-52i, owner 2026-12-01; reversed 2026-12-02: drawn
   on the server, see the amendment at the end).** The API serves the
   model as JSON (a builder view joining the timeline model, ADR-0066, and the cards
   with their estimates, ADR-0070: branches with their parents and dates, nodes, cards,
   totals, what each "(+)" adds). A new script in the page lays it out (columns, elastic
   rows) and draws the SVG graph and the card column; expanding or collapsing a card is
   instant, without a request. The scenario still lives in the tab and every change still
   goes through the API's commands (ADR-0069); the forms in the overlay come from the
   page, as in the card view. This departs from the server-rendered pages for this one
   view, and its layout code is in JavaScript, outside the Python tests.

10. **A new tab, built in steps (Q-52j, owner 2026-12-01).** "Builder (timeline)" at
    `/timeline-builder`, next to Builder and Builder (flat); the read-only Timeline tab
    stays. One pull request, one commit per step: (1) the API model and its Python
    tests; (2) the page drawing the graph and the card column, read-only; (3) expand and
    collapse; (4) the overlay: details, edit, delete, switch; (5) adding through "(+)";
    (6) ⚡ and the trigger arrows on focus; (7) Help tab, SPEC, IMPLEMENTATION_STATUS.
    The layout is a pure JavaScript function, tested with `node --test` (Node is
    already used to render the Mermaid diagrams).

## Implementation notes (2026-12-01)
- Settled while building: the main and person timelines start expanded (so a new item
  is visible at once), item cards collapsed. A collapsed card's Σ counts the items under
  it that are on; the Scenario header's Σ is the whole household. An item without a date
  in the horizon (e.g. a contribution room, a cost at the end of an asset kept past the
  horizon) sits in the "before" band with "no date in the horizon". A "(+)" is drawn
  under each branch's start node and in each header. Branches that end merge back where
  their end month begins; ones still running at the horizon end get an arrowhead.

## Amendment (2026-12-01): larger cards, colours, hover
Owner's requests after the first review:
- **Larger cards**: taller rows (40px) and cards up to 540px wide, narrower when the page
  leaves less room (not under 360px); 14px text. Later 20% larger again (owner's
  follow-up): card text 16.8px (dates 15.6px), card and header icons 19px, cards 430-650px
  wide, headers 58px tall and timeline groups at least 156px wide. Then (owner's
  follow-up) icons 23px on cards and headers, rows 50px tall, and more room inside a
  card (14-16px side padding, wider gaps between its parts); a wider gap after the icon
  (about 14px on cards, 9px on headers) so it stands clear of the name. Then card and
  header text 10% smaller again (15.1px, dates 14px, header figure 13px), icons kept at
  23px; and each child card indented 14px per level under its main or person timeline,
  its right edge still in line with the others (owner's follow-up).
- **A line reaches its last one-off** (owner's report): a one-off drawn on a line after
  the line's last month (a house's sale and selling costs, in the month after it is
  last owned) was left hanging below the point where the line had already merged back;
  the line now runs on past the last one-off shown on it and merges back below it.
- **Grouping hint for an expanded card (owner's request)**: a bracket on the right of
  the card column: a vertical line in the card's colour, with a short tie from the right
  edge of the expanded card and of each of its shown children (a dot at each child).
  Brackets whose spans overlap get separate columns, 9px apart (owner's report:
  Dalcastle's and Tundra's lay on top of each other), assigned in order of their top so
  an enclosing group is left of the groups inside it; the space right of the cards grows
  with the number of columns. Tried
  first and dropped: a line through the middle of the card column, behind the cards,
  which ran behind unrelated cards when the children are far apart in time. The page
  uses the window's full width (not the site's 70rem) so timelines, cards and brackets
  fit side by side.
- **Each item timeline has its own colour** from a palette of 24, given in the model's
  tree order (so it does not change when cards are expanded or collapsed); the main and
  person timelines are dark grey, and a one-off takes the colour of the timeline it sits
  on. This replaces colours by item type, which repeated (every income green).
- **A card's border has its timeline's colour** (a thicker left edge).
- **Hovering a card highlights its connector** to the timeline (solid, in the timeline's
  colour) and its node.
- **And the reverse** (owner's request): hovering a node highlights its connector and its
  card; clicking a node opens its card in the overlay.
- **The overlay's border has its card's colour** (owner's request; grey for the Scenario
  and person headers), also when it is opened from a timeline's "(+)".
- **An icon per item type** (owner's request, on trial: may be rolled back after review):
  cards, timeline headers and the overlay's title show the item type's icon (Material
  Design Icons 7.4.47, Apache-2.0, inlined in `web/static/tb_icons.js`); a type without
  one shows a dot. Icon colours are the same on every card, by what the item does
  (owner's follow-up): money in green (income, pension, associated income and one-offs,
  withdrawal, sale), money out red (expenses, associated expenses and costs, mortgage and
  its payments, improvement), accounts and limits blue, assets brown, events amber,
  people and settings grey.
- **Linked items as mini-cards in the overlay** (owner's request): each item under the
  card, and each trigger on it, is a small card with its icon, name and figure, bordered
  in its timeline's colour; clicking one opens its card in the overlay in place of the
  current one (a trigger's mini-card opens the item at its other end).
  A "Belongs to" mini-card opens what the card belongs to (its host item, its person, or
  the Scenario card for the household), so the overlay can be walked down and back up
  (owner's follow-up); the model's cards carry `parent` for it.
  The mini-cards are listed under "Belongs to", "Linked" and "Triggers" headings in a
  grid; all of them in one overlay have the same size, the width of the widest one's
  contents (at most the overlay's), with the name on the left and the figure on the right
  (owner's follow-up).
- **The ticks switch items** (owner's request): the ✓ / ☐ on a card and on each
  mini-card in the overlay switches that item on or off (ADR-0064) without opening it; a
  trigger's mini-card switches the trigger. After a switch made in the overlay (also its
  own checkbox), the page comes back with the same overlay open.
- **Switched-off items leave the timelines** (owner's decision 2026-12-01): a switched-off
  item, and everything under it, keeps its card (with its tick, to switch it back on) but
  gets no line, node, connector, "(+)" or column. A "Show switched-off items on the
  timelines" checkbox at the top draws them again, greyed; the choice is kept in the tab
  (`wealthPlanner.tbShowOff`). Default: hidden.
- **A trigger's arrow ends where the branch merges back** (owner's request): an arrow to
  an item's end (e.g. "ends at retirement") points at the spot where that item's branch
  joins its parent's line, not at the bottom of the branch; a branch still running at
  the horizon end keeps its bottom. Starts still point at the item's node. The arrow
  leaves the event's node to the left (owner's follow-up) and comes into its target from
  the side facing the node in a long, even curve (its reach grows with the distance), so
  a target far to the left gets no overshoot and sharp hook (owner's report).
- **Each timeline has a tooltip** (owner's request): its item, type, dates and what it
  belongs to; for the main and person timelines, whose they are. First a plain
  browser tooltip; replaced by the page's own (owner's follow-up: the browser's delay
  cannot be shortened), shown at once next to the pointer with the item's icon, on an
  invisible stroke as wide as a column
  (20px; owner's follow-up), so neighbouring lines' hover areas meet without gaps. Clicking
  a timeline (the same area) opens its card in the overlay: an item's branch its item,
  a person's line the person card, the main line the Scenario card (owner's follow-up).
- **Fix: order within a month** (owner's report: items starting at retirement looked as
  if they came before it). Within one month, one-off events come first, then the starts
  of lines, then one-offs on a line that starts that month (e.g. a cost at a purchase);
  so a pension or expense starting at retirement is drawn under the retirement, and a
  salary ending at retirement merges back above it.

## Alternatives considered
- **Time axis** strictly to scale (cards on leader lines; busy years crowd), or one row
  per month as the Timeline tab's graph (no year scale).
- **Adds**: incomes, pensions and accounts on the main timeline with an owner field; or
  every type offered on every "(+)".
- **Branches** only for items that can hold others, or for every item including
  one-offs.
- **Cards** beside each node (wide graph), or name labels with the card on hover.
- **Collapse** showing only the card's own figure, or only folding lines while the
  children's cards stay.
- **Overlay** as a docked side panel, or "(+)" as a drop-down with inline forms.
- **Triggers** always drawn as arrows (as the Timeline tab), or ⚡ only.
- **Items before the horizon** drawn at its first row, without a band.
- **Server-side layout** for the set of expanded cards sent with each request
  (consistent with ADR-0069, testable in Python; a round trip per expand or collapse).
- **Replacing the Timeline tab**; or one pull request per step with the tab hidden
  until adding works.

## Consequences
- A third builder over the same scenario, API commands and forms; the scenario, the
  engine and the golden suite are unchanged.
- The API gains a builder view for the timeline (the model the page draws); its
  estimates are those of the card view, so the two builders show the same figures.
- The first page whose layout runs in the browser: a JavaScript layout module with its
  own tests (`node --test`), which the gates will have to include.
- The card view's building blocks (forms in `<template>`s, the refused-form reopening,
  the open-state memory) are reused by the overlay; `web.js` gains the dialog.

## Amendment (2026-12-02): it is the Timeline tab; review clean-up
- **The Timeline tab** (owner's decision, amending decision 10): the old read-only
  Timeline tab (ADR-0066's graph and time axis) is removed and this builder takes its
  place, as "Timeline" at `/timeline` (it was "Builder (timeline)" at
  `/timeline-builder`). Its API view keeps its name, `POST /api/view/timeline-builder`.
- **Review of the PR** (owner's request: one sub-agent for dead or redundant code, one
  for quality and consistency), each batch its own commit:
  1. dead and redundant code removed (unused layout outputs, a sessionStorage helper,
     id maps instead of searches in loops, merged CSS rules);
  2. quality fixes: a file whose items host each other in a loop gets an error answer
     instead of a server error; only drawn items host others; ticks and ▸/▾ are
     buttons, cards and headers take keyboard focus (Enter/Space open them, focus shows
     the trigger arrows as hover does); no button inside a button in the mini-cards;
     stale expanded state is pruned; the page redraws on resize; more tests, including
     `web/js_tests/tb_page.test.js`;
  3. one card title line (`_items.html` `card_title`) shared by the card view and this
     overlay.
- Found, not changed here: the engine itself recurses without end on such a loop of
  hosts (also on Run); validation does not reject it. Filed as issue #18.

## Amendment (2026-12-02): the card's left edge expands it
Owner's report: the ▸/▾ toggle sat right next to the on/off tick and was easy to hit
instead of it. A card's left edge is now an 18px strip in its timeline's colour; on a
card with children it is the expand / collapse button, showing ▸ / ▾. The separate
toggle on the card is gone; timeline headers keep their ▸ / ▾.

## Amendment (2026-12-02): minimalist review — findings and decisions (for the owner's review)
A last adversarial review at the owner's request, by a "minimalist" reviewer: every line,
field and element must earn its place; owner-requested features were not questioned,
only how they are built. All changes below are in one commit, so they can be rolled
back together. **Status of each decision: pending the owner's review.**

| ID | Finding | Decision | Why |
|---|---|---|---|
| M-1 | The overlay shown and the one to reopen were kept in two sessionStorage keys behind a never-throwing wrapper, though web.js swaps only `<main>` and page variables survive | **Done**: two page variables; the wrapper is gone (the app needs sessionStorage anyway) | Less state, nothing lost: a refused form or a switch still brings the overlay back |
| M-2 | "⚡" was put on the dates by splitting the server's formatted text on " → " in the browser | **Done**: the server writes "⚡" into `dates` (`_dates`); `withTriggers` and its test removed | One place, no dependence on the arrow text |
| M-3 | Triggers carried `from` / `to` months; the page only needed "does it fire on the event's end" | **Done**: one boolean `onEnd` replaces both | Two fields and a helper less |
| M-4 | The model repeated fields: timelines' `name` / `type`, nodes' `before` (= no month), item cards' empty `fact` | **Done**: removed (the band is "no month"; facts only on the Scenario and person cards). `card` on timelines, `head` and `off` kept: they are read | Smaller model, same picture |
| M-5 | The page asks the API twice (card view and timeline view) and converts the totals back to Decimal for the template (`tb_total`, `client.call(convert=False)`) | **Not done** | Two calls are what ADR-0069 allows; folding the card view into the timeline view would widen its API answer; `tb_total` is five lines. Revisit if the page is slow |
| M-6 | The "(+)" panel repeats the overlay's add buttons and the "who is the parent" choice was written twice | **Partly done**: one `card_adders` macro; the separate "(+)" panel stays | Decision 6 asks for a panel with only the adds |
| M-7 | Mini-cards are written by the template and finished by the script | **Not done** | The overlay stays server HTML like the card view's; the script only decorates |
| M-8 | Two near-identical expand buttons (the card's left edge, the header's ▸/▾) | **Done**: one `expander` helper | Same behaviour, one place |
| M-9 | The cards' width limits lived in the layout's defaults and were passed through to the page | **Done**: `CARD_MIN` / `CARD_MAX` in tb_page.js; the layout returns only geometry (`yMonth` stays, for the tests) | The layout knows rows and columns, the page knows cards |
| M-10 | The card width follows the window, which needs a resize handler | **Not done** | The owner asked for cards that narrow when the page leaves less room |
| M-11 | A person's own item types and the main timeline's adds were hard-coded beside the schema | **Done**: `persons.owned_types()` and the schema's head adds (so a jurisdiction's own types follow) | One source of truth |
| M-12 | Contribution room and limit icons had identical path data | **Done**: an alias. The icon's `<title>` stays: it is the hover hint for sighted users, `aria-label` serves screen readers | |
| M-13 | Repeated CSS (`#999` for off things in three rules), a history comment | **Done**: merged; comment dropped | |
| M-14 | The API's catch of endless recursion is a stopgap | **Done**: commented as such, pointing at issue #18 | Remove it when validation rejects loops of hosts |
| K-1 | Overlapping brackets' column assignment | Kept | The owner's report needs it; no simpler correct version |
| K-2 | Two SVG elements per timeline (line + wide hover stroke) | Kept | One element cannot be both thin and easy to hover |
| K-3 | The timeline scripts and CSS load on every page | Kept | web.js swaps only `<main>`, so scripts inside a page would not run |

Also fixed while checking: the icon in the "(+)" panel's title sat on its own line; it now
sits in the title.

## Amendment (2026-12-02): drawn on the server (decision 9 reversed)
The owner asked to follow the app's earlier approach (ADR-0069: pages built by the
server) and keep as little JavaScript as reasonable; this replaces decision 9 ("the
browser lays out and draws"). One commit, so it can be rolled back if the owner's review
finds it unacceptable.
- **Measured first** (owner's scenario, 89 items): building the Timeline page takes about
  760 ms on the server, 520 ms of it one engine run inside the timeline model (to find
  where mortgages are paid off); the sample scenario about 70 ms. A full rebuild on every
  expand or collapse would lag.
- **Owner's choice (option 1 of three):** the page keeps the model; expanding or
  collapsing a card (or showing switched-off lines) posts the model back with the view
  state to `POST /timeline/draw`, which only lays out and draws: about 11 ms, no engine
  run. A fingerprint of the scenario guards the posted model; a stale one is rebuilt.
  Options not taken: estimating mortgage ends without the engine (faster pages, less
  exact); keeping expand/collapse in the browser (more script).
- **What moved to the server:** the layout (`web/timeline_view.py`, a port of the former
  `tb_layout.js`, its tests ported to Python), the SVG and HTML drawing
  (`templates/_timeline.html`: timelines, nodes, connectors, headers, cards, brackets,
  trigger arrows), the icons (`web/icons.py`, drawn once as an SVG sprite and used with
  `<use>`), the overlay's mini-cards (icon, figure, colour, on/off tick), the ticks (plain
  forms), "⚡" and the figures. The cards' width now follows the page by CSS (`clamp`), so
  the resize handler is gone; the brackets sit beside the card column in HTML.
- **What stays in the browser** (`web/static/tb_page.js`, about 150 lines, from about 830):
  the overlay (open, close, reopen after a switch or a refused form), hover and focus
  highlights and showing the pre-drawn trigger arrows, the instant tooltip, sizing the
  mini-cards to the widest, and the redraw request. `tb_layout.js`, `tb_icons.js` and
  the JavaScript tests are removed, and so is the `node --test` gate (README, CI).
- **Costs:** an expand or collapse is a round trip (about 11 ms on the server, plus the
  network) instead of instant; the page is larger (the overlay's mini-cards are built in
  full: about 660 KB for the 89-item scenario, from about 390 KB).

