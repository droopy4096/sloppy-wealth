# ADR-0076: Icons and colours in the card and flat builders

- **Status:** Proposed (owner's decision 2026-12-02)
- **Date:** 2026-12-02
- **Relates to:** ADR-0075 (Timeline tab: icons, colours), ADR-0070 (builder cards and the
  flat builder), ADR-0069 (pages as an API client)

## Context
The Timeline tab (ADR-0075) shows every item with the icon of its type and the colour of
its timeline. The card builder and the flat builder drew plain items, so the same item
looked different on each tab.

## Decision
1. **One look on all tabs.** An item has the same icon (by type, `web/icons.py`, the
   files in `web/static/icons/`) and the same colour on the Timeline, the card builder
   and the flat builder.
2. **The colour is the item's timeline colour** (ADR-0075: each item timeline its own,
   in tree order; one-offs their line's; the Scenario and person cards, and triggers,
   grey). The card and flat pages ask for the timeline model
   (`POST /api/view/timeline-builder`, the same request the Timeline tab makes) and use
   `timeline_view.colours`, so the colours cannot drift apart. If that model cannot be
   made, the items are grey; the page still works.
3. **Card builder.** A card has its icon before its name and its border in the item's
   colour; its left edge is a tab in that colour that expands and collapses it (▸ / ▾,
   as on the Timeline tab; the browser's triangle is hidden), away from the on/off
   tick. The Scenario and person cards keep their own look and get the icon. A category's
   cards sit on a grid of equal columns (as many as fit, at least 19rem each), a row's
   cards equally tall; an open card takes the whole row (owner's request 2026-12-02). A linked item in a card's table has its icon and a left edge in its
   colour.
4. **Flat builder.** Kept as it was (it is a dense table): the type's icon beside the type
   and a left edge in the item's colour on the row; nothing else changes.

## Alternatives considered
- **Colour by category or type group**: no extra request, but it does not match the
  Timeline tab and neighbouring cards look alike.
- **Icons only**: cheapest, but loses the "which timeline is this" cue.

## Consequences
- The card and flat pages make one more API call (the timeline model; about 11 ms).
- Colours follow the timeline's tree order, so adding an item can change the colours of
  items after it, on every tab alike.
