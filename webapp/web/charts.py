"""Charts drawn on the server as SVG (ADR-0078).

A chart is a spec (``line_chart`` / ``stacked_chart``): the drawing's geometry (ticks,
paths, end labels, a hover column per month) for ``templates/_charts.html`` to print. No
engine imports (ADR-0069): the data is what the API answered. Money in whole dollars.

``run_charts`` and ``break_even_charts`` turn the two pages' data into their charts.
"""
import math

W, H = 760, 300                       # the drawing's own units; the page scales it
LEFT, RIGHT, TOP, BOTTOM = 64, 130, 14, 28
X0, X1, Y0, Y1 = LEFT, W - RIGHT, TOP, H - BOTTOM
TIP_W, TIP_ROW = 214, 17              # the readout's width and row height
MAX_COLUMNS = 140                     # hover columns: a month each, or every few months (>= 4px wide)
MIN_GAP = 14                          # end labels closer than this (px) are left to the legend


def full(value):
    """12,345 / -12,345 (whole dollars)."""
    return f"{round(value):,}"


def compact(value):
    """An axis label: in full under 10,000, then 12K / 1.5M."""
    a = abs(value)
    if a >= 1_000_000:
        return f"{value / 1_000_000:g}M"
    if a >= 10_000:
        return f"{value / 1_000:g}K"
    return f"{round(value):,}"


def _ticks(lo, hi, want=5):
    """(low, high, step): clean numbers that cover [lo, hi] and include zero."""
    lo, hi = min(lo, 0.0), max(hi, 0.0)
    if hi == lo:
        hi = lo + 1
    raw = (hi - lo) / want
    power = 10 ** math.floor(math.log10(raw))
    step = next(m * power for m in (1, 2, 2.5, 5, 10) if m * power >= raw)
    return math.floor(lo / step) * step, math.ceil(hi / step) * step, step


def _x_ticks(months):
    """Year marks at the Januaries, every 1 / 2 / 5 / 10 years by the span."""
    years = len(months) / 12
    step = 1 if years <= 8 else 2 if years <= 16 else 5 if years <= 40 else 10
    return [(i, m[:4]) for i, m in enumerate(months)
            if m[5:7] == "01" and int(m[:4]) % step == 0]


def _spec(months, series, lo, hi, *, stacked, marks, title, sub, alt, total=None, note=None):
    n = len(months)
    low, high, step = _ticks(lo, hi)
    xs = [X0 + (X1 - X0) * (i / (n - 1) if n > 1 else 0.5) for i in range(n)]
    y = lambda v: Y1 - (v - low) / (high - low) * (Y1 - Y0)

    yticks, v = [], low
    while v <= high + step / 2:
        yticks.append({"y": round(y(v), 1), "label": compact(v), "zero": abs(v) < step / 1000})
        v += step
    xticks = [{"x": round(xs[i], 1), "label": label} for i, label in _x_ticks(months)]

    # The marks: lines, or bands stacked up from zero (negatives down from it).
    drawn, ends = [], []
    pos, neg = [0.0] * n, [0.0] * n
    for s in series:
        vals = [0.0 if v is None else v for v in s["values"]]
        if stacked:
            lower, upper, edge = [], [], []
            for i, v in enumerate(vals):
                if v >= 0 and not s.get("below"):      # "below": always stacked down from zero
                    lower.append(pos[i]); pos[i] += v; upper.append(pos[i]); edge.append(upper[i])
                else:
                    upper.append(neg[i]); neg[i] += v; lower.append(neg[i]); edge.append(lower[i])
            top = " ".join(f"{xs[i]:.1f},{y(u):.1f}" for i, u in enumerate(upper))
            bottom = " ".join(f"{xs[i]:.1f},{y(l):.1f}" for i, l in reversed(list(enumerate(lower))))
            line = "M" + " L".join(f"{xs[i]:.1f},{y(e):.1f}" for i, e in enumerate(edge))
            drawn.append({"cls": s["cls"], "d": line, "area": f"M{top} L{bottom} Z"})
            last = (y(upper[-1]) + y(lower[-1])) / 2
        else:
            line = "M" + " L".join(f"{xs[i]:.1f},{y(v):.1f}" for i, v in enumerate(vals))
            drawn.append({"cls": s["cls"], "d": line, "area": None})
            last = y(vals[-1])
        ends.append((last, s["label"]))
    labels, taken = [], None                 # direct labels at the right end, never stacked
    for ypx, label in sorted(ends):
        if taken is None or ypx - taken >= MIN_GAP:
            labels.append({"x": round(X1 + 8, 1), "y": round(ypx + 4, 1), "text": label})
            taken = ypx

    dots = []
    for m in marks:                          # a dot on a series at a month (break-even)
        i = months.index(m["month"])
        v = series[m["series"]]["values"][i]
        dots.append({"x": round(xs[i], 1), "y": round(y(v), 1), "cls": m["cls"]})

    # One hover column per month (or per few): a crosshair and a readout of every series.
    stride = max(1, math.ceil(n / MAX_COLUMNS))
    half = (X1 - X0) / max(n - 1, 1) * stride / 2
    columns = []
    for i in range(0, n, stride):
        rows = [{"cls": s["cls"], "label": s["label_tip"] if "label_tip" in s else s["label"],
                 "value": full(abs(s["values"][i]) if s.get("magnitude") else s["values"][i])}
                for s in series if s["values"][i] is not None]
        if total:
            rows.insert(0, {"cls": "total", "label": total["label"],
                            "value": full(sum(s["values"][i] or 0 for s in series))})
        left = xs[i] > (X0 + X1) / 2
        columns.append({"x": round(xs[i], 1), "half": round(half, 1), "month": months[i],
                        "rows": rows, "tx": -(TIP_W + 10) if left else 10,
                        "h": 10 + TIP_ROW * (len(rows) + 1)})
    return {"w": W, "h": H, "x0": X0, "x1": X1, "y0": Y0, "y1": Y1, "title": title,
            "sub": sub, "alt": alt, "note": note, "yticks": yticks, "xticks": xticks,
            "marks": drawn, "labels": labels, "dots": dots, "columns": columns,
            "tip_w": TIP_W, "tip_row": TIP_ROW, "dot_legend": [m for m in marks],
            "legend": [{"cls": s["cls"], "label": s["label"]} for s in series]}


def line_chart(months, series, *, title, sub="", marks=(), note=None):
    """``series``: [{"cls": "s1".., "label", "values": [number | None, ...]}]."""
    numbers = [v for s in series for v in s["values"] if v is not None]
    alt = f"{title}, {months[0]} to {months[-1]}: " + "; ".join(s["label"] for s in series)
    return _spec(months, series, min(numbers), max(numbers), stacked=False, marks=list(marks),
                 title=title, sub=sub, alt=alt, note=note)


def stacked_chart(months, series, *, title, sub="", total=None, note=None):
    """Bands stacked up from zero (a series whose values are negative stacks down from it)."""
    n = len(months)
    up = [sum(s["values"][i] for s in series if s["values"][i] > 0 and not s.get("below"))
          for i in range(n)]
    down = [sum(s["values"][i] for s in series if s["values"][i] < 0 or s.get("below"))
            for i in range(n)]
    alt = f"{title}, {months[0]} to {months[-1]}: " + "; ".join(s["label"] for s in series)
    return _spec(months, series, min(down), max(up), stacked=True, marks=[], title=title,
                 sub=sub, alt=alt, total=total, note=note)


def _float(value):
    return None if value is None else float(value)


def run_charts(rows, dollars_of):
    """The Run page's charts (ADR-0078 decision 2), or [] when there are fewer than two months."""
    if len(rows) < 2:
        return []
    months = [r["month"] for r in rows]
    col = lambda key, sign=1: [sign * float(r[key]) for r in rows]
    return [
        line_chart(months, [
            {"cls": "s1", "label": "Net worth", "values": col("netWorth")},
            {"cls": "s2", "label": f"In {dollars_of} dollars", "values": col("realNetWorth")}],
            title="Net worth", sub="nominal, and in today's dollars"),
        stacked_chart(months, [
            {"cls": "s1", "label": "Cash", "values": col("cash")},
            {"cls": "s2", "label": "Investments", "values": col("investments")},
            {"cls": "s3", "label": "Property & vehicles", "values": col("assets")},
            {"cls": "s4", "label": "Debts", "values": col("debts", -1), "magnitude": True,
             "below": True}],
            title="What it is made of", sub="debts below zero", total={"label": "Net worth"}),
    ]


def break_even_charts(view, from_month=12):
    """A property's charts (ADR-0078 decision 3): [] when there is nothing to draw. The
    rent equivalent starts at ``from_month`` months owned."""
    rows = view.get("rows") or []
    if len(rows) < 2:
        return []
    months = [r["month"] for r in rows]
    summary = view.get("summary", {}).get("breakEvenMonth", {})
    marks = []
    for key, cls, label in (("ownership", "s2", "owner costs"), ("all", "s3", "all costs")):
        month = summary.get(key)
        if month in months:
            marks.append({"month": month, "series": 0, "cls": cls,
                          "label": f"Breaks even from {month} ({label})"})
    merged = marks[0]["month"] == marks[1]["month"] if len(marks) == 2 else False
    if merged:
        marks = [dict(marks[0], label=f"Breaks even from {marks[0]['month']}, with owner "
                                      "costs and with all costs")]
    same = "Owner costs and all costs are the same here (no expense a renter also pays), so " \
           "one line covers the other."
    same_invested = all(r["ownership"]["netInvestment"] == r["all"]["netInvestment"] for r in rows)
    first = line_chart(months, [
        {"cls": "s1", "label": "Net proceeds", "values": [float(r["netProceeds"]) for r in rows]},
        {"cls": "s2", "label": "Invested, owner costs",
         "values": [float(r["ownership"]["netInvestment"]) for r in rows]},
        {"cls": "s3", "label": "Invested, all costs",
         "values": [float(r["all"]["netInvestment"]) for r in rows]}],
        title="Net proceeds and invested", sub="where they cross, owning breaks even", marks=marks,
        note=same if same_invested else None)
    later = [r for r in rows if r["monthsOwned"] >= from_month]
    charts = [first]
    if len(later) >= 2:
        charts.append(line_chart([r["month"] for r in later], [
            {"cls": "s2", "label": "Owner costs",
             "values": [float(r["ownership"]["rentEquivalent"]) for r in later]},
            {"cls": "s3", "label": "All costs",
             "values": [float(r["all"]["rentEquivalent"]) for r in later]}],
            title="Rent equivalent per month", sub="negative: owning is ahead",
            note=f"From the {from_month}th month owned: in the first months one-off costs "
                 "spread over a few months make it swing too widely to read; the table "
                 "has every month."
                 + (" " + same if all(r["ownership"]["rentEquivalent"] == r["all"]["rentEquivalent"]
                                       for r in later) else "")))
    return charts
