"""The timeline builder's model (ADR-0075), as the API serves it.

    cd webapp && .venv/bin/python -m unittest test_timeline_builder
"""
import gzip
import json
import pathlib
import re
import unittest

import app
from html import unescape as html_unescape
import timeline_builder
from web import timeline_view

HERE = pathlib.Path(__file__).resolve().parent


def template(html, tid):
    """The contents of the page's <template id="tid" ...>, or None."""
    found = re.search(rf'<template id="{tid}"[^>]*>(.*?)</template>', html, re.S)
    return found.group(1) if found else None


def scenario(*items, persons=True):
    people = [{"type": "person", "id": "alex", "name": "Alex"},
              {"type": "person", "id": "sam", "name": "Sam"}] if persons else []
    return {"schemaVersion": 1, "name": "tb", "jurisdiction": "CA",
            "horizon": {"start": "2027-01-01", "end": "2040-12-01"},
            "openingCash": "1000", "effectiveTaxRate": "0.2", "items": people + list(items)}


SALARY = {"type": "income", "id": "pay", "name": "Salary", "owner": "alex",
          "startDate": "2027-01-01", "amount": "6000", "per": "month", "taxable": False}
BONUS = {"type": "associatedIncome", "id": "bonus", "name": "Bonus", "parent": "pay",
         "amount": "1200", "per": "year"}
RETIRE = {"type": "retirement", "id": "ret", "name": "Retirement", "owner": "alex",
          "retirementDate": "2035-01-01"}
ENDS = {"type": "trigger", "id": "t", "name": "Ends at retirement", "event": "ret",
        "target": "pay", "action": "end"}
HOUSE = {"type": "property", "id": "h", "name": "House", "purchaseDate": "2020-05-01",
         "price": "500000", "annualAppreciation": "0"}
TAX = {"type": "associatedExpense", "id": "ptax", "name": "Property tax", "parent": "h",
       "amount": "300", "per": "month"}


class Model(unittest.TestCase):
    def test_timelines_main_persons_and_branches(self):
        m = timeline_builder.model(scenario(SALARY, BONUS, RETIRE, HOUSE, TAX))
        lines = {t["id"]: t for t in m["timelines"]}
        self.assertEqual([t["kind"] for t in m["timelines"][:3]], ["main", "person", "person"])
        # Decision 3: a salary branches off its person; an associated item off its parent.
        self.assertEqual(lines["pay"]["parent"], "alex")
        self.assertEqual(lines["bonus"]["parent"], "pay")
        self.assertEqual(lines["h"]["parent"], "main")
        self.assertEqual(lines["ptax"]["parent"], "h")
        # Decision 3: a one-off is a node on its parent (retirement on its person).
        self.assertEqual(m["nodes"], [{"id": "ret", "parent": "alex", "month": 2035 * 12}])
        # Decision 2: bought before the horizon -> the "before" band, real date shown.
        self.assertTrue(lines["h"]["before"])
        self.assertFalse(lines["pay"]["before"])
        self.assertEqual(m["cards"]["h"]["dates"], "since 2020-05 → …")

    def test_cards_totals_and_adds(self):
        m = timeline_builder.model(scenario(SALARY, BONUS, HOUSE, TAX))
        cards = m["cards"]
        # Decision 5: a card's total is the item and everything under it.
        self.assertEqual(cards["pay"]["estimate"]["monthly"], 6000)
        self.assertEqual(cards["pay"]["total"], 6100)
        self.assertEqual(cards["h"]["total"], -300)
        self.assertEqual(cards["alex"]["total"], 6100)
        self.assertEqual(cards["scenario"]["total"], 5800)
        self.assertEqual(cards["pay"]["children"], ["bonus"])
        self.assertEqual((cards["bonus"]["parent"], cards["pay"]["parent"], cards["h"]["parent"],
                          cards["alex"]["parent"]), ("pay", "alex", "scenario", None))
        # Decision 6: what each "(+)" adds, as the card view.
        self.assertIn("property", cards["scenario"]["adds"])
        self.assertNotIn("income", cards["scenario"]["adds"])
        self.assertIn("income", cards["alex"]["adds"])
        self.assertIn("retirement", cards["alex"]["adds"])
        self.assertIn("associatedIncome", cards["pay"]["adds"])
        self.assertIn("mortgage", cards["h"]["adds"])

    def test_without_persons_main_adds_their_items(self):
        m = timeline_builder.model(scenario(dict(SALARY, owner=None), persons=False))
        self.assertEqual([t["kind"] for t in m["timelines"]], ["main", "item"])
        self.assertEqual(m["timelines"][1]["parent"], "main")
        self.assertIn("income", m["cards"]["scenario"]["adds"])

    def test_triggers(self):
        m = timeline_builder.model(scenario(SALARY, RETIRE, ENDS))
        # Decision 8: the date set by a trigger, and the arrow's two ends.
        self.assertEqual(m["cards"]["pay"]["ends_by"], "Ends at retirement")
        self.assertEqual(m["triggers"], [{"id": "t", "name": "Ends at retirement",
                                          "off": False, "event": "ret", "target": "pay",
                                          "end": True, "onEnd": False}])
        self.assertEqual(m["cards"]["pay"]["dates"], "2027-01 → ⚡2034-12")

    def test_hosts_that_loop_or_are_not_drawn(self):
        # Two associated expenses naming each other (refused by validation, issue #18):
        # still drawn, so they can be fixed, on the main timeline, as the tree has no cycle.
        a = {"type": "associatedExpense", "id": "a", "name": "A", "parent": "b",
             "amount": "10", "per": "month"}
        b = dict(a, id="b", name="B", parent="a")
        m = timeline_builder.model(scenario(a, b))
        self.assertEqual((m["cards"]["a"]["parent"], m["cards"]["b"]["parent"]),
                         ("scenario", "scenario"))
        # A host that is not drawn (a trigger) is not a parent: the item goes to main.
        c = dict(a, id="c", name="C", parent="t")
        m = timeline_builder.model(scenario(SALARY, RETIRE, ENDS, c))
        self.assertEqual(m["cards"]["c"]["parent"], "scenario")

    def test_switched_off_items_are_not_in_totals(self):
        m = timeline_builder.model(scenario(SALARY, dict(BONUS, enabled=False)))
        self.assertEqual(m["cards"]["pay"]["total"], 6000)
        self.assertTrue(m["cards"]["bonus"]["off"])

    def test_a_dated_item_outside_the_horizon(self):
        late = {"type": "sale", "id": "late", "name": "Sold late", "property": "h",
                "saleDate": "2050-01-01"}
        m = timeline_builder.model(scenario(HOUSE, late))
        node = next(n for n in m["nodes"] if n["id"] == "late")
        self.assertIsNone(node["month"])                     # the "before" band
        self.assertEqual(m["cards"]["late"]["dates"], "2050-01")

    def test_samples_and_api(self):
        client = app.app.test_client()
        for path in sorted((HERE / "samples").glob("*.json")):
            s = json.loads(path.read_text())
            r = client.post("/api/view/timeline-builder", json={"scenario": s})
            data = r.get_json()
            self.assertTrue(data["ok"], (path.name, data["messages"]))
            ids = {t["id"] for t in data["timelines"]} | {n["id"] for n in data["nodes"]}
            # Every item but persons and triggers is drawn (older forms upgraded may add
            # items, e.g. a selling cost), and everything drawn has a card.
            drawn = {i["id"] for i in s["items"] if i["type"] not in ("person", "trigger")}
            self.assertLessEqual(drawn, ids, path.name)
            self.assertLessEqual(ids - {"main"}, set(data["cards"]), path.name)


class Page(unittest.TestCase):
    def test_page_and_nav_link(self):
        client = app.app.test_client()
        s = scenario(SALARY, BONUS, HOUSE)
        html = client.post("/timeline", data={"scenario": json.dumps(s)}).data.decode()
        self.assertIn('id="tb-root"', html)                       # drawn by the server
        self.assertIn('<use href="#tb-ic-income"/>', html)
        self.assertIn('id="tb-triggers"', html)
        self.assertIn('href="/timeline"', html)
        self.assertIn("tb_page.js", html)

    def test_overlay_contents(self):
        client = app.app.test_client()
        s = scenario(SALARY, BONUS, HOUSE, TAX)
        html = client.post("/timeline", data={"scenario": json.dumps(s)}).data.decode()
        self.assertIn('<dialog id="tb-dialog">', html)
        for cid in ("scenario", "alex", "sam", "pay", "bonus", "h", "ptax"):
            self.assertIsNotNone(template(html, f"tb-detail-{cid}"))
        detail = template(html, "tb-detail-pay")
        # Decision 7: details, switch, edit, delete and what it adds, as in the card view.
        self.assertIn('data-edit="pay"', detail)
        self.assertIn("/items/pay/delete", detail)
        self.assertIn("/items/pay/toggle", detail)
        self.assertIn('data-kind="associatedIncome"', detail)
        # Linked items as mini-cards that open their own overlay.
        self.assertIn('class="tb-mini-open" data-open="bonus"', detail)
        # And back up: the bonus belongs to the salary, the salary to Alex, the house to
        # the household (the Scenario card).
        bonus = template(html, "tb-detail-bonus")
        # The "Belongs to" mini-card opens the parent (a button beside its tick).
        up = lambda html: re.search(r'Belongs to</div>\s*<div class="tb-minis">(.*?)</div>\s*</div>',
                                    html, re.S).group(1)
        self.assertIn('class="tb-mini-open" data-open="pay"', up(bonus))
        self.assertIn('class="tb-mini-open" data-open="alex"', up(detail))
        house = template(html, "tb-detail-h")
        self.assertIn('data-open="scenario"', house)
        self.assertIn('<template id="form-income">', html)
        # Decision 7: a timeline's "(+)" lists what it adds, with the owner or parent set.
        add = template(html, "tb-add-alex")
        self.assertIn("Add to Alex", add)
        self.assertIn('data-kind="income"', add)
        self.assertIn("&#34;owner&#34;: &#34;alex&#34;", add)
        add = template(html, "tb-add-pay")
        self.assertIn("&#34;parent&#34;: &#34;pay&#34;", add)
        self.assertIsNone(template(html, "tb-add-bonus"))           # adds nothing
        head = template(html, "tb-detail-scenario")
        self.assertIn('id="settings"', head)
        self.assertIn('data-kind="property"', head)

    def test_a_lines_plus_is_a_point_that_fires_a_trigger(self):
        # Decision 6: the "(+)" at a branch's start adds a trigger fired by its start, the
        # one at its end a trigger fired by its end; the overlay's keeps it the target.
        client = app.app.test_client()
        job = dict(SALARY, endDate="2032-12-01")
        html = client.post("/timeline", data={"scenario": json.dumps(scenario(job))}).data.decode()
        fixed = lambda part: json.loads(html_unescape(re.search(
            r'data-kind="trigger" data-fixed="([^"]*)"', part).group(1)))
        self.assertEqual(fixed(template(html, "tb-add-pay")), {"event": "pay", "on": "start"})
        end = template(html, "tb-end-pay")
        self.assertEqual(fixed(end), {"event": "pay", "on": "end"})
        self.assertEqual(re.findall(r'data-kind="(\w+)"', end), ["trigger"])
        self.assertEqual(fixed(template(html, "tb-detail-pay")), {"target": "pay"})
        self.assertIn('data-add="pay" data-at="end"', html)        # drawn where it ends
        self.assertIn('data-add="pay" data-at="start"', html)
        # A line that runs past the horizon has no end, so no end "(+)".
        html = client.post("/timeline", data={"scenario": json.dumps(scenario(SALARY))}).data.decode()
        self.assertNotIn('data-at="end"', html)

    def test_a_one_off_that_fires_has_its_plus_in_its_diamond(self):
        client = app.app.test_client()
        html = client.post("/timeline", data={"scenario": json.dumps(scenario(SALARY, RETIRE))}).data.decode()
        self.assertIn('data-add="ret" data-at="point"', html)
        at = template(html, "tb-at-ret")
        self.assertIn("At Retirement", at)
        self.assertIn('data-kind="trigger" data-fixed="{&#34;event&#34;: &#34;ret&#34;, &#34;on&#34;: &#34;start&#34;}"', at)
        # Its overlay offers the same, worded by direction: "triggers…".
        self.assertRegex(template(html, "tb-detail-ret"),
                         r'data-fixed="{&#34;event&#34;: &#34;ret&#34;, &#34;on&#34;: &#34;start&#34;}"[^>]*>triggers…<')
        # An item that lasts: at its start; at its end only if it ends in the horizon.
        pay = template(html, "tb-detail-pay")
        self.assertIn(">triggers at its start…<", pay)
        self.assertIn(">triggered by…<", pay)                     # "+ Add": it is the target
        self.assertIn(">triggers…<", template(html, "tb-add-pay"))   # its "(+)": the event
        self.assertNotIn(">triggers at its end…<", pay)

    def test_trigger_mini_cards_open_the_other_end(self):
        client = app.app.test_client()
        s = scenario(SALARY, RETIRE, ENDS)
        html = client.post("/timeline", data={"scenario": json.dumps(s)}).data.decode()
        pay = template(html, "tb-detail-pay")
        ret = template(html, "tb-detail-ret")
        self.assertIn('data-open="ret"', pay)
        # The trigger's mini-card opens the other end and switches the trigger itself.
        mini = re.search(r'<div class="tb-mini trigger".*?</span>', pay, re.S).group(0)
        self.assertIn('action="/items/t/toggle"', mini)               # it switches the trigger
        self.assertIn('data-open="ret" title="open Retirement"', mini)
        # By direction: the salary is "triggered by" Retirement; Retirement "triggers" it.
        self.assertIn('<span class="tb-mini-name">Retirement · Ends at retirement</span>', mini)
        self.assertIn('<div class="muted">Triggered by</div>', pay)
        self.assertNotIn('<div class="muted">Triggers</div>', pay)
        self.assertIn('<div class="muted">Triggers</div>', ret)
        self.assertIn('<span class="tb-mini-name">Ends at retirement → Salary</span>', ret)
        self.assertIn('data-open="pay"', ret)

    def test_everything_drawn_collapsed_parts_hidden(self):
        # Decision 11: the page carries the fully expanded picture; what sits under a
        # collapsed card is tagged and hidden, so expanding needs no request.
        client = app.app.test_client()
        s = scenario(SALARY, BONUS, HOUSE, TAX)
        row = lambda html, iid: re.search(
            rf'<div class="tb-row tb-entry" data-under="([^"]*)"( hidden)? style="[^"]*">'
            rf'(?:(?!<div class="tb-row).)*?data-id="{iid}"', html, re.S)
        html = client.post("/timeline", data={"scenario": json.dumps(s)}).data.decode()
        bonus = row(html, "bonus")
        self.assertEqual(bonus.group(1).split(), ["pay", "alex"])      # what it sits under
        self.assertTrue(bonus.group(2))                                 # pay starts collapsed
        self.assertFalse(row(html, "pay").group(2))
        opened = client.post("/timeline", data={"scenario": json.dumps(s),
                                                "view": json.dumps({"open": {"pay": True}})})
        self.assertFalse(row(opened.data.decode(), "bonus").group(2))  # drawn as it was left

    def test_switched_off_items_take_no_column_unless_shown(self):
        # A switched-off item keeps its row and card but gets no line, node or column
        # (the graph stays compact); "show switched-off" draws them (a server redraw).
        client = app.app.test_client()
        s = scenario(SALARY, dict(BONUS, enabled=False))
        draw = lambda view: client.post("/timeline", data={
            "scenario": json.dumps(s), "view": json.dumps(view)}).data.decode()
        hidden, shown = draw({"open": {"pay": True}}), draw({"open": {"pay": True}, "showOff": True})
        self.assertIn('data-id="bonus"', hidden)                  # its card
        self.assertNotIn('data-lane="bonus"', hidden)              # no line
        self.assertNotIn('data-node="bonus"', hidden)
        self.assertIn('data-lane="bonus"', shown)
        self.assertIn('data-node="bonus"', shown)

    def test_a_branch_joins_its_parent_only_where_that_line_exists(self):
        # A contribution starting before its account opens: no curve to a line that is
        # not there yet (it starts at its own node).
        account = {"type": "account", "id": "rrsp", "name": "RRSP", "accountType": "rrsp",
                   "owner": "alex", "openedDate": "2029-01-01", "openingBalance": "0",
                   "annualReturn": "0"}
        early = {"type": "contribution", "id": "match", "name": "Matching", "account": "rrsp",
                 "startDate": "2028-01-01", "amount": "100", "per": "month"}
        m = json.loads(json.dumps(timeline_builder.model(scenario(account, early)), default=str))
        pic = timeline_view.picture(m, {"open": {"rrsp": True}})
        start = next(sg for r in pic["rows"] for sg in r["segs"]
                     if sg["id"] == "match" and sg["kind"] == "start")
        self.assertNotIn("C", start["d"])                            # no curve

    def test_pages_are_compressed(self):
        client = app.app.test_client()
        r = client.post("/timeline", data={"scenario": json.dumps(scenario(SALARY))},
                        headers={"Accept-Encoding": "gzip"})
        self.assertEqual(r.headers.get("Content-Encoding"), "gzip")

    def test_page_when_the_model_fails(self):
        client = app.app.test_client()
        s = scenario(SALARY)
        s["horizon"]["start"] = "not a date"
        html = client.post("/timeline", data={"scenario": json.dumps(s)}).data.decode()
        self.assertIn('class="flash"', html)
        self.assertNotIn('id="tb-root"', html)

    def test_actions_from_the_page_come_back_to_it(self):
        client = app.app.test_client()
        r = client.post("/items/pay/toggle", data={"scenario": json.dumps(scenario(SALARY))},
                        headers={"X-Builder-View": "timeline"})
        self.assertIn('id="tb-root"', r.data.decode())


# ---------------------------------------------------------------- the server-side layout
Y = lambda year: year * 12
card = lambda children=(): {"children": list(children)}


def small_model():
    """Main and Alex; Alex has a salary (with a bonus) and a retirement; main has a house
    bought before the horizon, a car, and the house a property tax."""
    line = lambda i, parent, first, last, before=False: {
        "id": i, "kind": "item", "parent": parent, "first": first, "last": last,
        "before": before, "card": i, "off": False}
    return {
        "start": Y(2027), "end": Y(2040) + 11,
        "timelines": [
            {"id": "main", "kind": "main", "parent": None, "card": "scenario", "off": False},
            {"id": "alex", "kind": "person", "parent": None, "card": "alex", "off": False},
            line("house", "main", Y(2020), Y(2040) + 11, True),
            line("tax", "house", Y(2020), Y(2040) + 11, True),
            line("car", "main", Y(2030), Y(2034)),
            line("pay", "alex", Y(2027), Y(2035) - 1),
            line("bonus", "pay", Y(2028), Y(2035) - 1)],
        "nodes": [{"id": "ret", "parent": "alex", "month": Y(2035)}],
        "cards": {"scenario": card(["house", "car"]), "alex": card(["pay", "ret"]),
                  "house": card(["tax"]), "tax": card(), "car": card(), "pay": card(["bonus"]),
                  "bonus": card(), "ret": card()},
        "triggers": []}


def layout(model, open_state=None, hide_off=False):
    return timeline_view.layout(model, open_state or {}, hide_off)


entries = lambda out: [r["id"] for r in out["rows"] if r["kind"] == "entry"]


class Layout(unittest.TestCase):
    """The Timeline tab's layout on the server (ADR-0075 decision 11)."""

    def test_collapsed_cards_hide_their_children_heads_are_open(self):
        self.assertEqual(entries(layout(small_model())), ["house", "pay", "car", "ret"])
        self.assertEqual(entries(layout(small_model(), {"house": True, "pay": True})),
                         ["house", "tax", "pay", "bonus", "car", "ret"])
        self.assertEqual(entries(layout(small_model(), {"alex": False})), ["house", "car"])

    def test_before_band_then_time_order_with_5_year_marks(self):
        out = layout(small_model(), {"house": True, "pay": True})
        self.assertEqual([r["id"] if r["kind"] == "entry" else r["label"] for r in out["rows"]],
                         ["before 2027-01", "house", "tax", "2027", "pay", "bonus", "2030",
                          "car", "2035", "ret", "2040", "2040-12 (end)"])
        for a, b in zip(out["rows"], out["rows"][1:]):     # rows never overlap
            self.assertEqual(b["y"], a["y"] + a["h"])

    def test_branches_right_of_their_parent_without_overlapping(self):
        out = layout(small_model(), {"house": True, "pay": True})
        lane = {ln["id"]: ln for ln in out["lanes"]}
        head = {h["id"]: h for h in out["heads"]}
        self.assertGreater(lane["house"]["x"], lane["main"]["x"])
        self.assertGreater(lane["tax"]["x"], lane["house"]["x"])
        self.assertGreater(lane["bonus"]["x"], lane["pay"]["x"])
        self.assertGreater(lane["pay"]["x"], lane["alex"]["x"])
        self.assertNotEqual(lane["car"]["x"], lane["house"]["x"])    # overlaps it in time
        self.assertLess(max(lane[i]["x"] for i in ("main", "house", "tax", "car")),
                        head["alex"]["x"])                            # groups apart
        self.assertGreater(out["cards_x"], max(ln["x"] for ln in out["lanes"]))

    def test_a_branch_merges_back_where_its_end_month_begins(self):
        out = layout(small_model())
        lane = {ln["id"]: ln for ln in out["lanes"]}
        self.assertTrue(lane["car"]["merge"])
        self.assertEqual(lane["car"]["y2"], out["y_month"](Y(2034) + 1))
        self.assertTrue(lane["house"]["open"] and not lane["house"]["merge"])

    def test_a_node_sits_on_its_parents_line(self):
        out = layout(small_model())
        ret = next(p for p in out["points"] if p["id"] == "ret")
        self.assertEqual(ret["x"], next(ln for ln in out["lanes"] if ln["id"] == "alex")["x"])
        self.assertEqual(ret["kind"], "node")

    def test_in_one_month_an_event_comes_before_what_it_starts(self):
        m = small_model()
        m["timelines"].append({"id": "pension", "kind": "item", "parent": "alex",
                               "first": Y(2035), "last": Y(2040) + 11, "before": False,
                               "card": "pension", "off": False})
        m["cards"]["pension"] = card()
        m["cards"]["alex"]["children"].insert(1, "pension")
        out = layout(m)
        order = entries(out)
        self.assertLess(order.index("ret"), order.index("pension"))
        ret = next(r for r in out["rows"] if r.get("id") == "ret")
        pay = next(ln for ln in out["lanes"] if ln["id"] == "pay")
        self.assertEqual(pay["y2"], out["y_month"](Y(2035)))
        self.assertLessEqual(pay["y2"], ret["y"])

    def test_a_one_off_on_a_line_starting_that_month_comes_after_it(self):
        m = small_model()
        m["nodes"].append({"id": "closing", "parent": "car", "month": Y(2030)})
        m["cards"]["closing"] = card()
        m["cards"]["car"]["children"].append("closing")
        order = entries(layout(m, {"car": True}))
        self.assertLess(order.index("car"), order.index("closing"))

    def test_switched_off_items_keep_their_card_only(self):
        m = small_model()
        m["cards"]["car"]["off"] = True
        shown, hid = layout(m), layout(m, hide_off=True)
        self.assertEqual(entries(hid), entries(shown))
        self.assertIn("car", [ln["id"] for ln in shown["lanes"]])
        self.assertNotIn("car", [ln["id"] for ln in hid["lanes"]])
        self.assertNotIn("car", [p["id"] for p in hid["points"]])
        self.assertIn("car", [c["id"] for c in hid["cards"]])
        width = lambda out: next(h for h in out["heads"] if h["id"] == "main")["w"]
        self.assertLessEqual(width(hid), width(shown))

    def test_a_line_runs_on_past_one_offs_after_its_last_month(self):
        m = small_model()
        m["nodes"] += [{"id": "sold", "parent": "car", "month": Y(2034) + 1},
                       {"id": "fee", "parent": "car", "month": Y(2034) + 1}]
        m["cards"].update(sold=card(), fee=card())
        m["cards"]["car"]["children"] += ["sold", "fee"]
        out = layout(m, {"car": True})
        car = next(ln for ln in out["lanes"] if ln["id"] == "car")
        fee = next(r for r in out["rows"] if r.get("id") == "fee")
        self.assertTrue(car["merge"])
        self.assertGreaterEqual(car["y2"], fee["y"] + fee["h"])
        collapsed = layout(m)
        self.assertEqual(next(ln for ln in collapsed["lanes"] if ln["id"] == "car")["y2"],
                         collapsed["y_month"](Y(2034) + 1))

    def test_undated_one_offs_on_an_items_line_go_after_the_horizon(self):
        # A selling cost of a house kept past the horizon: on the house's line, at the
        # bottom, not hanging in the "before" band above where that line starts.
        m = small_model()
        m["nodes"].append({"id": "fee", "parent": "car", "month": None})
        m["nodes"].append({"id": "room", "parent": "alex", "month": None})
        m["cards"].update(fee=card(), room=card())
        m["cards"]["car"]["children"].append("fee")
        m["cards"]["alex"]["children"].append("room")
        kinds = [r["id"] if r["kind"] == "entry" else r["kind"] for r in layout(m, {"car": True})["rows"]]
        self.assertLess(kinds.index("room"), kinds.index("mark"))     # before band: a person's
        self.assertEqual(kinds[-3:], ["after", "fee", "end"])         # after band: the car's

    def test_cards_carry_their_depth(self):
        out = layout(small_model(), {"house": True, "pay": True})
        depth = {c["id"]: c["depth"] for c in out["cards"]}
        self.assertEqual([depth[i] for i in ("house", "tax", "pay", "bonus", "ret")],
                         [0, 1, 0, 1, 0])

    def test_every_icon_file_is_there(self):
        from web import icons
        for kind, name in icons.ICON.items():
            self.assertTrue(icons.path(name).startswith("M"), kind)

    def test_figures(self):
        money, figure = timeline_view.money, timeline_view.figure
        self.assertEqual((money("6100.00"), money("-220.4"), money("0")), ("+6,100", "-220", "0"))
        house = {"children": ["mtg"], "total": "-3100", "estimate": {"monthly": "-400"}}
        self.assertEqual(figure(house, True)[0], "Σ -3,100/mo")
        self.assertEqual(figure(house, False)[0], "-400/mo")
        later = {"children": [], "estimate": {"later": {"at": "2032-09", "monthly": "1600"}}}
        self.assertEqual(figure(later, False)[0], "from 2032-09: +1,600/mo")
        self.assertEqual(figure({"children": [], "estimate": {"note": "until 2024-05"}}, False)[0], "")


class Visuals(unittest.TestCase):
    """ADR-0076: the card and flat builders look like the Timeline tab."""

    def pages(self):
        client = app.app.test_client()
        data = {"scenario": json.dumps(scenario(SALARY, BONUS, HOUSE, TAX, RETIRE, ENDS))}
        return {url: client.post(url, data=data).data.decode() for url in ("/", "/flat", "/timeline")}

    def test_items_have_the_timelines_colour_and_their_types_icon(self):
        pages = self.pages()
        client = app.app.test_client()
        model = client.post("/api/view/timeline-builder", json={"scenario": scenario(
            SALARY, BONUS, HOUSE, TAX, RETIRE, ENDS)}).get_json()
        colour = timeline_view.colours(model)
        self.assertNotEqual(colour["pay"], colour["h"])             # items differ
        for url in ("/", "/flat"):
            for iid in ("pay", "h"):
                self.assertRegex(pages[url], rf'id="item-{iid}"[^>]*style="--c:{colour[iid]}"')
            self.assertIn('<symbol id="tb-ic-income"', pages[url])    # the sprite
            self.assertIn('<use href="#tb-ic-income"/>', pages[url])
        # A card in the card builder has its colour; the one-off follows its line's.
        self.assertRegex(pages["/"], rf'id="item-bonus"[^>]*style="--c:{colour["bonus"]}"')

    def test_without_a_timeline_model_items_are_grey(self):
        # If the timeline model cannot be made, the page still comes up, grey.
        from unittest import mock
        from web import pages
        real = pages.client.call

        def call(path, payload, **kw):
            return {"ok": False, "messages": ["no model"]} if "timeline-builder" in path \
                else real(path, payload, **kw)
        with mock.patch.object(pages.client, "call", call):
            html = app.app.test_client().post(
                "/", data={"scenario": json.dumps(scenario(SALARY))}).data.decode()
        self.assertRegex(html, r'id="item-pay"[^>]*style="--c:#555"')
        self.assertIn('<symbol id="tb-ic-income"', html)


class Tabs(unittest.TestCase):
    """ADR-0077: the menu as tabs, and the builder's three modes inside its pages."""

    def page(self, url):
        data = {"scenario": json.dumps(scenario(SALARY))}
        return app.app.test_client().post(url, data=data).data.decode()

    def test_the_menu_order(self):
        nav = re.search(r'<nav class="tabs">(.*?)</nav>', self.page("/"), re.S).group(1)
        labels = re.findall(r'<a class="tab"[^>]*>([^<]+)</a>', nav)
        self.assertEqual(labels, ["New", "Save", "Load", "Builder", "Run", "Compare", "Help"])
        self.assertIn('data-save', nav)
        self.assertEqual(nav.count("data-builder"), 1)             # the one Builder tab

    def test_each_mode_shows_the_three_tabs_with_its_own_current(self):
        for url, current in (("/", "Classic"), ("/timeline", "Timeline"), ("/flat", "Advanced")):
            sub = re.search(r'<nav class="subtabs"[^>]*>(.*?)</nav>', self.page(url), re.S).group(1)
            tabs = re.findall(r'<a class="tab( active)?" href="([^"]+)"[^>]*>([^<]+)</a>', sub)
            self.assertEqual([(href, label) for _, href, label in tabs],
                             [("/", "Classic"), ("/timeline", "Timeline"), ("/flat", "Advanced")])
            self.assertEqual([label for on, _, label in tabs if on], [current])


class Charts(unittest.TestCase):
    """ADR-0078: charts drawn on the server for the Run and break-even pages."""

    months = [f"2027-{m:02d}" for m in range(1, 13)] + ["2028-01", "2028-02"]

    def test_numbers_on_the_axis(self):
        from web import charts
        self.assertEqual((charts.compact(900), charts.compact(12_000), charts.compact(1_500_000),
                          charts.compact(-250_000), charts.full(1234567.4)),
                         ("900", "12K", "1.5M", "-250K", "1,234,567"))
        low, high, step = charts._ticks(120, 480_000)
        self.assertEqual((low, high), (0, 500_000))               # zero is always in
        low, high, step = charts._ticks(-1_300_000, 6_500_000)
        self.assertLessEqual(low, -1_300_000)
        self.assertGreaterEqual(high, 6_500_000)

    def test_a_line_chart_has_ticks_paths_ends_and_a_column_per_month(self):
        from web import charts
        n = len(self.months)
        c = charts.line_chart(self.months, [
            {"cls": "s1", "label": "A", "values": [float(i) * 100 for i in range(n)]},
            {"cls": "s2", "label": "B", "values": [float(i) * 100 + 5 for i in range(n)]}],
            title="T")
        self.assertEqual(len(c["columns"]), n)
        self.assertEqual([t["label"] for t in c["xticks"]], ["2027", "2028"])   # the Januaries
        self.assertTrue(any(t["zero"] for t in c["yticks"]))
        self.assertEqual(len(c["marks"]), 2)
        self.assertEqual(len(c["labels"]), 1)       # the two ends are too close: the legend names them
        self.assertEqual([r["label"] for r in c["columns"][3]["rows"]], ["A", "B"])

    def test_bands_stack_up_and_debts_down(self):
        from web import charts
        c = charts.stacked_chart(self.months[:3], [
            {"cls": "s1", "label": "Cash", "values": [10.0, 10.0, 10.0]},
            {"cls": "s2", "label": "Debts", "values": [-4.0, 0.0, -4.0], "below": True,
             "magnitude": True}], title="T", total={"label": "Net"})
        zero = next(t["y"] for t in c["yticks"] if t["zero"])
        cash, debts = c["marks"]
        # Cash's top edge is above the zero line (smaller y), debts' bottom edge below it, and
        # a month with no debt sits on the zero line, not on the top of the stack.
        ys = lambda d: [float(p.split(",")[1]) for p in d[1:].split(" L")]
        self.assertTrue(all(y < zero for y in ys(cash["d"])))
        self.assertGreater(ys(debts["d"])[0], zero)
        self.assertAlmostEqual(ys(debts["d"])[1], zero, places=1)
        # The readout: the total first, debts as a positive amount.
        rows = c["columns"][0]["rows"]
        self.assertEqual([(r["label"], r["value"]) for r in rows],
                         [("Net", "6"), ("Cash", "10"), ("Debts", "4")])

    def test_break_even_charts(self):
        from web import charts
        rows = [{"month": f"2027-{m:02d}", "monthsOwned": m, "netProceeds": str(100 + m * 10),
                 "ownership": {"netInvestment": "150", "rentEquivalent": str(40 - m * 4)},
                 "all": {"netInvestment": "150", "rentEquivalent": str(40 - m * 4)}}
                for m in range(1, 13)]
        view = {"rows": rows, "summary": {"breakEvenMonth": {"ownership": "2027-06", "all": "2027-06"}}}
        first, second = charts.break_even_charts(view, from_month=6)
        self.assertEqual(len(first["dots"]), 1)                  # the same month: one dot
        self.assertEqual(len(first["dot_legend"]), 1)
        self.assertIn("2027-06", first["dot_legend"][0]["label"])
        self.assertEqual(len(second["columns"]), 7)             # from the 6th month owned
        self.assertIn("same", second["note"])
        # Nothing to draw: no chart.
        self.assertEqual(charts.break_even_charts({"rows": rows[:1]}), [])
        self.assertEqual(charts.run_charts([], "2026-11"), [])

    def body(self, url, scenario_):
        data = app.app.test_client().post(url, data={"scenario": json.dumps(scenario_)}).data
        try:
            data = gzip.decompress(data)
        except OSError:
            pass
        return data.decode()

    def test_the_pages_have_an_empty_charts_section_until_it_is_opened(self):
        s = scenario(SALARY, HOUSE)
        html = self.body("/run", s)
        self.assertRegex(html, r'<details class="chart-box" data-key="charts-run" data-src="/run/charts">')
        self.assertNotIn('<figure class="chart">', html)            # nothing drawn yet
        self.assertIn('<table class="sticky">', html)               # the table is there
        html = self.body("/run/break-even?property=h", s)
        self.assertIn('data-key="charts-break-even" data-src="/run/break-even/charts?property=h"', html)
        self.assertNotIn('<figure class="chart">', html)

    def test_opening_the_section_gets_the_charts(self):
        s = scenario(SALARY, HOUSE)
        html = self.body("/run/charts", s)
        self.assertEqual(html.count('<figure class="chart">'), 2)
        self.assertIn("What it is made of", html)
        self.assertNotIn("<html", html)                             # a fragment, not a page
        html = self.body("/run/break-even/charts?property=h", s)
        self.assertEqual(html.count('<figure class="chart">'), 2)
        self.assertIn("Net proceeds and invested", html)
        # A scenario that cannot be run answers with the reason, not a chart.
        bad = dict(scenario(SALARY), horizon={"start": "2027-01-01", "end": "2026-01-01"})
        self.assertNotIn('<figure class="chart">', self.body("/run/charts", bad))


if __name__ == "__main__":
    unittest.main()
