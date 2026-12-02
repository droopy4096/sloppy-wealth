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
   it (the card shows the real date); an "after" band at the bottom holds one-offs with
   no date in it that sit on an item's own line (e.g. selling costs of a house kept past
   the horizon), so they stay on that line. Within a month: one-off events first, then the
   starts of items that last, then one-offs on an item that starts that month.
3. **Timelines.** The main (household) timeline, then one per person; their headers are
   the Scenario card and the person cards. Every item that lasts is a branch off what it
   belongs to (its host, else its person for a person's own types, else the household)
   and merges back after its last month, or after the last one-off drawn on it (e.g. a
   sale); a branch curves off and back only where its parent's line exists (a
   contribution starting before its account opens starts at its own node); one-off
   items are diamonds on their parent's line. A branch takes the first
   free column (14px) right of its parent's in the fully expanded picture, so lines and
   cards never overlap (columns stay reserved when cards are collapsed; switched-off
   items get none). Each item
   timeline has its own colour (24-colour palette, in tree order); main and persons are
   grey.
4. **Cards.** One line per item in a column right of the timelines, on its node's row,
   joined to it by a faint connector; child cards indented 14px per level, right edges
   in line. A card shows its left edge in its timeline's colour (the expand / collapse
   handle, ▸ / ▾, when it has children), the on/off tick, the item type's icon, the name,
   the card view's monthly estimate and the dates ("⚡" on a date a trigger sets).
   Width follows the page (up to 650px); a narrow card puts its figure and dates on a
   second line under the name. An expanded card and its shown children are tied
   together by a bracket right of the cards; overlapping brackets get their own columns.
5. **Collapse.** A collapsed card hides everything under it and shows "Σ", the monthly
   total of the item and the items under it that are on. Main and person timelines start
   expanded, item cards collapsed; the state is kept in the tab.
6. **Adding.** Each timeline has a "(+)" (under a branch's start, in each header) that
   offers what that place adds, as the card view does (`schema.py` `HEAD_ADDS`,
   `CARD_ADDS`): on the main timeline persons, properties, vehicles, expenses, cash
   balances; on a person's their retirement, incomes, pensions, accounts, contribution
   room; on an item what its card adds. The chosen form has the owner or parent filled in.
   A "(+)" on a line is a point in time on it, and a trigger added there fires at that
   point: the "(+)" under a branch's start adds a trigger whose event is that item's start,
   a second "(+)" where a branch ends (it merges back or stops) one whose event is that
   item's end; the target and action are chosen. A one-off that can fire a trigger (a
   retirement, a sale: an item with a date) has its "(+)" inside its diamond, drawn
   larger, for a trigger fired on its date. The card's overlay offers the same as
   "This item triggers…" (one-offs), "triggers at its start…" / "…at its end…"
   (items that last; the end only if it is in the horizon); its "+ Add" trigger reads
   "triggered by…" (here and in the card view), a "(+)"'s "triggers…". (The card overlay's "+ Add" trigger sets
   the card's own date from another item: the card is the target.) Decided 2026-12-02:
   before, the line's "(+)" also made the item the target, the same as the overlay.
7. **Overlay.** Clicking a card, node, line or header opens a modal with the card view's
   details, switch, edit, delete and "+ Add" buttons, bordered in the card's colour. What
   the card belongs to, its linked items and its triggers ("Triggered by": what sets its
   date; "Triggers": what it sets off) are mini-cards (icon, name,
   figure, tick) of one size; clicking one opens that card instead. A switch made in the
   overlay, or a refused form, brings it back open.
8. **Triggers.** "⚡" on the dates they set; a trigger's arrow is shown while one of its
   two cards is hovered, focused or open: from the event's node (or its end, when it
   fires on it) to the start or end it sets, an end being where the branch merges back.
9. **On/off.** The tick on a card or mini-card switches the item (a command: the page is
   drawn again). A switched-off item keeps its card but gets no line, node or column, so
   the graph stays compact, unless "Show switched-off items on the timelines" is ticked
   (which draws the page again).
10. **Hover.** Hovering or focusing a card or node highlights both and the connector
    between them; hovering a line shows a tooltip at once (a dot in the line's colour, the item's icon,
    type, dates and what it belongs to). Cards, headers and "(+)" take keyboard focus.
11. **Built on the server, toggled in the browser** (ADR-0069). The API's view
    `POST /api/view/timeline-builder` (`timeline_builder.py`) gives the model: timelines,
    nodes, cards with estimates and totals, triggers. The web module draws the fully
    expanded picture as rows (`web/timeline_view.py`, `templates/_timeline.html`; the
    icons are the original SVG files in `web/static/icons/`, mapped to item types in
    `web/icons.py`): each row carries its own pieces of every line, branch, merge, node,
    connector and bracket, tagged with the items they sit under. Expanding and collapsing
    only hide or show tagged pieces, so a hidden row takes no room and needs no request;
    the server draws again only after a command (add, edit, delete, switch) or when
    switched-off lines are shown or hidden. The view state is kept in the tab and sent
    with every page, so the server draws it the same way. `web/static/tb_page.js` hides and shows,
    draws a trigger's arrow from where its ends are on the page, finds the line under
    the pointer, and runs the overlay. Pages are gzip-compressed (the rows repeat a lot).

## Alternatives considered
- **The browser lays out and draws**: tried first; about 830 lines of JavaScript with
  their own tests. Replaced by drawing on the server.
- **A redraw from the server per expand/collapse** (posting the model back, about 11 ms
  plus the network; a full page rebuild is about 760 ms for 89 items): tried; replaced
  by toggling pre-drawn rows, which needs no request but keeps the columns of the fully
  expanded picture.
- **A time axis to scale** (busy years crowd), or **one row per month** (no year scale).
- **Colours by item type** (repeat side by side); **a line through the middle of the
  card column** to group children (runs behind unrelated cards); **a separate ▸ / ▾**
  next to the tick (easy to miss-hit).
- **Keeping the read-only Timeline tab** beside this builder.

## Consequences
- A third builder over the same scenario, API commands and forms; the engine, the
  scenario format and the golden suite are unchanged.
- Expanding and collapsing are instant; every edit rebuilds the page (about 760 ms for
  89 items). The graph is as wide as the fully expanded picture.
- The page carries every row and every card's overlay: about 1 MB for 89 items, about
  70 KB gzip-compressed.
- Items whose hosts loop make the engine recurse without end (issue #18); the timeline
  view answers with an error instead of failing until validation rejects them.
