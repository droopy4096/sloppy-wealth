# Getting started

Sloppy Wealth is a ballpark calculator for a household's big financial questions: buy or
lease, rent or buy, when a house breaks even, when you can retire. You describe your
household as a set of items (incomes, expenses, accounts, properties, mortgages, vehicles,
pensions) and the app plays them forward month by month over the years you choose.

## Run it
You need Python 3. From a copy of the repository:

```
cd webapp
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # once
.venv/bin/python app.py
```

Then open http://127.0.0.1:5000 in your browser.

## Your data stays with you
The scenario you build lives in your browser tab while you work. **Save** (in the top
menu) downloads it as a JSON file, which you can **Load** again later, compare with
another, or share. The app keeps nothing: there are no accounts and no database. The
tab's copy is gone once the tab is closed, so save before you close it; the app warns you
about unsaved changes.

## The menu
| Item | What it does |
|---|---|
| Canada / United States | The scenario's jurisdiction: tax rules, account types and limits. Click it to change it in the scenario's settings. |
| **New** | Start an empty scenario, choosing its jurisdiction. |
| **Save** | Download the scenario as a JSON file. |
| **Load** | Open a saved scenario file. |
| **Builder** | Build and edit your scenario. Three modes, as tabs at the top of the page; the Builder tab opens the one you used last. **Classic**: your scenario as cards, grouped by person and by category. **Timeline**: the items on their timelines: the household's, each person's, and a branch for each item that lasts, with a one-line card for each. **Advanced**: the same items as one list, with all the "add" forms grouped by category. Every item has the icon of its type and the colour of its timeline in all three. |
| **Run** | The month-by-month results: cash, investments, property and vehicles, debts and net worth, also in today's dollars. Open **Charts** above the table for net worth over time and what it is made of. |
| **Compare** | Run two saved scenarios side by side. |
| **Help** | This guide. |

## Building a scenario
- **Settings.** Open the **Scenario** card (under **Household**) to set the name, the
  horizon (first and last month), the opening cash, tax rates and inflation, and whose
  dollars the "today's dollars" figures are in.
- **Adding.** Each category and card has **+ Add** buttons for the items that belong
  there: a vehicle's insurance is added on the vehicle's card, so it is tied to it.
- **Icons on a card.** **+** shows what can be added to it, the green pencil edits it, the
  red bin deletes it (with everything tied to it, after asking).
- **Switching on and off.** The checkmark at the left of a card or row switches the item
  off, and everything tied to it follows. Switched-off items stay in the scenario, so you
  can compare setups by switching them back on: no need to delete anything.
- **Estimates.** Cards show a greyed figure per month, a quick estimate from the item's
  own amounts. **Run** gives the exact figures.
- **On the timeline.** **Builder** → **Timeline** shows time running down the page, with a
  mark every 5 years. The household's timeline is on the left, then one per person; an
  item that lasts (an income, a house, a mortgage, an account) branches off the timeline
  it belongs to, and a one-off item (a retirement, a sale) is a diamond on it. Items
  that started before the plan's first month are in the "before" band at the top. Each
  item has a one-line card on the right: its checkmark, its figure and its dates (⚡ marks
  a date set by a trigger; hover the card to see the trigger's arrow).
  - **The coloured left edge of a card** (with ▸ / ▾ on it) shows or hides what belongs
    to that item; **▸ / ▾** on a timeline's name at the top does the same for a whole
    person or the household. While hidden, the card shows **Σ**, the total of the item and
    everything under it.
  - **+** on a timeline adds an item there: on a person's, an income, a pension, an
    account or their retirement; on the household's, a person, a house, a vehicle or an
    expense; on an item's branch, what belongs to it (a mortgage on a house, a bonus on
    an income). A branch has a **+** where it starts and one where it ends: a trigger
    added there happens when the item starts or ends, and you choose what starts or
    ends then (e.g. at the end of a mortgage, a savings contribution starts). The
    **triggered by…** button in a card's **+ Add** works the other way round: another
    item's date sets this card's start or end. A one-off such as a retirement has its **+** inside
    its diamond; in a card's details, **triggers…** adds a trigger the card fires.
  - **Click a card**, a line, or a timeline's name at the top for everything about it in a
    window over the page: its details, edit, delete, switch it off, or add to it. What it
    belongs to, what belongs to it and its triggers are small cards there: click one to
    go to it. **Esc** closes it.
  - **✓ / ☐** on a card, or on a small card in that window, switches the item on or off
    straight away. A switched-off item keeps its card but its line is not drawn; tick
    **Show switched-off items on the timelines** at the top to see those lines, greyed.

## Calculators
The purple chart icon opens a calculator for that item:

- **Property: break-even and rent equivalent.** Each month, what a sale would bring
  (after selling costs, the mortgage and its early-closure penalty) against everything
  paid for the property, and the rent that would have cost the same. Open **Charts** for
  two drawings: net proceeds against invested (a dot where owning breaks even) and the
  rent equivalent per month. Hover a chart for every value in that month.
- **Vehicle: cost of ownership.** Each month, everything paid for the vehicle so far, less
  its value, per month owned.

## Tutorials
Step by step, with screenshots and an example scenario to load:

- [Lease or buy a vehicle](vehicle-lease-or-own.md): would it be cheaper to lease a vehicle
  than to keep and maintain one for 20 years?
- [When a house breaks even](house-break-even.md): when can I sell the house without losing
  the money I put into buying and maintaining it?
- [Vehicle cost of ownership](vehicle-cost-of-ownership.md): what a car bought with a loan
  really costs per month, with and without fuel.
- [When can I retire](retirement.md): when can I retire with an income of $NNN in today's
  dollars, living on an RRSP and CPP?

More are coming, one for each question in the project's README.

## Good to know
- It is a ballpark: as good as the figures you enter. Amounts are rounded to cents and
  the model is simple on purpose.
- It understands Canadian and US accounts and taxes (RRSP, TFSA, RESP; 401(k), IRA, HSA).
  Other countries may lack features they need.
