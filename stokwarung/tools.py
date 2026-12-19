"""Real tools the agent calls. Supplier price keys are slugs; the v1 agent
passes display names and breaks — that broken tool call is the bug the
traces expose."""
import csv, json, pathlib, re

DATA = pathlib.Path(__file__).resolve().parent.parent / "data"


def slugify(name):
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def read_ledger():
    """Full 14-day sales ledger as raw rows (big payload)."""
    with open(DATA / "ledger.csv") as f:
        return list(csv.DictReader(f))


def ledger_summary():
    """Per-item average daily sales — the compact form v2 uses."""
    rows = read_ledger()
    totals, days = {}, set()
    for r in rows:
        totals[r["item"]] = totals.get(r["item"], 0) + int(r["qty_sold"])
        days.add(r["date"])
    return {item: round(total / len(days), 2) for item, total in totals.items()}


def check_stock():
    with open(DATA / "stock.csv") as f:
        return {r["item"]: int(r["stock_on_hand"]) for r in csv.DictReader(f)}


def supplier_price(item_key):
    """Price lookup by slug key. Raises KeyError for display names."""
    prices = json.loads((DATA / "supplier_prices.json").read_text())
    if item_key not in prices:
        raise KeyError(f"unknown supplier item key: {item_key!r}")
    return prices[item_key]


def draft_order(lines):
    """lines: [(item, qty, unit_price)] -> WhatsApp-ready order text."""
    total = sum(q * p for _, q, p in lines)
    body = "\n".join(f"- {item} x{qty} @ Rp{price:,} = Rp{qty*price:,}"
                     for item, qty, price in lines)
    return f"Halo, mau pesan:\n{body}\nTotal: Rp{total:,}"
