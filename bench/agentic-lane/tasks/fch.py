"""fch: the second stage's set. Twenty-four questions over a store's sales and stock ledgers, where one lookup
returns dozens of rows and the answer is arithmetic over all of them. The reply ends `ANSWER: n`."""

import datetime
import json
import math
import random

from tasks.fc import task, tool

MONTHS = ("2026-03", "2026-07")
SKUS = ("SKU-104", "SKU-117", "SKU-131", "SKU-142", "SKU-158", "SKU-163")
CHANNELS = ("online", "shop", "wholesale")
LEDGERS = SKUS[:2]


def build() -> dict:
    """List prices, two months of sales and two stock ledgers, from one fixed seed."""
    rng = random.Random(20261129)
    prices = {sku: rng.randrange(799, 45999) for sku in SKUS}
    sales = {}
    for month in MONTHS:
        rows = [
            {
                "day": rng.randrange(1, 29),
                "sku": sku,
                "quantity": rng.randrange(1, 49),
                "unit_price_cents": prices[sku] - rng.choice((0, 0, 0, 150, 499)),
                "channel": rng.choice(CHANNELS),
            }
            for sku in rng.choices(SKUS, k=rng.randrange(38, 47))
        ]
        rows.sort(key=lambda row: row["day"])
        sales[month] = [{"sale_id": f"S-{month[5:]}{at:03d}", **row} for at, row in enumerate(rows, 1)]
    stock = {}
    for sku in LEDGERS:
        level = opening = rng.randrange(120, 400)
        day, movements = datetime.date(2026, 1, 2), []
        for _ in range(rng.randrange(32, 41)):
            day += datetime.timedelta(days=rng.randrange(1, 12))
            change = rng.randrange(40, 260) if level < 90 or rng.random() < 0.25 else -rng.randrange(5, min(level, 95))
            level += change
            movements.append(
                {"date": day.isoformat(), "change": change, "reason": "delivery" if change > 0 else "sold"}
            )
        stock[sku] = {"opening_stock": opening, "movements": movements}
    return {"prices": prices, "sales": sales, "stock": stock}


STORE = build()


def lookup(name: str, args: dict) -> str:
    """One lookup, as the JSON text the model reads; an unknown key is an error object."""
    key = {"list_sales": "month", "list_stock_movements": "sku", "get_product": "sku"}[name]
    table = {"list_sales": "sales", "list_stock_movements": "stock", "get_product": "prices"}[name]
    found = STORE[table].get(args[key])
    if found is None:
        return json.dumps({"error": f"no {key} {args[key]!r}"})
    if name == "list_sales":
        return json.dumps({"month": args[key], "sales": found})
    if name == "list_stock_movements":
        return json.dumps({"sku": args[key], **found})
    return json.dumps({"sku": args[key], "list_price_cents": found})


TOOLS = (
    tool(
        "list_sales", "Every sale of a month (YYYY-MM): id, day, sku, quantity, unit price in cents, channel.", "month"
    ),
    tool("list_stock_movements", "A product's opening stock and its dated stock movements (units in or out).", "sku"),
    tool("get_product", "One product's list price in cents.", "sku"),
)


def totals(month: str, wanted=lambda row: True) -> list[int]:
    return [row["quantity"] * row["unit_price_cents"] for row in STORE["sales"][month] if wanted(row)]


def median(month: str) -> int:
    values = sorted(totals(month))
    half = len(values) // 2
    return values[half] if len(values) % 2 else (values[half - 1] + values[half]) // 2


def deviation(month: str) -> int:
    values = totals(month)
    n = len(values)
    return math.isqrt(n * sum(v * v for v in values) - sum(values) ** 2) // n


def commission(month: str) -> int:
    return sum(v * 2 // 100 if v < 10_000 else v * 35 // 1000 if v < 100_000 else v * 5 // 100 for v in totals(month))


def second_best(month: str) -> int:
    revenue = {sku: sum(totals(month, lambda row, sku=sku: row["sku"] == sku)) for sku in SKUS}
    ranked = sorted(revenue, key=revenue.get, reverse=True)
    if len(set(revenue.values())) != len(revenue):
        raise ValueError("two products tie on revenue")
    return sum(row["quantity"] for row in STORE["sales"][month] if row["sku"] == ranked[1])


def average_price(sku: str) -> int:
    rows = [row for month in MONTHS for row in STORE["sales"][month] if row["sku"] == sku]
    return sum(row["quantity"] * row["unit_price_cents"] for row in rows) // sum(row["quantity"] for row in rows)


def lowest(sku: str) -> int:
    level, seen = STORE["stock"][sku]["opening_stock"], []
    for movement in STORE["stock"][sku]["movements"]:
        level += movement["change"]
        seen.append(level)
    return min(seen)


def days(sku: str) -> list[datetime.date]:
    return [datetime.date.fromisoformat(movement["date"]) for movement in STORE["stock"][sku]["movements"]]


def grown(sku: str, tenths_of_bp: int, months: int) -> int:
    price = STORE["prices"][sku]
    for _ in range(months):
        price += price * tenths_of_bp // 100_000
    return price


def payment(sku: str) -> int:
    return -(-STORE["prices"][sku] * 25 // 18 // 100) * 100


def interest(sku: str) -> int:
    balance, paid = STORE["prices"][sku] * 25, 0
    while balance > 0:
        charge = balance * 12 // 1000
        paid += charge
        balance = max(0, balance + charge - payment(sku))
    return paid


def questions() -> list[tuple[str, int]]:
    out = []
    for month in MONTHS:
        out += [
            (
                f"What was the total revenue of {month}, in cents? Revenue is the sum over the month's sales of "
                "quantity times unit price.",
                sum(totals(month)),
            ),
            (
                f"What is the median line total of the sales in {month}, in cents? A sale's line total is quantity "
                "times unit price. If the number of sales is even, give the mean of the two middle line totals, "
                "rounded down to a whole cent.",
                median(month),
            ),
            (
                f"What is the population standard deviation of the line totals (quantity times unit price, in cents) "
                f"of the sales in {month}? Round it down to a whole cent.",
                deviation(month),
            ),
            (
                f"What share of {month}'s revenue (quantity times unit price, summed over sales) came through the "
                "'online' channel? Answer in basis points (hundredths of a percent), rounded down.",
                10_000 * sum(totals(month, lambda row: row["channel"] == "online")) // sum(totals(month)),
            ),
            (
                f"What is the total sales commission for {month}, in cents? Each sale earns a commission on its line "
                "total (quantity times unit price): 2% when the line total is under 10,000 cents, 3.5% from 10,000 to "
                "under 100,000 cents, and 5% from 100,000 cents up. Round each sale's commission down to a whole cent, "
                "then add them up.",
                commission(month),
            ),
            (
                f"Rank the products by their revenue in {month} (quantity times unit price, summed over the month's "
                "sales). How many units of the product with the second-highest revenue were sold that month?",
                second_best(month),
            ),
        ]
    for sku, (tenths, months) in zip(LEDGERS, ((1750, 30), (850, 42)), strict=True):
        first, last = min(days(sku)), max(days(sku))
        gaps = [(b - a).days for a, b in zip(days(sku), days(sku)[1:], strict=False)]
        out += [
            (
                f"Across {MONTHS[0]} and {MONTHS[1]} together, what was the average unit price paid for {sku}, "
                "weighted by quantity (its revenue divided by its units sold), in cents, rounded down?",
                average_price(sku),
            ),
            (
                f"Starting from its opening stock and applying each stock movement of {sku} in order, what is the "
                "lowest stock level reached after any movement?",
                lowest(sku),
            ),
            (
                f"How many of {sku}'s stock movements are dated on a Saturday or a Sunday?",
                sum(1 for day in days(sku) if day.weekday() >= 5),
            ),
            (
                f"What is the longest gap, in days, between two consecutive stock movements of {sku}, plus the number "
                "of days from its first movement to its last? Give the sum of those two numbers.",
                max(gaps) + (last - first).days,
            ),
            (
                f"The list price of {sku} is raised by {tenths / 1000:g}% every month, and each month's rise is "
                f"rounded down to a whole cent before it is added. What is the price, in cents, after {months} months?",
                grown(sku, tenths, months),
            ),
            (
                f"A customer buys 25 units of {sku} at its list price on credit. Each month, interest of 1.2% of the "
                "outstanding balance, rounded down to a whole cent, is added to the balance, and then a payment of "
                f"{payment(sku)} cents is taken (the last payment is whatever is left). How much interest, in cents, "
                "is charged in total by the time the balance is zero?",
                interest(sku),
            ),
        ]
    return out


TASKS = [task(at, *question, family="fch", tools=TOOLS, lookup=lookup) for at, question in enumerate(questions(), 1)]
