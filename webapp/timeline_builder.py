"""The model of the Timeline tab (ADR-0075), served by ``POST /api/view/timeline-builder``
and laid out and drawn by the web module (``web/timeline_view.py``,
``templates/_timeline.html``).

It joins the timeline model (ADR-0066, ``timeline.layout``: the dates the engine uses,
triggers resolved) and the cards with their estimates (ADR-0070, ``cards.cards``):

    model(scenario) -> {
      "start", "end": month index of the horizon's first and last month,
      "base": "YYYY-MM" (the month the estimates are for),
      "timelines": [{                      # main, then persons, then items that last
          "id": "main" | person id | item id, "kind": "main" | "person" | "item",
          "parent": timeline or item id | None, "off": bool,
          "first", "last": month index (an item's; None for main and persons),
          "before": bool,                  # starts before the horizon (decision 2)
          "card": card id}],               # its id, or "scenario" for main
      "nodes": [{"id", "parent": timeline or item id,
                 "month": month index | None}],   # one-off items (decision 3); None:
                                                  # no date in the horizon ("before" band)
      "cards": {id: card},
      "triggers": [{"id", "name", "off", "event", "target",
                    "end": bool,           # it sets the target's end (else its start)
                    "onEnd": bool}]}       # it fires on the event's end (decision 8)
    card = {"id", "name", "type", "off", "head": bool,
            "estimate": the card view's estimate of the item alone,
            "total": Decimal | None,       # the item and everything under it, per month
            "dates": str,                  # with "⚡" on a date a trigger sets
            "fact": str,                   # the Scenario and person cards' facts
            "starts_by", "ends_by": trigger name | None,
            "parent": card id of what it belongs to | None,   # "scenario" for main
            "children": [ids, in order of start], "adds": [item types its "(+)" adds],
            "fires": bool}                 # it has a date, so it can fire a trigger

A **parent** is the item's host (a mortgage's property, an associated item's parent, a
contribution's account, ...); without one, a person's own item (income, pension,
account, retirement, contribution room) belongs to its person when the scenario has
persons; everything else belongs to the main timeline. Items that last are timelines;
one-off items, and items with no date in the horizon, are nodes (``month`` None: shown
in the "before" band with their own dates on the card). Triggers are not cards: they
show as "⚡" on the dates they set and as an arrow while one of their two cards is
hovered or open in the overlay.
"""
from decimal import Decimal

import schema
import timeline
from state_machine.cards import LINK, cards as card_layout
from state_machine.dates import month_index, month_label
from state_machine.engine import upgrade
from state_machine.persons import owned_types, owner_of, person_items
from state_machine.flows.associated import host_loop
from state_machine.triggers import START_FIELD
from state_machine.views import off_items

MAIN = "main"
SCENARIO = "scenario"            # the main timeline's header card (the card view's id)
# What the main timeline and a person's timeline add (decision 6: as the card view's
# Household section and person section with their head cards).
# The rest come from the schema's head adds (persons, cash balances, retirement and each
# jurisdiction's own, e.g. contribution room).
HOUSEHOLD_ADDS = ["property", "vehicle", "expense"]
PERSON_ADDS = ["income", "pension", "account"]


def _month(text):
    try:
        return month_index(text, "") if text else None
    except (ValueError, TypeError):
        return None


def model(scenario):
    raw = upgrade(scenario)
    picture = timeline.layout(scenario)
    h0, h1 = picture["start"], picture["end"]
    view = card_layout(scenario)
    estimates = view["estimates"]
    items = [i for i in raw["items"] if isinstance(i, dict) and i.get("id")]
    by_id = {i["id"]: i for i in items}
    persons = [p["id"] for p in person_items(raw) if p.get("id")]
    own_types = set(owned_types())            # a person's own: income, account, ...
    rules = schema.merged(raw.get("jurisdiction"))
    head_adds = rules["head_adds"]
    heads = {s["head"]["id"]: s["head"] for s in view["sections"]}
    off = set(off_items(raw))         # switched off, or with something off above

    placed = [i for i in items if i["type"] not in ("person", "trigger")]
    drawn = {i["id"] for i in placed}

    def parent(item):
        host = item.get(LINK.get(item["type"], ""))
        # A host that is drawn itself; an item in a loop of hosts (refused by validation,
        # issue #18) goes on the main timeline, so the tree has no cycle.
        if host in drawn and (host_loop(item, items)[:1] or [None])[0] != item["id"]:
            return host
        if persons and item["type"] in own_types:
            owner = owner_of(item, raw)
            return owner if owner in persons else persons[0]
        return MAIN

    lanes = {ln["id"]: ln for ln in picture["lanes"] if ln["id"]}
    dots = {d["id"]: d for d in picture["dots"]}
    parents = {i["id"]: parent(i) for i in placed}

    def first_month(item):
        if item["id"] in lanes:
            return lanes[item["id"]]["first"]
        if item["id"] in dots:
            return dots[item["id"]]["month"]
        return _month(item.get(START_FIELD.get(item["type"], "")))

    def before(item):
        lane = lanes.get(item["id"])
        if lane:                  # an account without an opening date is there at the start
            return lane["first"] < h0 or (item["type"] == "account"
                                          and not item.get(START_FIELD["account"]))
        return item["id"] not in dots

    order = {i["id"]: n for n, i in enumerate(items)}

    def by_start(iid):
        first = first_month(by_id[iid])
        return (first if first is not None else -1, order[iid])
    children = {}
    for iid, p in parents.items():
        children.setdefault(p, []).append(iid)
    for kids in children.values():
        kids.sort(key=by_start)

    totals = {}

    def total(iid):
        if iid not in totals:
            own = estimates.get(iid, {}).get("monthly") if iid not in off else None
            totals[iid] = _sum([own] + [total(c) for c in children.get(iid, []) if c not in off])
        return totals[iid]

    set_by = picture["set_by"]
    blank = {"monthly": None, "oneOff": None, "at": None, "note": None, "tax": None,
             "later": None}

    def card(iid, item):
        kids = children.get(iid, [])
        return {"id": iid, "name": item.get("name") or iid, "type": item["type"],
                "off": iid in off, "head": False,
                "estimate": estimates.get(iid, blank),
                "total": total(iid) if kids else estimates.get(iid, blank).get("monthly"),
                "dates": _dates(item, lanes.get(iid), dots.get(iid), h0, h1, first_month,
                                set_by.get(f"{iid}:start"), set_by.get(f"{iid}:end")),
                "starts_by": set_by.get(f"{iid}:start"),
                "ends_by": set_by.get(f"{iid}:end"), "children": kids,
                "parent": SCENARIO if parents[iid] == MAIN else parents[iid],
                "adds": list(schema.CARD_ADDS.get(item["type"], [])),
                "fires": item["type"] in START_FIELD}

    cards = {iid: card(iid, by_id[iid]) for iid in parents}
    main_adds = list(head_adds.get("scenario", [])) + HOUSEHOLD_ADDS
    if not persons:                 # one implicit person: their items go on main
        main_adds += PERSON_ADDS + list(head_adds.get("person", []))
    scenario_head = heads.get(SCENARIO, {})
    cards[SCENARIO] = {
        "id": SCENARIO, "name": raw.get("name") or "Scenario", "type": "scenario",
        "off": False, "head": True, "estimate": blank,
        "total": _sum([total(MAIN)] + [total(p) for p in persons]),   # the household
        "dates": "", "fact": scenario_head.get("fact", ""), "starts_by": None,
        "ends_by": None, "children": children.get(MAIN, []), "adds": main_adds,
        "parent": None}
    timelines = [{"id": MAIN, "kind": "main", "parent": None, "off": False, "first": None,
                  "last": None, "before": False, "card": SCENARIO}]
    for pid in persons:
        person = by_id[pid]
        cards[pid] = {
            "id": pid, "name": person.get("name") or pid, "type": "person",
            "off": pid in off, "head": True, "estimate": blank, "total": total(pid),
            "dates": "", "fact": heads.get(pid, {}).get("fact", ""), "starts_by": None,
            "ends_by": None, "children": children.get(pid, []), "parent": None,
            "adds": list(head_adds.get("person", [])) + PERSON_ADDS}
        timelines.append({"id": pid, "kind": "person", "parent": None, "off": pid in off,
                          "first": None, "last": None, "before": False, "card": pid})

    nodes = []

    def visit(pid):
        for iid in children.get(pid, []):
            item = by_id[iid]
            lane = lanes.get(iid)
            if lane:
                timelines.append({"id": iid, "kind": "item", "parent": pid, "off": iid in off,
                                  "first": lane["first"], "last": lane["last"],
                                  "before": before(item), "card": iid})
            else:
                dot = dots.get(iid)
                nodes.append({"id": iid, "parent": pid, "month": dot["month"] if dot else None})
            visit(iid)
    for root in [MAIN] + persons:
        visit(root)

    return {"start": h0, "end": h1, "base": view["base"], "timelines": timelines,
            "nodes": nodes, "cards": cards,
            "triggers": _triggers(items, lanes, dots, off)}


def _sum(values):
    values = [v for v in values if v is not None]
    return sum(values, Decimal(0)) if values else None


def _dates(item, lane, dot, h0, h1, first_month, starts_by=None, ends_by=None):
    """A card's dates: "2025-03 → 2037-01", "since 2015-06 → …", or one month; "⚡" on
    a date a trigger sets (decision 8)."""
    bolt = lambda text, by: f"⚡{text}" if by else text
    if lane:
        first = month_label(lane["first"])
        start = f"since {first}" if lane["first"] < h0 else first
        end = "…" if lane["last"] >= h1 else month_label(lane["last"])
        return f"{bolt(start, starts_by)} → {bolt(end, ends_by)}"
    if dot:
        return bolt(month_label(dot["month"]), starts_by)
    at = first_month(item)
    return bolt(month_label(at), starts_by) if at is not None else "no date in the horizon"


def _triggers(items, lanes, dots, off):
    """Every trigger between two drawn items: which end of its event it fires on, and
    whether it sets its target's start or end (the page draws the arrow between them)."""
    found = []
    for t in items:
        if t["type"] != "trigger":
            continue
        event, target = t.get("event"), t.get("target")
        if event not in lanes and event not in dots:
            continue
        if target not in lanes and target not in dots:
            continue
        found.append({"id": t["id"], "name": t.get("name") or t["id"],
                      "off": t["id"] in off or t.get("enabled") is False,
                      "event": event, "target": target, "end": t.get("action") == "end",
                      "onEnd": (t.get("on") or "start") == "end" and event in lanes})
    return found
