"""The Timeline tab's picture (ADR-0075, amended 2026-12-02: built on the server): the
API's model (``timeline_builder.py``) and the view state (which cards are expanded,
whether switched-off items are drawn) laid out into rows, columns and shapes that
``templates/_timeline.html`` draws as SVG and HTML. No engine imports (ADR-0069).

- Time runs down (decision 1): an "entry" row for each start of an item that lasts and
  each one-off node that is shown, in order of month; a mark row every 5 years (and the
  horizon's first year); nothing else, so empty years shrink to their mark. Items that
  start before the horizon or have no date in it sit in a band at the top (decision 8).
- Within a month, one-off events (a retirement, a sale) come first, so what they start
  or end that month is drawn after them; then the starts of lines; then one-offs on a
  line that starts that same month (e.g. a cost at a purchase).
- Columns: the main timeline, then each person's, each followed by the branches that
  belong to it (decision 2). A branch takes the first free column right of its parent's
  (free: no other branch there overlaps it in time), so lines never cross one another's
  columns and every card has its own row. A line runs on past the last one-off drawn
  on it (e.g. a house's sale and selling costs, the month after its last month) and
  merges back only below it.
- A card's children are shown only while it is expanded (decision 5); the main and
  person timelines are expanded unless collapsed. Switched-off items keep their card
  but get no line, node or column unless the view asks to show them.
"""
from decimal import Decimal, InvalidOperation

from .icons import COLOUR as ICON_COLOUR

ROW_H, MARK_H, HEAD_H, COL_W, GROUP_MIN, GAP, BOTTOM_PAD = 50, 22, 58, 20, 156, 24, 24
GUTTER = 64                     # the year labels, left of the timelines
INDENT = 14                     # px a child card is indented per level
BRACKET_GAP = 9                 # px between bracket columns right of the cards
CARD_MIN, CARD_MAX = 430, 650   # a card's width, as the page leaves room (CSS clamp)
# Each item timeline has its own colour (owner's request: no repeats side by side), in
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
    early = sorted((e for e in entries if e["before"]), key=key)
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
    x_of = lambda iid: group_x[top_of(iid)] + COL_W / 2 + slots[iid] * COL_W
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


def brackets(model, L):
    """An expanded card joined to its shown children by a bracket right of the cards
    (owner's request): a vertical line, a tie to the card and each child. Brackets whose
    spans overlap get separate columns, in order of their top (an enclosing group left of
    the groups inside it)."""
    shown = {c["id"]: c for c in L["cards"]}
    mid = lambda c: c["y"] + c["h"] / 2
    found = []
    for c in L["cards"]:
        kids = [shown[k] for k in model["cards"].get(c["id"], {}).get("children", []) if k in shown]
        if c["open"] and kids:
            ties = [mid(k) for k in kids]
            found.append({"id": c["id"], "top": mid(c), "bottom": max(ties), "ties": ties})
    found.sort(key=lambda b: b["top"])
    used = []
    for b in found:
        col = 0
        while col < len(used) and any(b["top"] <= e + 6 and b["bottom"] >= t - 6
                                      for t, e in used[col]):
            col += 1
        if col == len(used):
            used.append([])
        used[col].append((b["top"], b["bottom"]))
        b["column"] = col
    return found, len(used)


def arrows(model, L):
    """Each trigger's arrow (decision 7), shown by the page while one of its two cards is
    hovered, focused or open: from the event's node (or its end, when it fires on it) to
    the start or end it sets; an end is where a branch merges back into its parent's
    line, or the bottom of a branch still running at the horizon end. The curve leaves
    the node to the left and comes into its target from the side facing the node."""
    lanes = {ln["id"]: ln for ln in L["lanes"] if not ln["top"]}
    points = {p["id"]: p for p in L["points"]}

    def at(iid, end):
        lane = lanes.get(iid) if end else None
        if lane:
            return (lane["px"] if lane["merge"] else lane["x"]), lane["y2"]
        p = points.get(iid)
        return (p["x"], p["y"]) if p else None
    found = []
    for t in model["triggers"]:
        a, b = at(t["event"], t["onEnd"]), at(t["target"], t["end"])
        if not a or not b:
            continue                                    # one end is hidden
        dx = b[0] - a[0]
        reach = max(28, abs(dx) * 0.45)
        side = 1 if dx < 0 else -1
        found.append({"id": t["id"], "name": t["name"], "off": t["off"],
                      "ends": f"{t['event']} {t['target']}",
                      "d": f"M{a[0]},{a[1]} C{a[0] - reach},{a[1]} "
                           f"{b[0] + side * reach},{b[1]} {b[0]},{b[1]}"})
    return found


def picture(model, view):
    """Everything the template draws: the layout plus colours, shapes, figures, tips,
    brackets and arrows. ``view``: {"open": {id: bool}, "showOff": bool}."""
    L = layout(model, view.get("open"), hide_off=not view.get("showOff"))
    colour = colours(model)
    col = lambda iid: colour.get(iid, TOP_COLOUR)
    lines = {t["id"]: t for t in model["timelines"]}
    found, columns = brackets(model, L)
    bracket_w = 16 + columns * BRACKET_GAP
    for lane in L["lanes"]:
        t = lines[lane["id"]]
        lane.update(colour=col(lane["id"]), card=t["card"], tip=lane_tip(model, lines, t),
                    type=model["cards"].get(t["card"], {}).get("type", ""))
        if not lane["top"]:
            d = (f"M{lane['px']},{lane['y1'] - 12} C{lane['px']},{lane['y1']} "
                 f"{lane['x']},{lane['y1'] - 12} {lane['x']},{lane['y1']}"
                 f" L{lane['x']},{lane['y2'] - 12 if lane['merge'] else lane['y2']}")
            if lane["merge"]:
                d += (f" C{lane['x']},{lane['y2']} {lane['px']},{lane['y2'] - 12} "
                      f"{lane['px']},{lane['y2']}")
            lane["d"] = d
    for p in L["points"]:
        card = model["cards"].get(p["id"], {})
        p.update(colour=col(p["id"]), off=card.get("off"), name=card.get("name"),
                 adds=bool(card.get("adds")), guide_x=L["cards_x"] + p["depth"] * INDENT)
    for c in L["cards"]:
        card = model["cards"][c["id"]]
        text, tip = figure(card, c["has_children"] and not c["open"])
        set_by = "; ".join(x for x in (card.get("starts_by") and f"starts: ⚡ {card['starts_by']}",
                                       card.get("ends_by") and f"ends: ⚡ {card['ends_by']}") if x)
        c.update(card=card, colour=col(c["id"]), indent=c["depth"] * INDENT, figure=text,
                 figure_tip=tip,
                 title=(f"{card['name']} · {card['type']} · {text + ' · ' if text else ''}"
                        f"{card['dates']}" + (f" ({set_by})" if set_by else "")))
    for h in L["heads"]:
        card = model["cards"][h["card"]]
        h.update(card=card, figure=(f"Σ {money(card['total'])}/mo" if card.get("total") is not None
                                    else figure(card, False)[0]))
    for b in found:
        b.update(colour=col(b["id"]), x=8 + b["column"] * BRACKET_GAP)
    marks = [dict(r, text="end" if r["kind"] == "end" else "before" if r["kind"] == "band"
                  else r["label"]) for r in L["rows"] if r["kind"] != "entry"]
    return dict(L, marks=marks, brackets=found, bracket_w=bracket_w, colour=colour,
                arrows=arrows(model, L), gutter=GUTTER, card_min=CARD_MIN, card_max=CARD_MAX,
                width=GUTTER + L["cards_x"] + CARD_MAX + bracket_w,
                icon_colour=ICON_COLOUR, view={"open": _known(view.get("open"), model),
                                               "showOff": bool(view.get("showOff"))})


def _known(open_state, model):
    """The expanded state kept for the tab: only ids this scenario has (another scenario
    loaded in the tab may reuse ids)."""
    known = set(model["cards"]) | {t["id"] for t in model["timelines"]}
    return {k: bool(v) for k, v in (open_state or {}).items() if k in known}
