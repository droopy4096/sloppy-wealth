"""The timeline builder's model (ADR-0075), as the API serves it.

    cd webapp && .venv/bin/python -m unittest test_timeline_builder
"""
import json
import pathlib
import re
import unittest

import app
import timeline_builder

HERE = pathlib.Path(__file__).resolve().parent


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
        # Decision 2: a salary branches off its person; an associated item off its parent.
        self.assertEqual(lines["pay"]["parent"], "alex")
        self.assertEqual(lines["bonus"]["parent"], "pay")
        self.assertEqual(lines["h"]["parent"], "main")
        self.assertEqual(lines["ptax"]["parent"], "h")
        # Decision 3: a one-off is a node on its parent (retirement on its person).
        self.assertEqual(m["nodes"], [{"id": "ret", "parent": "alex", "month": 2035 * 12,
                                       "before": False}])
        # Decision 8: bought before the horizon -> the "before" band, real date shown.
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
        # Decision 2: what each "(+)" adds, as the card view.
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
        # Decision 7: the date set by a trigger, and the arrow's two ends.
        self.assertEqual(m["cards"]["pay"]["ends_by"], "Ends at retirement")
        self.assertEqual(m["triggers"], [{"id": "t", "name": "Ends at retirement",
                                          "off": False, "event": "ret", "target": "pay",
                                          "end": True, "from": 2035 * 12, "to": 2035 * 12}])
        self.assertEqual(m["cards"]["pay"]["dates"], "2027-01 → 2034-12")

    def test_hosts_that_loop_or_are_not_drawn(self):
        # Two associated expenses naming each other (a file that was not validated): the
        # API answers with the reason instead of failing (the engine cannot run it).
        a = {"type": "associatedExpense", "id": "a", "name": "A", "parent": "b",
             "amount": "10", "per": "month"}
        b = dict(a, id="b", name="B", parent="a")
        r = app.app.test_client().post("/api/view/timeline-builder",
                                       json={"scenario": scenario(a, b)})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.get_json()["ok"])
        self.assertIn("loop", r.get_json()["messages"][0])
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
        self.assertEqual((node["month"], node["before"]), (None, True))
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
    def test_page_carries_the_model_and_the_nav_link(self):
        client = app.app.test_client()
        s = scenario(SALARY, BONUS, HOUSE)
        html = client.post("/timeline-builder", data={"scenario": json.dumps(s)}).data.decode()
        self.assertIn('id="tb-root"', html)
        model = json.loads(html.split('id="tb-model">')[1].split("</script>")[0])
        self.assertEqual(model["cards"]["pay"]["total"], "6100.00")     # amounts as strings
        self.assertIn('href="/timeline-builder"', html)
        self.assertIn("tb_layout.js", html)

    def test_overlay_contents(self):
        client = app.app.test_client()
        s = scenario(SALARY, BONUS, HOUSE, TAX)
        html = client.post("/timeline-builder", data={"scenario": json.dumps(s)}).data.decode()
        self.assertIn('<dialog id="tb-dialog">', html)
        for cid in ("scenario", "alex", "sam", "pay", "bonus", "h", "ptax"):
            self.assertIn(f'<template id="tb-detail-{cid}">', html)
        detail = html.split('<template id="tb-detail-pay">')[1].split("</template>")[0]
        # Decision 6: details, switch, edit, delete and what it adds, as in the card view.
        self.assertIn('data-edit="pay"', detail)
        self.assertIn("/items/pay/delete", detail)
        self.assertIn("/items/pay/toggle", detail)
        self.assertIn('data-kind="associatedIncome"', detail)
        # Linked items as mini-cards that open their own overlay.
        self.assertIn('class="tb-mini-open" data-open="bonus"', detail)
        # And back up: the bonus belongs to the salary, the salary to Alex, the house to
        # the household (the Scenario card).
        bonus = html.split('<template id="tb-detail-bonus">')[1].split("</template>")[0]
        up = ('<div class="muted">Belongs to</div><div class="tb-minis"><div class="tb-mini">'
              '<button type="button" class="tb-mini-open" data-open="{}"')
        tight = lambda html: re.sub(r">\s+<", "><", html)
        self.assertIn(up.format("pay"), tight(bonus))
        self.assertIn(up.format("alex"), tight(detail))
        house = html.split('<template id="tb-detail-h">')[1].split("</template>")[0]
        self.assertIn('data-open="scenario"', house)
        self.assertIn('<template id="form-income">', html)
        # Decision 6: a timeline's "(+)" lists what it adds, with the owner or parent set.
        add = html.split('<template id="tb-add-alex">')[1].split("</template>")[0]
        self.assertIn("Add to Alex", add)
        self.assertIn('data-kind="income"', add)
        self.assertIn("&#34;owner&#34;: &#34;alex&#34;", add)
        add = html.split('<template id="tb-add-pay">')[1].split("</template>")[0]
        self.assertIn("&#34;parent&#34;: &#34;pay&#34;", add)
        self.assertNotIn('<template id="tb-add-bonus">', html)        # adds nothing
        head = html.split('<template id="tb-detail-scenario">')[1].split("</template>")[0]
        self.assertIn('id="settings"', head)
        self.assertIn('data-kind="property"', head)

    def test_trigger_mini_cards_open_the_other_end(self):
        client = app.app.test_client()
        s = scenario(SALARY, RETIRE, ENDS)
        html = client.post("/timeline-builder", data={"scenario": json.dumps(s)}).data.decode()
        pay = html.split('<template id="tb-detail-pay">')[1].split("</template>")[0]
        ret = html.split('<template id="tb-detail-ret">')[1].split("</template>")[0]
        self.assertIn('data-open="ret"', pay)
        # The trigger's mini-card opens the other end and switches the trigger itself.
        self.assertIn('<div class="tb-mini trigger" data-type="trigger" data-item="t"><button '
                      'type="button" class="tb-mini-open" data-open="ret" title="open Retirement">'
                      '<span class="tb-mini-name">Ends at retirement → Retirement</span>', pay)
        self.assertIn('data-open="pay"', ret)

    def test_page_when_the_model_fails(self):
        client = app.app.test_client()
        s = scenario(SALARY)
        s["horizon"]["start"] = "not a date"
        html = client.post("/timeline-builder", data={"scenario": json.dumps(s)}).data.decode()
        self.assertIn('class="flash"', html)
        self.assertNotIn('id="tb-root"', html)

    def test_actions_from_the_page_come_back_to_it(self):
        client = app.app.test_client()
        r = client.post("/items/pay/toggle", data={"scenario": json.dumps(scenario(SALARY))},
                        headers={"X-Builder-View": "timeline"})
        self.assertIn('id="tb-model"', r.data.decode())


if __name__ == "__main__":
    unittest.main()
