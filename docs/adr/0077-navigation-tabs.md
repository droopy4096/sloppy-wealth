# ADR-0077: Navigation as tabs; one Builder tab with three modes

- **Status:** Proposed (owner's decision 2026-12-02)
- **Date:** 2026-12-02
- **Relates to:** ADR-0070 (card and flat builders), ADR-0075 (Timeline tab), ADR-0076
  (icons and colours), ADR-0069 (pages as an API client)

## Context
The menu listed the three ways of building a scenario (cards, flat list, timeline) as
three separate items between the other pages, in no particular order.

## Decision
1. **The top menu is a row of tabs**, in this order: **New, Save, Load, Builder, Run,
   Compare, Help**. The current page's tab is highlighted. The jurisdiction badge stays
   at the left; Save is an action (it downloads the file), not a page.
2. **One Builder tab, three modes**, shown as a second row of tabs inside the page:
   **Classic** (the cards, `/`), **Timeline** (`/timeline`) and **Advanced** (the flat
   list, `/flat`), in that order (owner's amendment 2026-12-02: first Classic, Advanced,
   Timeline). The Builder tab is highlighted on all three.
3. **The Builder tab opens the mode last used in this browser tab** (Classic the first
   time). It is kept in the tab's `sessionStorage` with the scenario, so it is gone when
   the tab is.
4. **URLs and views do not change**: the three modes keep their routes, so bookmarks and
   links keep working, and an action renders the mode it was sent from (ADR-0070).

## Alternatives considered
- **Always opening Classic**: predictable, but anyone who prefers the Timeline would click
  again each time they come back from Run.
- **Remembering the mode across browser sessions** (`localStorage`): the app keeps no
  state beyond the tab otherwise.
- **New routes** (`/builder/classic`...): churn for no gain.

## Consequences
- The sub-tab row is part of each mode's page (inside `<main>`, so it follows the swaps
  that web.js makes); the top row is outside it, so web.js marks the current tab after
  each swap.
- One place for what the old menu spread over three items.
