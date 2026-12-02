"""The Timeline tab's picture (ADR-0075 decision 11): the API's model
(``timeline_builder.py``) laid out fully expanded into rows, columns and shapes that
``templates/_timeline.html`` draws; ``picture`` tags each piece with the items it sits
under, so the page hides what is collapsed without a request. No engine imports
(ADR-0069). ``layout`` (also usable for a partly expanded view, as the tests do):

- Time runs down (decision 2): an "entry" row for each start of an item that lasts and
  each one-off node that is shown, in order of month; a mark row every 5 years (and the
  horizon's first year); nothing else, so empty years shrink to their mark. Items that
  start before the horizon or have no date in it sit in a band at the top.
- Within a month, one-off events (a retirement, a sale) come first, so what they start
  or end that month is drawn after them; then the starts of lines; then one-offs on a
  line that starts that same month (e.g. a cost at a purchase).
- Columns: the main timeline, then each person's, each followed by the branches that
  belong to it (decision 3). A branch takes the first free column right of its parent's
  (free: no other branch there overlaps it in time), so lines never cross one another's
  columns and every card has its own row. A line runs on past the last one-off drawn
  on it (e.g. a house's sale and selling costs, the month after its last month) and
  merges back only below it.
"""
from decimal import Decimal, InvalidOperation


ROW_H, MARK_H, HEAD_H, COL_W, GROUP_MIN, GAP, BOTTOM_PAD = 50, 22, 58, 14, 156, 24, 24
GUTTER = 64                     # the year labels, left of the timelines
INDENT = 14                     # px a child card is indented per level
BRACKET_GAP = 9                 # px between bracket columns right of the cards
CARD_MIN, CARD_MAX = 430, 650   # a card's width, as the page leaves room (CSS clamp)
# Each item timeline has its own colour (no repeats side by side), in
# the model's tree order so it stays the same when cards are expanded or collapsed; the
# main and person timelines are dark grey; a one-off takes its timeline's colour.
PALETTE = ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd", "#17becf", "#8c564b",
           "#e377c2", "#7f7f00", "#393b79", "#e6550d", "#00876c", "#843c39", "#6b6ecf",
           "#bd9e39", "#a55194", "#3182bd", "#637939", "#ce6dbd", "#b5452b", "#5254a3",
           "#d6616b", "#31a354", "#8ca252"]
TOP_COLOUR = "#555"


def label(month):
    return f"{month // 12:04d}-{month % 12 + 1:02d}"


def layout(model, open_state=None, hide_off=True):
    """Rows, lanes, points (nodes), cards and headers with their positions (px)."""
    open_state = open_state or {}
    lines = {t["id"]: t for t in model["timelines"]}
    nodes = {n["id"]: n for n in model["nodes"]}
    tops = [t for t in model["timelines"] if t["kind"] != "item"]
    cards = model["cards"]

    def parent_of(iid):
        return (lines.get(iid) or nodes.get(iid) or {}).get("parent")

    def is_open(iid):
        if iid in open_state:
            return bool(open_state[iid])
        return iid in lines and lines[iid]["kind"] != "item"

    def shown(iid):
        p = parent_of(iid)
        while p:
            if not is_open(p):
                return False
            p = parent_of(p)
        return True

    def hidden(iid):
        return hide_off and cards.get(iid, {}).get("off", False)

    seq = {}

    def walk(iid):
        seq[iid] = len(seq)
        card = cards.get((lines.get(iid) or {}).get("card") or iid, {})
        for child in card.get("children", []):
            if child not in seq:
                walk(child)
    for t in tops:
        walk(t["id"])

    def line_of(iid):                   # the nearest ancestor that is a line
        p = parent_of(iid)
        while p and p not in lines:
            p = parent_of(p)
        return p

    def top_of(iid):
        while parent_of(iid):
            iid = parent_of(iid)
        return iid

    def depth(iid):                     # 0 right under the main or a person's timeline
        n, p = -1, iid
        while parent_of(p):
            n, p = n + 1, parent_of(p)
        return max(n, 0)

    entries = [{"id": t["id"], "kind": "line", "month": t["first"], "before": t["before"]}
               for t in model["timelines"] if t["kind"] == "item" and shown(t["id"])]
    entries += [{"id": n["id"], "kind": "node", "month": n["month"],
                 "before": n["month"] is None}           # no date: the "before" band
                for n in model["nodes"] if shown(n["id"])]
    key = lambda e: seq.get(e["id"], 10 ** 9)

    def rank(e):
        if e["kind"] == "line":
            return 1
        host = lines.get(line_of(e["id"]))
        return 2 if host and host["kind"] == "item" and host["first"] >= e["month"] else 0
    # An undated one-off on an item's own line (e.g. a cost when a house kept past the
    # horizon is sold) goes to an "after" band at the bottom, where that line still runs;
    # other undated or early items to the "before" band at the top.
    after = lambda e: (e["kind"] == "node" and e["month"] is None
                       and (lines.get(line_of(e["id"])) or {}).get("kind") == "item")
    late = sorted((e for e in entries if after(e)), key=key)
    early = sorted((e for e in entries if e["before"] and not after(e)), key=key)
    later = sorted((e for e in entries if not e["before"]),
                   key=lambda e: (e["month"], rank(e), key(e)))

    rows, y = [], HEAD_H

    def push(**row):
        nonlocal y
        rows.append(dict(row, y=y))
        y += row["h"]
    if early:
        push(kind="band", h=MARK_H, label=f"before {label(model['start'])}")
        for e in early:
            push(kind="entry", h=ROW_H, id=e["id"], entry=e)
    first_year, last_year = model["start"] // 12, model["end"] // 12
    marks = [first_year] + list(range(-(-(first_year + 1) // 5) * 5, last_year + 1, 5))
    m = 0
    for e in later:
        while m < len(marks) and max(marks[m] * 12, model["start"]) <= e["month"]:
            push(kind="mark", h=MARK_H, month=max(marks[m] * 12, model["start"]),
                 label=str(marks[m]))
            m += 1
        push(kind="entry", h=ROW_H, id=e["id"], month=e["month"], entry=e)
    for mark in marks[m:]:
        push(kind="mark", h=MARK_H, month=max(mark * 12, model["start"]), label=str(mark))
    if late:
        push(kind="after", h=MARK_H, label=f"after {label(model['end'])}")
        for e in late:
            push(kind="entry", h=ROW_H, id=e["id"], entry=e)
    bottom = y
    push(kind="end", h=MARK_H, month=model["end"] + 1, label=f"{label(model['end'])} (end)")

    center = lambda r: r["y"] + r["h"] / 2

    def y_month(month):                 # where a month begins: the first dated row at it
        r = next((r for r in rows if r["kind"] != "band" and r.get("month") is not None
                  and r["month"] >= month), None)
        return r["y"] if r else bottom

    slots = {t["id"]: 0 for t in tops}
    busy = {t["id"]: [[(float("-inf"), float("inf"))]] for t in tops}
    ends, tail = {}, {}
    for r in rows:
        if r["kind"] == "entry" and r["entry"]["kind"] == "node" and not hidden(r["id"]):
            host = line_of(r["id"])
            if host:
                tail[host] = max(tail.get(host, 0), r["y"] + r["h"])
    for r in rows:
        if r["kind"] != "entry" or r["entry"]["kind"] != "line" or hidden(r["id"]):
            continue
        t = lines[r["id"]]
        group = top_of(t["id"])
        parent = line_of(t["id"]) or group
        y1 = r["y"]
        y2 = bottom if t["last"] >= model["end"] else max(y_month(t["last"] + 1),
                                                          tail.get(t["id"], 0))
        ends[t["id"]] = (center(r), max(y2, center(r) + ROW_H / 2))
        columns = busy[group]
        s = slots.get(parent, 0) + 1
        while any(not (y2 <= a or y1 >= b) for a, b in (columns[s] if s < len(columns) else [])):
            s += 1
        while len(columns) <= s:
            columns.append([])
        columns[s].append((y1, y2 + 1))
        slots[t["id"]] = s

    heads, x = [], 0
    for t in tops:
        width = max(len(busy[t["id"]]) * COL_W, GROUP_MIN)
        heads.append({"id": t["id"], "card": t["card"], "x": x, "w": width,
                      "open": is_open(t["id"])})
        x += width + GAP
    group_x = {h["id"]: h["x"] for h in heads}
    x_of = lambda iid: group_x[top_of(iid)] + COL_W // 2 + slots[iid] * COL_W
    cards_x = x

    lanes = [{"id": t["id"], "x": x_of(t["id"]), "y1": HEAD_H, "y2": bottom, "top": True,
              "off": t["off"]} for t in tops]
    points, shown_cards = [], []
    for r in rows:
        if r["kind"] != "entry":
            continue
        e = r["entry"]
        shown_cards.append({"id": e["id"], "y": r["y"], "h": r["h"], "depth": depth(e["id"]),
                            "has_children": bool(cards.get(e["id"], {}).get("children")),
                            "open": is_open(e["id"])})
        if hidden(e["id"]):
            continue                                    # its card only
        px = x_of(line_of(e["id"]) or top_of(e["id"]))
        if e["kind"] == "line":
            t = lines[e["id"]]
            y1, y2 = ends[e["id"]]
            lx = x_of(e["id"])
            lanes.append({"id": e["id"], "x": lx, "px": px, "y1": y1, "y2": y2, "top": False,
                          "off": t["off"], "merge": t["last"] < model["end"],
                          "open": t["last"] >= model["end"]})
            px = lx
        points.append({"id": e["id"], "x": px, "y": center(r), "kind": e["kind"],
                       "depth": depth(e["id"])})
    return {"height": y + BOTTOM_PAD, "rows": rows, "lanes": lanes, "points": points,
            "cards": shown_cards, "heads": heads, "cards_x": cards_x, "y_month": y_month}


def colours(model):
    """id -> colour: each item timeline its own, in tree order; one-offs their line's."""
    colour, n = {}, 0
    for t in model["timelines"]:
        colour[t["id"]] = PALETTE[n % len(PALETTE)] if t["kind"] == "item" else TOP_COLOUR
        n += t["kind"] == "item"
    parent = {x["id"]: x["parent"] for x in model["nodes"]}
    for x in model["nodes"]:
        p = x["parent"]
        while p and p not in colour:
            p = parent.get(p)
        colour[x["id"]] = colour.get(p, TOP_COLOUR)
    return colour


def money(value):
    """A whole-dollar figure with its sign: "+6,100", "-220", "0"."""
    try:
        n = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return ""
    text = f"{abs(n):,.0f}"
    return ("+" if n > 0 else "-" if n < 0 else "") + text


def figure(card, collapsed):
    """(text, tip): the total of what a collapsed card hides (Σ), else its own estimate
    (as the card view's figure); "from"/"until" notes repeat the dates, so they are left
    out."""
    if collapsed and card.get("children") and card.get("total") is not None:
        return f"Σ {money(card['total'])}/mo", "the item and everything under it, per month (estimate)"
    e = card.get("estimate") or {}
    tip = "estimate per month; the run gives the exact amounts"
    if e.get("monthly") is not None:
        return f"{money(e['monthly'])}/mo", tip
    if e.get("oneOff") is not None:
        return f"one-off {money(e['oneOff'])}", tip
    if e.get("later"):
        return f"from {e['later']['at']}: {money(e['later']['monthly'])}/mo", tip
    note = e.get("note") or ""
    return ("" if note.startswith(("from", "until", "no start")) else note), tip


def lane_tip(model, lines, t):
    card = model["cards"].get(t["card"], {})
    if t["kind"] == "main":
        return f"{card.get('name')}: the household's timeline (shared items)"
    if t["kind"] == "person":
        return f"{card.get('name')}'s timeline (their own items)"
    parent = model["cards"].get((lines.get(t["parent"]) or {}).get("card") or t["parent"])
    return (f"{card.get('name')} ({card.get('type')}) · {card.get('dates')}"
            + (f" · belongs to {parent['name']}" if parent else "")
            + (" · switched off" if card.get("off") else ""))


MERGE_H = 12                    # a thin row where branches merge back into their parent
END_PLUS_H = 20                 # added to it for the "(+)" at a branch's end (decision 6)


def picture(model, view):
    """Everything the template draws, as rows (ADR-0075 decision 11): the fully expanded
    layout, each row carrying its own pieces of every line, branch, merge, node,
    connector and bracket, each tagged with ``under``: the items it sits under. The page
    hides a piece while any of those is collapsed, so expanding and collapsing need no
    request; rows close up by themselves. Switched-off items keep their row and card but
    get no line, node or column unless ``view`` asks to show them (switching is a
    command, so the page is drawn again anyway). ``view``: {"open": {id: bool},
    "showOff": bool}."""
    state = {"open": _known(view.get("open"), model), "showOff": bool(view.get("showOff"))}
    every = {i: True for i in model["cards"]} | {t["id"]: True for t in model["timelines"]}
    L = layout(model, every, hide_off=not state["showOff"])
    colour = colours(model)
    col = lambda iid: colour.get(iid, TOP_COLOUR)
    cards = model["cards"]
    lines = {t["id"]: t for t in model["timelines"]}
    nodes = {n["id"]: n for n in model["nodes"]}
    tops = [t["id"] for t in model["timelines"] if t["kind"] != "item"]
    parent_of = lambda iid: (lines.get(iid) or nodes.get(iid) or {}).get("parent")

    def under(iid):                                 # the items an item sits under
        found, p = [], parent_of(iid)
        while p:
            found.append(p)
            p = parent_of(p)
        return found

    is_off = lambda iid: bool(cards.get(iid, {}).get("off"))
    lanes = {ln["id"]: ln for ln in L["lanes"] if not ln["top"]}
    top_lanes = [ln for ln in L["lanes"] if ln["top"]]
    points = {p["id"]: p for p in L["points"]}
    depth = {c["id"]: c["depth"] for c in L["cards"]}

    # Rows, with a merge row where branches end (before the first row at or after it).
    plain = [r for r in L["rows"] if r["kind"] != "end"]
    merges = {}
    for ln in lanes.values():
        if ln["merge"]:
            at = next((i for i, r in enumerate(plain) if r["y"] >= ln["y2"]), len(plain))
            merges.setdefault(at, []).append(ln["id"])
    # A branch's end has a "(+)" for a trigger fired by that end, if it can take one.
    end_plus = lambda lid: "trigger" in (cards.get(lid, {}).get("adds") or [])
    rows = []
    for i, r in enumerate(plain + [None]):
        if i in merges:
            tall = any(end_plus(lid) for lid in merges[i])
            rows.append({"kind": "merge", "h": MERGE_H + (END_PLUS_H if tall else 0),
                         "merges": merges[i]})
        if r is not None:
            rows.append(dict(r))
    end = next(r for r in L["rows"] if r["kind"] == "end")
    rows.append(dict(end))
    index = {r["id"]: k for k, r in enumerate(rows) if r["kind"] == "entry"}
    merge_at = {lid: k for k, r in enumerate(rows) if r["kind"] == "merge" for lid in r["merges"]}

    def piece(lid, kind, d, **extra):
        return dict(extra, kind=kind, d=d, id=lid, x=lanes[lid]["x"], colour=col(lid),
                    under=under(lid), off=is_off(lid))

    spans = {lid: (index[lid], merge_at.get(lid, len(rows) - 1)) for lid in lanes}
    spans.update({t: (0, len(rows) - 1) for t in tops})

    def parent_line(lid):                       # the line a branch comes off and joins
        p = parent_of(lid)
        while p and p not in spans:
            p = parent_of(p)
        return p
    # A branch curves off its parent's line only if that line is already there (e.g. a
    # contribution may start before its account opens), and merges back only if it is
    # still there; otherwise it starts at its own node or ends at its own bottom.
    joins = {lid: (spans[parent_line(lid)][0] < spans[lid][0] if parent_line(lid) else False,
                   spans[parent_line(lid)][1] >= spans[lid][1] if parent_line(lid) else False)
             for lid in lanes}
    for k, r in enumerate(rows):
        h, c = r["h"], r["h"] // 2
        segs = [dict(kind="pass", d=f"M{ln['x']},0 V{h}", id=ln["id"], x=ln["x"],
                     colour=col(ln["id"]), under=[], off=False) for ln in top_lanes]
        for lid, (first, last) in spans.items():
            if lid not in lanes:
                continue                                    # main and persons: above
            ln = lanes[lid]
            x, px = ln["x"], ln["px"]
            off_start, on_end = joins[lid]
            if k == first:
                segs.append(piece(lid, "start", (f"M{px},{c - 12} C{px},{c} {x},{c - 12} {x},{c}"
                                                 if off_start else f"M{x},{c}") + f" V{h}"))
            elif first < k < last or (k == last and r["kind"] == "end" and ln["open"]):
                if r["kind"] == "end":
                    segs.append(piece(lid, "open", f"M{x},0 V6 M{x - 4},0 L{x},6 L{x + 4},0",
                                      anchor=(x, 0)))
                else:
                    segs.append(piece(lid, "pass", f"M{x},0 V{h}"))
            elif k == last and r["kind"] == "merge":
                e = h - MERGE_H                             # room above for an end "(+)"
                plus = dict(x=x, y=e // 2, name=cards[lid]["name"]) if e and end_plus(lid) else None
                if on_end:
                    segs.append(piece(lid, "merge", f"M{x},0 V{e} C{x},{h} {px},{e} {px},{h}",
                                      anchor=(px, h), plus=plus))
                else:                                       # its parent's line has ended
                    segs.append(piece(lid, "merge", f"M{x},0 V{e + MERGE_H // 2}",
                                      anchor=(x, e + MERGE_H // 2), plus=plus))
        r["segs"] = segs
        if r["kind"] == "entry":
            iid, card = r["id"], cards[r["id"]]
            p = points.get(iid)                     # none: switched off, not drawn
            text, tip = figure(card, False)
            closed = figure(card, True)[0] if card.get("children") else None
            set_by = "; ".join(x for x in (card.get("starts_by") and f"starts: ⚡ {card['starts_by']}",
                                           card.get("ends_by") and f"ends: ⚡ {card['ends_by']}") if x)
            r.update(card=card, under=under(iid), colour=col(iid), off=is_off(iid),
                     node=p and dict(p, colour=col(iid), adds=bool(card.get("adds")),
                                     fires=bool(card.get("fires")),
                                     name=card.get("name")),
                     indent=depth[iid] * INDENT, figure=text, figure_closed=closed,
                     figure_tip=tip,
                     title=(f"{card['name']} · {card['type']} · {text + ' · ' if text else ''}"
                            f"{card['dates']}" + (f" ({set_by})" if set_by else "")))
        else:
            r["under"] = []
            r["text"] = {"end": "end", "band": "before", "after": "after"}.get(
                r["kind"], r.get("label", ""))

    # Brackets: an expanded card tied to its children right of the cards; overlapping
    # ones in separate columns, in order of their top.
    found = []
    for iid, k in index.items():
        kids = [index[c] for c in cards[iid].get("children", []) if c in index]
        if kids:
            found.append({"id": iid, "top": k, "bottom": max(kids), "ties": set(kids)})
    found.sort(key=lambda b: b["top"])
    used = []
    for b in found:
        column = 0
        while column < len(used) and any(b["top"] <= e and b["bottom"] >= t for t, e in used[column]):
            column += 1
        if column == len(used):
            used.append([])
        used[column].append((b["top"], b["bottom"]))
        x = 8 + column * BRACKET_GAP
        for k in range(b["top"], b["bottom"] + 1):
            h, c = rows[k]["h"], rows[k]["h"] // 2
            y1 = c if k == b["top"] else 0
            y2 = c if k == b["bottom"] else h
            d = f"M{x},{y1} V{y2}" + (f" M0,{c} H{x}" if k == b["top"] or k in b["ties"] else "")
            rows[k].setdefault("brackets", []).append(
                {"d": d, "colour": col(b["id"]), "under": under(b["id"]) + [b["id"]],
                 "dot": c if k in b["ties"] else None})
    bracket_w = 16 + len(used) * BRACKET_GAP

    for h in L["heads"]:
        card = cards[h["card"]]
        h.update(card=card, figure=(f"Σ {money(card['total'])}/mo" if card.get("total") is not None
                                    else figure(card, False)[0]))
    for ln in top_lanes + list(lanes.values()):
        t = lines[ln["id"]]
        ln.update(tip=lane_tip(model, lines, t), card=t["card"],
                  type=cards.get(t["card"], {}).get("type", ""))
    tips = {ln["id"]: ln for ln in top_lanes + list(lanes.values())}
    is_open = lambda iid: state["open"].get(iid, iid in tops)
    hidden = lambda ids: any(not is_open(i) for i in ids)
    return {"rows": rows, "heads": L["heads"], "graph_w": L["cards_x"], "gutter": GUTTER,
            "head_h": HEAD_H, "card_min": CARD_MIN, "card_max": CARD_MAX,
            "bracket_w": bracket_w, "colour": colour, "tops": tops,
            # lane id -> [tooltip, icon type, card id, colour], for the tooltip and clicks
            "tip_map": {i: [ln["tip"], ln["type"], ln["card"], col(i)] for i, ln in tips.items()},
            "triggers": model["triggers"], "view": state, "is_open": is_open,
            "hidden": hidden}


def _known(open_state, model):
    """The expanded state kept for the tab: only ids this scenario has (another scenario
    loaded in the tab may reuse ids)."""
    known = set(model["cards"]) | {t["id"] for t in model["timelines"]}
    return {k: bool(v) for k, v in (open_state or {}).items() if k in known}
