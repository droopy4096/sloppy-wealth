# ADR-0075: The Timeline tab: building the scenario on its timelines

- **Status:** Proposed (design agreed 2026-12-01, Q-52; implemented on `feature/timeline-builder`)
- **Date:** 2026-12-01 (last revised 2026-12-02)
- **Relates to:** ADR-0066 (timeline model), ADR-0070 (builder cards), ADR-0069 (pages as an
  API client), ADR-0061 (persons), ADR-0064 (on/off), ADR-0065 (triggers)

## Context
The scenario could be built as cards (ADR-0070) or as a flat list, and only viewed as a
timeline (ADR-0066). The owner asked for a builder that is the timeline itself: the
household's and each person's timeline, items added onto them, each item a node with a
compact card, full details and editing in an overlay.

## Decision
1. **The Timeline tab** (`/timeline`) is this builder; it replaces ADR-0066's read-only
   drawings. The timeline model (`timeline.py`, `POST /api/timeline`) stays as its base.
2. **Time runs down, elastic.** Rows in time order with a mark every 5 years; a year
   stretches to fit its cards and an empty year shrinks to its mark (not to scale). A
   "before" band at the top holds items that start before the horizon or have no date in
   it (the card shows the real date). Within a month: one-off events first, then the
   starts of items that last, then one-offs on an item that starts that month.
3. **Timelines.** The main (household) timeline, then one per person; their headers are
   the Scenario card and the person cards. Every item that lasts is a branch off what it
   belongs to (its host, else its person for a person's own types, else the household)
   and merges back after its last month, or after the last one-off drawn on it (e.g. a
   sale); one-off items are diamonds on their parent's line. A branch takes the first
   free column right of its parent's, so lines and cards never overlap. Each item
   timeline has its own colour (24-colour palette, in tree order); main and persons are
   grey.
4. **Cards.** One line per item in a column right of the timelines, on its node's row,
   joined to it by a faint connector; child cards indented 14px per level, right edges
   in line. A card shows its left edge in its timeline's colour (the expand / collapse
   handle, ▸ / ▾, when it has children), the on/off tick, the item type's icon, the name,
   the card view's monthly estimate and the dates ("⚡" on a date a trigger sets).
   Width follows the page (430–650px). An expanded card and its shown children are tied
   together by a bracket right of the cards; overlapping brackets get their own columns.
5. **Collapse.** A collapsed card hides everything under it and shows "Σ", the monthly
   total of the item and the items under it that are on. Main and person timelines start
   expanded, item cards collapsed; the state is kept in the tab.
6. **Adding.** Each timeline has a "(+)" (under a branch's start, in each header) that
   offers what that place adds, as the card view does (`schema.py` `HEAD_ADDS`,
   `CARD_ADDS`): on the main timeline persons, properties, vehicles, expenses, cash
   balances; on a person's their retirement, incomes, pensions, accounts, contribution
   room; on an item what its card adds. The chosen form has the owner or parent filled in.
7. **Overlay.** Clicking a card, node, line or header opens a modal with the card view's
   details, switch, edit, delete and "+ Add" buttons, bordered in the card's colour. What
   the card belongs to, its linked items and its triggers are mini-cards (icon, name,
   figure, tick) of one size; clicking one opens that card instead. A switch made in the
   overlay, or a refused form, brings it back open.
8. **Triggers.** "⚡" on the dates they set; a trigger's arrow is shown while one of its
   two cards is hovered, focused or open: from the event's node (or its end, when it
   fires on it) to the start or end it sets, an end being where the branch merges back.
9. **On/off.** The tick on a card or mini-card switches the item at once. A switched-off
   item keeps its card but loses its line, node and column, unless "Show switched-off
   items on the timelines" is ticked.
10. **Hover.** Hovering or focusing a card or node highlights both and the connector
    between them; hovering a line shows a tooltip at once (item, type, dates, what it
    belongs to, with its icon). Cards, headers and "(+)" take keyboard focus.
11. **Built on the server** (ADR-0069). The API's view `POST /api/view/timeline-builder`
    (`timeline_builder.py`) gives the model: timelines, nodes, cards with estimates and
    totals, triggers. The web module lays it out and draws it (`web/timeline_view.py`,
    `templates/_timeline.html`; the icons are the original SVG files in
    `web/static/icons/`, mapped to item types in `web/icons.py`). The page carries the model;
    expanding or collapsing posts it back with the view state to `POST /timeline/draw`,
    which redraws without an engine run (a scenario fingerprint guards the posted model).
    `web/static/tb_page.js` only opens the overlay, shows highlights, arrows and the
    tooltip, and asks for redraws.

## Alternatives considered
- **The browser lays out and draws** (instant expand/collapse): tried first; about 830
  lines of JavaScript with their own tests. Replaced by drawing on the server.
- **A full page rebuild per expand/collapse**: about 760 ms for an 89-item scenario, most
  of it an engine run in the timeline model; hence the posted-back model.
- **A time axis to scale** (busy years crowd), or **one row per month** (no year scale).
- **Colours by item type** (repeat side by side); **a line through the middle of the
  card column** to group children (runs behind unrelated cards); **a separate ▸ / ▾**
  next to the tick (easy to miss-hit).
- **Keeping the read-only Timeline tab** beside this builder.

## Consequences
- A third builder over the same scenario, API commands and forms; the engine, the
  scenario format and the golden suite are unchanged.
- An expand or collapse is a round trip (about 11 ms on the server); every edit rebuilds
  the page (about 760 ms for 89 items).
- The page carries every card's overlay: about 660 KB for 89 items.
- Items whose hosts loop make the engine recurse without end (issue #18); the timeline
  view answers with an error instead of failing until validation rejects them.
