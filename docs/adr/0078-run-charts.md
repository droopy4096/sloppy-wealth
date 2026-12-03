# ADR-0078: Optional charts on the net worth (Run) and break-even pages

- **Status:** Proposed (owner's decision 2026-12-02: option 1, two charts on each page)
- **Date:** 2026-12-02
- **Relates to:** ADR-0073 (property break-even), ADR-0069 (pages as an API client),
  ADR-0075 (drawing on the server)

## Context
The Run page (net worth by month) and the property break-even page are tables of up to
several hundred rows. The app drew no charts.

## Decision
1. **Optional**: each page has a **Charts** section above the table, closed by default;
   whether it is open is kept for the browser tab (like the builder's cards). The tables
   stay as they are and are the charts' table view.
2. **Run page, two charts**: **Net worth** (nominal and in today's dollars, two lines)
   and **What it is made of** (cash, investments and property & vehicles stacked, debts
   below zero).
3. **Break-even page (per property), two charts**: **Net proceeds and invested** (net
   proceeds against the invested amount, owner costs and all costs; a dot on the net
   proceeds line at the month each variant breaks even) and **Rent equivalent per month**
   (owner costs and all costs), from the 12th month owned: in the first months one-off
   costs spread over a few months swing it too widely to read (stated under the chart).
4. **Drawn on the server as SVG** (`web/charts.py`, `templates/_charts.html`), with no
   JavaScript and no charting library: a crosshair and a readout of every series at the
   month under the pointer are CSS (`:hover` on a column of the drawing). Pages stay
   gzip-compressed, which absorbs the repeated markup.
5. **Look**: the dataviz method's palette slots 1-4 (blue, orange, aqua, yellow; the
   validator passes them, with the usual relief for the light slots: legend, readout and
   the table), 2px lines, hairline solid grid, a legend always, direct labels at the line
   ends where they do not collide, text in ink not in the series colour. The app has
   only a light theme, so only the light values are defined.

## Alternatives considered
- **A JavaScript charting library**: one more dependency and script for four charts;
  against the server-side direction (ADR-0069).
- **One chart per page**: smaller, but loses the breakdown and the rent equivalent.
- **A fuller set** (gain over time, per-holding lines): more to read and build.

## Consequences
- The pages carry the drawing even while the charts are closed: for a 437-month run
  about 270 KB raw, 33 KB compressed, on a page of about 500 KB (67 KB compressed); the
  break-even page about 220 KB, 17 KB compressed. The hover columns are about two thirds
  of it, so they are capped at 140 per chart (a month each, or every few months; each at
  least 4px wide).
- Four drawings from one small module; a fifth is a function that returns a spec.
