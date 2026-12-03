# Architecture and implementation guide

Condensed rules for extending the system (humans and AI agents). Statements describe the
current implementation; `(ADR-00NN)` points to the reasons. Working rules (branches, commits,
decisions) are in [CLAUDE.md](../CLAUDE.md); details in `webapp/state_machine/OBJECTS.md`,
`INTERFACES.md`, `webapp/SPEC.md`.

## 1. Purpose and scope
- A personal household-finance projection tool: plays one economic unit's finances forward
  month by month (income, expenses, accounts, properties, mortgages, vehicles, pensions, tax)
  and compares scenarios.
- It is a proof of concept (PoC iteration 2). Deterministic only: no randomness.
- Everything is optional input with neutral defaults (zero rates, no costs), except the
  "essential" fields of each item (ADR-0040). An implicit `cash` account always exists.
- Every request is self-contained; nothing is stored server-side (ADR-0003, ADR-0008).

## 2. Layering
```mermaid
flowchart TB
    B["Browser tab<br/>scenario in sessionStorage"]
    W["webapp/web/<br/>Flask + Jinja pages"]
    A["webapp/api.py<br/>blueprint /api"]
    E["webapp/state_machine/<br/>engine core"]
    B -->|"form posts + scenario JSON"| W
    W -->|"JSON via web/client.py"| A
    A -->|"calls"| E
```

- **Engine core** (`state_machine/`): platform-agnostic, stdlib only, no Flask, no UI or
  storage code. Data in (scenario dict), data out (JSON-shaped dicts) (ADR-0003).
- **Stateless**: an invocation takes the complete scenario and returns a result; nothing is
  kept between calls. The scenario lives in the browser tab's `sessionStorage` (ADR-0069,
  ADR-0008).
- `api.py` is the only part of the web app that imports the engine (plus `schema.py`,
  `timeline.py`, `timeline_builder.py`, which it serves). `web/` imports no engine module; it
  talks to the API only through `web/client.py` (`call`, `get`). Any page feature must
  be possible for another client through the API.
- Pages turn form text into JSON values (percent to fraction) in `web/pages.py`; the engine
  and API take only JSON values (ADR-0045).
- Every API reply carries `schemaVersion` (`ops.SCHEMA_VERSION`). Scenario changes are
  commands (`ops.py`): pure functions `scenario -> {scenario, ok, messages}`; a refused change
  returns the scenario unchanged with the message as data.
- Limits: request body over 1 MB gives HTTP 413; more than 1000 items (`ops.MAX_ITEMS`) or a
  horizon over 100 years (`ops.MAX_YEARS`) is refused with a message.
- Business rules never live in `web/` or Jinja templates: put them in `state_machine/`
  (`ops.py`, `views.py`) and expose them through the API.

### API endpoints (`webapp/api.py`, prefix `/api`)
| Endpoint | Use |
|---|---|
| `GET /schema`, `GET /new` | item-type schema (per jurisdiction); empty scenario |
| `POST /load`, `/validate`, `/settings` | upgrade and check; change settings |
| `POST /items/add`, `/items/update`, `/items/toggle`, `/items/delete` | item commands |
| `POST /run`, `/compare` | full detailed result echoing the scenario; scenario set |
| `POST /view/builder`, `/view/ledger`, `/view/break-even`, `/view/vehicle-cost`, `/view/timeline-builder`, `/timeline` | derived views |

## 3. Directory map
```
docs/adr/                 decisions (few, pruned; numbers never reused)
docs/user/, docs/dev/     user guide (Help tab) / developer guide, tutorials, reference
webapp/app.py             server: registers the API blueprint and the pages
webapp/api.py             JSON API (only engine-facing web code)
webapp/schema.py          form schema: FIELDS, HINTS, SELECTS, NEEDS, groups; describe(code)
webapp/timeline.py, timeline_builder.py   timeline models (served by the API)
webapp/web/               pages (pages.py), API client (client.py), charts.py, templates/, static/
webapp/SPEC.md            scenario JSON format and engine semantics (binding)
webapp/samples/           sample scenarios
webapp/build_docs.py      builds static/docs/ (Help tab, /docs/dev)
webapp/state_machine/
  api.py, engine.py       public facade: validate, simulate, run, run_detailed, upgrade
  compiler.py             @item_type, @scenario_setup, discover(), compile_scenario
  runner.py, clock.py     ScenarioRunner; clock.Order step numbers
  emitters.py, base.py    Emitter/Event/Schedule classes; Aggregate, Rule
  household.py, ledger.py Household (state), Ledger, tax accumulator
  holdings/ events/ flows/ rules/   item modules (auto-discovered)
  jurisdictions/<code>/   country plug-ins (ca/, us/)
  validation.py upgrade.py enabled.py triggers.py persons.py dates.py arith.py
  results.py              rows, holdings, ledger, tax, event log
  ops.py views.py cards.py break_even.py vehicle_cost.py   commands and derived views
  tests/ (+ golden/), tools/update_golden.py, fixtures/
```

## 4. Pipeline (one run)
```mermaid
flowchart TB
    U["upgrade<br/>older forms to current"]
    EN["enabled.active<br/>drop switched-off items"]
    T["triggers.resolve<br/>write trigger dates"]
    V["validate"]
    C["compiler.compile_scenario<br/>factories give emitters"]
    R["ScenarioRunner.run<br/>INITIAL, then each month"]
    S["results.assemble"]
    U --> EN --> T --> V --> C --> R --> S
```

- `upgrade` adds `jurisdiction: "CA"` if missing; `enabled.active` also drops everything
  referring to an off item; `prepare(env)` runs on each emitter after compiling.
- `run_detailed(scenario)` returns `{rows, holdings, ledger, tax, events}`; `run` returns rows;
  `simulate` returns the Household without validating or assembling.
- Validation accepts only what the scenario's jurisdiction offers.

## 5. Time model
- The step is one calendar month on real calendar dates (ADR-0007). The horizon is
  `{"start","end"}` dates, both months inclusive; only year and month are used.
- Months are integers `year*12 + month-1` (`dates.month_index`, `month_label`).
- Every date is absolute and independent. Linking one item's date to another's is done only
  by `trigger` items (section 11), never by anchoring.
- Moving many dates at once is tooling/ops, not an engine feature.

## 6. Money, rates, numbers
- Money is `decimal.Decimal`, never float; each movement is rounded half-even to 2 decimals
  (cents) when computed (`arith.money`); balances are sums of rounded movements (ADR-0009).
- Rates keep full precision; they are never rounded.
- Convert JSON values with `arith.D` (through `str`, never `Decimal(float)`). Never change the
  Decimal context or rearrange formula algebra copied from `arith.py` (last digits differ).
- In JSON, money and rates are strings; rates are fractions (`"0.0379"`). Only UIs show
  percentages (ADR-0045).
- Implausible rates are rejected by validation: interest, tax, selling cost 0 <= r < 1;
  appreciation, depreciation, indexing, inflation -1 < r < 1.
- Annual rates compound semi-annually into a monthly rate (`arith.monthly_rate`).
- Frequencies: `per` is `month`, `quarter` or `year`.

## 7. Holdings
- A **holding** is an `Aggregate` (`base.py`) with `kind` in `cash`, `property`, `vehicle`,
  `mortgage` (the only liability, `LIABILITIES`), `account`, `pension` (ADR-0011).
- Net worth = cash + investments (accounts, pensions) + assets (property, vehicle) - debts.
- Aggregates are created by events (never by factories) and stored by slot (item index).
- Holdings are aggregates: balances plus a ledger, not per-lot objects.
- Account types, tax treatment and limits come from the jurisdiction, not the core.
- An asset must state its value rate (0 only if explicit); real estate must state
  `sellingCostRate`. Carrying costs are expense items (`attachedTo`/associated items), not
  property fields (ADR-0040).

## 8. Events, emitters, ordering
- Everything that happens is an **event**; the Household changes only through events. A
  month is: for every emitter due in that month, in key order, `emit()` -> events ->
  `apply()` at once, follow-ups depth-first.
- **Emitters decide, events act**: `emit(month, household)` may read but never change state
  and emits nothing in months where nothing happens; amounts that depend on balances are
  computed in `Event.apply(household)`, which may return follow-up events.
- **Every balance change goes through `Household.move(kind, src, dst, amount, source)`**: it
  rounds, changes both balances (liability sign handled in `Aggregate`), writes one ledger
  line; zero amounts record nothing; `None` is outside the model.
- Emitter classes: `InitialEmitter` (order < 0, before month 1), `OneShotEmitter`,
  `RecurringEmitter` (window/schedule), `ModifierEmitter` (renewal, extraPayment, lumpSum on a
  mortgage; sale, improvement, marketAdjustment on an asset; placed at the host's slot),
  `ScenarioEmitter` (retirement, tax, results recorder; ordinal -1).
- Event classes: `LifecycleEvent`, `FlowEvent`, `ValuationEvent`, `StateEvent`.
```mermaid
flowchart TB
    M["Month starts"]
    K["Take next emitter due,<br/>in (order, ordinal, sub) order"]
    EM["emit(): decide, never change state"]
    AP["apply(): change Household via move()"]
    F["Follow-up events, depth-first"]
    X["CLOSE: results row"]
    M --> K --> EM --> AP
    AP --> F --> AP
    AP -->|"more emitters"| K
    AP -->|"none left"| X
```

- Order key `(order, ordinal, sub)`: `order` = `clock.Order` number (100 apart; any int between
  is allowed), `ordinal` = item index (holding slot; host slot for modifiers), `sub` breaks
  ties. A duplicate key raises at registration.

| Order | Step |
|---|---|
| INITIAL (-100) | holdings existing at the start |
| OPEN (0) | month opens (snapshots, tax reset); retirement; contribution room (+50) |
| INCOME, PENSION_PAY | income, pensions |
| ACQUIRE, IMPROVE, ADJUST, SELL, TRANSFER | purchase, loan advance, account opening; improvement; market adjustment; sale and payoff; one-off transfers |
| SERVICE_DEBT | mortgage interest, payments, renewal, prepayments |
| EXPENSE, MAINTAIN (reserved) | expenses |
| CONTRIBUTE, WITHDRAW | into and out of accounts and pensions |
| GROW, REVALUE_PENSIONS | appreciation, account return, pension revaluation |
| TAX | tax step (cash balance at +50) |
| CLOSE | results row and holding points |

- One item may compile to several emitters (e.g. property: purchase, appreciation, sale).
- **Rules** (`rules/`, base `Rule`) are calculators called by events: tax (`rules/tax.py`),
  indexing, capital gains, investment income. Rules hold no household state.
- Event log: every applied event is recorded (`household.events.records`) with its cause.

## 9. Indexing and real values
- A cash flow's amount is in dollars of its own start date (ADR-0013). Amounts are never
  rebased to the scenario start.
- Indexing: `none`, `inflation` (scenario `annualInflation`) or `custom` (`indexRate`). An
  indexed amount steps once a year on the anniversary of its start month:
  `money(base * (1+rate)^(whole years) / divisor)` (`arith.indexed`), recomputed from the base
  each time (rounding does not compound).
- Scenario `dollarsOf` (date, default horizon start) is the base date for inputs stated in
  base-date dollars (e.g. pensions) and for the real columns; a display-only
  dollars-of date never changes cash flows.

## 10. Persons and household
- A `person` item holds optional `effectiveTaxRate`, `retirementTaxRate` (blank = scenario's),
  `birthDate`. No persons means one implicit person (ADR-0061).
- Items with `owner`: income, accounts, pensions, owned jurisdiction items (contributionRoom
  in `Jurisdiction.owned_types`), retirement. Blank owner = first person. Contributions,
  withdrawals, transfers take their account's owner. Properties, mortgages, vehicles,
  expenses are household-level.
- Each person has own taxable income, tax rate (switching at their own retirement) and
  deduction pool; an account's `contributor` (spousal RRSP) takes the deduction.
- Tax is flat effective rates (no brackets); `household.tax_of(person)` gives the accumulator.
- `persons.py` holds the helpers (`owner_of`, `contributor_of`, `retirement_person`).
- Link fields (`property`, `mortgage`, `account`, `parent`, `event`, `target`, `owner`, ...)
  must name existing items; switching an item off or deleting it cascades to dependants
  (`enabled.py` `LINK_FIELDS`, `ops.delete_item`).

## 11. Triggers
- A `trigger` item `{event, target, action: start|end|startAndEnd, on: start|end}` writes the
  event item's date into the target (`triggers.resolve`, before validation); the engine
  otherwise sees plain dates (ADR-0065).
```mermaid
flowchart TB
    EV["Event item<br/>has a date"]
    TR["trigger item<br/>action: start / end / startAndEnd<br/>on: start / end"]
    TG["Target item<br/>start or end date written"]
    EN["Engine sees plain dates"]
    EV --> TR --> TG --> EN
```

- Each type's date field is in `triggers.START_FIELD`; recurring types in `RECURRING` (they
  also have `endDate`). `end` = last month is the month before the event; `startAndEnd` only
  in the event's month.
- Triggers chain (resolved in dependency order); a cycle is an error. A trigger is off if its
  event or target is off. Each applied trigger logs one event.
- Blank-start pensions and withdrawals start at their person's retirement (implicit).
- Items without a date field are listed in `timeline.SKIPPED`.

## 12. Results model (ADR-0053)
Three levels, all produced by `results.py` (`Recorder` at CLOSE):
1. **Rows** (per month): `month, cash, investments, assets, debts, assetsNetWorth, netWorth`,
   `realNetWorth`, `realAssetsNetWorth`, plus the jurisdiction's limit columns (`limits.remaining`).
2. **Holdings** (per holding and month): opening, closing, cost basis; liabilities add
   interest and principal paid.
3. **Ledger**: every movement `{month, kind, from, to, amount, source}`; any figure traces
   to ledger lines. Plus `tax` and the event log.
- Results state their assumptions (settings, defaults applied); a result is self-describing
  and can be saved or compared without its file (ADR-0069).
- Views derived from a result live in `views.py`, `break_even.py`, `vehicle_cost.py`.

## 13. Jurisdictions (ADR-0071)
- Everything country-specific is a package `state_machine/jurisdictions/<code>/` with a
  `Jurisdiction` subclass registered by `@jurisdiction("<ISO code>")`; auto-discovered. The
  core names no country, account type, tax flag or limit.
- Scenario field `jurisdiction` (ISO code); missing = `"CA"` (added by `upgrade`). Changing
  it is refused while items exist only in the current one.
- A jurisdiction declares: `account_types` (`AccountType(code, label, Treatment, short,
  fields)`), `item_types` (own, with `required`, `choice_fields`, `owned_types`,
  `validate_item`), `limits` (`ContributionLimits`: `cap`, `note_earned`, `note_withdrawal`,
  `remaining`, result `columns`), `labels`, and form data (`form_fields`, `legends`, `hints`,
  `selects`, `percent_fields`, `add_groups`, `head_adds`).
- `Treatment` = three flags `deductible`, `returns_taxed`, `withdrawal_taxed` (presets
  `DEFERRED`, `EXEMPT`, `TAXABLE`). Hooks `on_contribute`, `on_return`, `on_withdraw` do what
  the flags say; override only for special cases.
- Core code asks `household.jurisdiction` (hooks, limits, labels); `schema.describe(code)`
  merges the jurisdiction's types and wording and hides other countries'.
- Each package ships `sample.json` using every account type, and a golden set;
  `tests/test_conformance.py` checks every registered jurisdiction.

## 14. Scenario JSON, validation, schema
- Format: `webapp/SPEC.md` (binding). Top level: `schemaVersion`, `name`, `jurisdiction`,
  `horizon`, `openingCash`, tax rates, `annualInflation`, `incomeMode`, `dollarsOf`, `items`.
  Item: `type`, `id`, `name` plus its fields in SPEC key order; optional `enabled: false`.
- Money and rates are strings. Older forms are converted only in `upgrade.py`; the rest of
  the engine never sees them. Add a conversion there when a format changes.
- `validation.py` raises `ValueError` with a readable message naming the field. Three
  outcomes: missing essential field (error), implausible value (error), omitted optional
  field (neutral default). `REQUIRED` lists essentials per type.
- Raw JSON truthiness decides "given" (`item.get(x)`); keep it so results stay stable.
- `webapp/schema.py` drives every form and `GET /api/schema`: `FIELDS` (per type, in JSON key
  order), `HINTS`, `SELECTS`, `PERCENT_FIELDS`, `NEEDS` (parent type), `LINK_FIELD`,
  `FORM_GROUPS`, `ADD_GROUPS`, `CARD_ADDS`, `BLANK_SHOWN`. A jurisdiction adds to them.

## 15. How to ...
### Add an item type (core)
1. New module under `holdings/`, `events/`, `flows/` or `rules/` (auto-discovered): events
   (`apply` uses `household.move`) and a factory `@item_type("name")` returning emitters
   (`ctx.item`, `ctx.id`, `ctx.ordinal`, `ctx.env`); pick `Order` numbers; a holding is an
   `Aggregate` subclass created by a `LifecycleEvent`.
2. `validation.py`: required fields (`REQUIRED`) and checks.
3. `webapp/schema.py`: `FIELDS`, `HINTS`, `SELECTS`, `PERCENT_FIELDS`, `NEEDS`/`LINK_FIELD`
   if it has a parent, add groups.
4. Its date field in `triggers.START_FIELD` (or `timeline.SKIPPED` if it has none); recurring
   types also in `triggers.RECURRING`.
5. `webapp/SPEC.md` (format, semantics), tests (`state_machine/tests/`), a golden scenario if
   it changes results, `docs/IMPLEMENTATION_STATUS.md`, user/dev docs, rebuild docs.
6. Country-specific item? It belongs in the jurisdiction package instead.

### Add a jurisdiction
1. `state_machine/jurisdictions/<code>/__init__.py` with `@jurisdiction("<CODE>")`, `name`,
   `account_types`, `labels`, `legends`; optional `limits`, own `item_types`, form data.
2. `sample.json` using every account type, `"jurisdiction": "<CODE>"`; register its golden set
   (`update_golden.py --add`); run `tests/test_conformance.py` unchanged.
3. Nothing in the core is edited. Tutorials: `docs/dev/tutorials/new-jurisdiction.md`,
   `extend-jurisdiction.md`.

### Add a UI page or view step
1. Engine/derived data first: a function in `state_machine/` (`views.py` or a new module).
2. Expose it in `webapp/api.py` (`@api.post("/view/<name>")`, reply via `reply()`, errors as
   data), with a test in `test_api.py`.
3. Page in `webapp/web/pages.py`: read the posted scenario (`posted_scenario`), call
   `client.call(path, payload)`, render a template under `web/templates/`. No engine imports,
   no business rules, scenario always passed through the form post.
4. Add a nav entry in `base.html`; user docs in `docs/user/`.

### Add a command, rule or output column
- Command: pure function in `ops.py` + endpoint; returns `outcome(...)`.
- Rule: class in `rules/` deriving `Rule`, called from events.
- Result column: `results.row` (rows) or `holdings_list`; update `docs/dev/reference/outputs.md`.

## 16. Testing and gates
From `webapp/`, both must pass before any commit:
```
.venv/bin/python -m unittest -q test_engine test_keep_payment test_ui_emitters test_api test_timeline_builder test_docs
.venv/bin/python -m unittest discover -s state_machine/tests -t .
```
- **Golden suite** (`state_machine/tests/golden/`, `test_golden.py`) freezes results from
  iteration 1. An intended behaviour change: run `state_machine/tools/update_golden.py --check`,
  review every difference, regenerate (`update_golden.py`, `--values`), commit with the
  reason. Never regenerate to silence an unexplained difference.
- Synthetic data only in fixtures and examples; never commit personal scenario files.
- Engine tests use `state_machine/tests/support.py`; fixtures in `state_machine/fixtures/`.

## 17. Documentation conventions
- Decisions: ADR per topic (`docs/adr/NNNN-*.md`); change one with a dated Amendment;
  open questions in `docs/open-questions.md`; status in `docs/IMPLEMENTATION_STATUS.md`;
  scenario format in `webapp/SPEC.md`; update `docs/glossary.md` and diagram 02 when the
  domain model changes.
- User docs in `docs/user/` (Help tab); everything else is developer documentation.
- After editing any document or diagram run `webapp/.venv/bin/python webapp/build_docs.py` and
  commit `webapp/static/docs/` (`test_docs.py` fails when stale).
- One commit per change, pull requests only, add files by explicit path (see CLAUDE.md).
