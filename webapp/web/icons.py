"""Item-type icons for the Timeline tab (ADR-0075 decision 4): which icon file each item
type uses (``static/icons/``, Material Design Icons, see its README) and its colour, by
what the item does: money in green, money out red, accounts and limits blue, assets
brown, events amber, people and settings grey. The page draws them once as an SVG sprite
(``<symbol id="tb-ic-<type>">``) and uses them everywhere with ``<use>``.
"""
import functools
import pathlib
import re

FOLDER = pathlib.Path(__file__).resolve().parent / "static" / "icons"
ICON = {
    "scenario": "cog", "person": "account", "retirement": "beach", "income": "briefcase",
    "pension": "hand-coin", "account": "bank", "contribution": "bank-plus",
    "withdrawal": "bank-minus", "transfer": "bank-transfer", "expense": "cart",
    "associatedExpense": "receipt-text", "associatedCost": "cash-minus",
    "associatedIncome": "cash-plus", "associatedOneOff": "gift", "property": "home",
    "vehicle": "car", "mortgage": "file-percent", "renewal": "autorenew",
    "extraPayment": "cash-fast", "lumpSum": "cash-multiple", "sale": "tag",
    "improvement": "hammer-wrench", "marketAdjustment": "chart-line", "adjustment": "tune",
    "cashBalance": "wallet", "contributionRoom": "gauge", "contributionLimit": "gauge",
    "trigger": "flash",
}
DOT = "M12,8A4,4 0 1,1 12,16A4,4 0 1,1 12,8Z"           # a type without an icon
GROUPS = {
    "#2e7d32": ("income", "pension", "associatedIncome", "associatedOneOff", "withdrawal",
                "sale"),
    "#c62828": ("expense", "associatedExpense", "associatedCost", "mortgage", "renewal",
                "extraPayment", "lumpSum", "improvement"),
    "#1565c0": ("account", "contribution", "transfer", "cashBalance", "contributionRoom",
                "contributionLimit"),
    "#795548": ("property", "vehicle", "marketAdjustment"),
    "#b8860b": ("retirement", "trigger", "adjustment"),
    "#555555": ("person", "scenario"),
}
COLOUR = {t: colour for colour, types in GROUPS.items() for t in types}


@functools.lru_cache(maxsize=None)
def path(name):
    """The path data of an icon file (each holds one 24x24 <path>)."""
    return re.search(r' d="([^"]+)"', (FOLDER / f"{name}.svg").read_text()).group(1)


def sprite(types):
    """(type, path, colour) for each type in ``types`` (a dot for one without an icon)."""
    return [(t, path(ICON[t]) if t in ICON else DOT, COLOUR.get(t, "#555555"))
            for t in sorted(set(types))]
