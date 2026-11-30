"""fc: eight questions over a synthetic store, answered through lookup functions alone. The reply ends `ANSWER: n`."""

import json
import math
import random
import re
from collections.abc import Callable
from pathlib import Path

from tasks import Task, write

CATEGORIES = ("tools", "garden", "kitchen", "office", "outdoor")
ZONES = ("north", "south", "east", "west", "islands")


def build() -> dict:
    """The store: products, customers, orders, tax and shipping tables, from one fixed seed."""
    rng = random.Random(20261128)
    products = {
        f"SKU-{n:03d}": {
            "name": f"{rng.choice(('steel', 'oak', 'compact', 'heavy', 'folding', 'braided'))} item {n}",
            "category": rng.choice(CATEGORIES),
            "unit_price_cents": rng.randrange(349, 48999),
            "weight_grams": rng.randrange(40, 9500),
        }
        for n in range(1, 61)
    }
    customers = {
        f"C{n:03d}": {"name": f"Customer {n}", "zone": rng.choice(ZONES), "tier": rng.choice(("basic", "plus"))}
        for n in range(1, 21)
    }
    orders = {}
    for n in range(1, 91):
        skus = rng.sample(sorted(products), rng.randrange(3, 7))
        orders[f"O-{1000 + n}"] = {
            "customer_id": f"C{rng.randrange(1, 21):03d}",
            "date": f"2026-{rng.randrange(1, 13):02d}-{rng.randrange(1, 29):02d}",
            "status": rng.choices(("delivered", "cancelled", "returned"), (8, 1, 1))[0],
            "items": [{"sku": sku, "quantity": rng.randrange(1, 38)} for sku in skus],
            "coupon": rng.choice((None, None, "SAVE5", "SAVE12", "SAVE20")),
        }
    tax = {category: rng.choice((0, 5, 7, 9, 13, 19)) for category in CATEGORIES}
    shipping = {
        zone: {"base_cents": rng.randrange(390, 1990), "per_kg_cents": rng.randrange(45, 310)} for zone in ZONES
    }
    coupons = {"SAVE5": 5, "SAVE12": 12, "SAVE20": 20}
    return {
        "products": products,
        "customers": customers,
        "orders": orders,
        "tax": tax,
        "shipping": shipping,
        "coupons": coupons,
    }


STORE = build()


def call(name: str, args: dict) -> str:
    """One lookup, as the JSON text the model reads; an unknown key is an error object."""
    store = STORE
    if name == "list_orders":
        found = [
            {"order_id": oid, "date": o["date"], "status": o["status"]}
            for oid, o in store["orders"].items()
            if o["customer_id"] == args["customer_id"]
        ]
        return json.dumps({"customer_id": args["customer_id"], "orders": found})
    table, key = {
        "get_order": ("orders", "order_id"),
        "get_product": ("products", "sku"),
        "get_customer": ("customers", "customer_id"),
        "get_tax_rate": ("tax", "category"),
        "get_shipping_rate": ("shipping", "zone"),
        "get_coupon": ("coupons", "code"),
    }[name]
    row = store[table].get(args[key])
    if row is None:
        return json.dumps({"error": f"no {key} {args[key]!r}"})
    if table == "tax":
        return json.dumps({"category": args[key], "rate_percent": row})
    if table == "coupons":
        return json.dumps({"code": args[key], "percent_off": row})
    return json.dumps({key: args[key], **row})


def tool(name: str, description: str, argument: str) -> dict:
    parameters = {"type": "object", "properties": {argument: {"type": "string"}}, "required": [argument]}
    return {"type": "function", "function": {"name": name, "description": description, "parameters": parameters}}


TOOLS = (
    tool("list_orders", "The orders of one customer: order id, date and status.", "customer_id"),
    tool("get_order", "One order: customer, date, status, coupon code and items (sku, quantity).", "order_id"),
    tool("get_product", "One product: name, category, unit price in cents, weight in grams.", "sku"),
    tool("get_customer", "One customer: name, shipping zone and tier.", "customer_id"),
    tool("get_tax_rate", "The sales tax rate of a product category, in percent.", "category"),
    tool("get_shipping_rate", "A shipping zone's base price and price per kilogram, in cents.", "zone"),
    tool("get_coupon", "A coupon code's percent off.", "code"),
)


def lines(order_id: str) -> list[tuple[dict, int]]:
    return [(STORE["products"][i["sku"]], i["quantity"]) for i in STORE["orders"][order_id]["items"]]


def merchandise(order_id: str) -> int:
    return sum(p["unit_price_cents"] * q for p, q in lines(order_id))


def weight(order_id: str) -> int:
    return sum(p["weight_grams"] * q for p, q in lines(order_id))


def tax(order_id: str) -> int:
    return sum(p["unit_price_cents"] * q * STORE["tax"][p["category"]] // 100 for p, q in lines(order_id))


def shipping(order_id: str) -> int:
    rate = STORE["shipping"][STORE["customers"][STORE["orders"][order_id]["customer_id"]]["zone"]]
    return rate["base_cents"] + rate["per_kg_cents"] * math.ceil(weight(order_id) / 1000)


def orders_of(customer: str, status: str | None = None) -> list[str]:
    return [i for i, o in STORE["orders"].items() if o["customer_id"] == customer and status in (None, o["status"])]


def pick_customer(low: int, high: int, skip: tuple[str, ...] = ()) -> str:
    """The first customer with `low` to `high` orders, at least two of them delivered."""
    for customer in STORE["customers"]:
        if (
            customer not in skip
            and low <= len(orders_of(customer)) <= high
            and len(orders_of(customer, "delivered")) >= 2
        ):
            return customer
    raise ValueError("no such customer in the store")


def pick_order(wanted: Callable[[dict], bool], skip: tuple[str, ...] = ()) -> str:
    for order_id, order in STORE["orders"].items():
        if order_id not in skip and wanted(order):
            return order_id
    raise ValueError("no such order in the store")


def discount(order_id: str) -> int:
    return merchandise(order_id) * STORE["coupons"][STORE["orders"][order_id]["coupon"]] // 100


def units(customer: str, category: str) -> int:
    return sum(q for o in orders_of(customer, "delivered") for p, q in lines(o) if p["category"] == category)


def questions() -> list[tuple[str, int]]:
    a, b = pick_customer(4, 6), pick_customer(3, 6, skip=(pick_customer(4, 6),))
    c = pick_customer(3, 7, skip=(a, b))
    plain = pick_order(lambda o: len(o["items"]) >= 5)
    taxed = pick_order(lambda o: len(o["items"]) >= 4, skip=(plain,))
    largest = pick_order(lambda o: len(o["items"]) == 6, skip=(plain, taxed))
    full = pick_order(lambda o: o["coupon"] is not None and len(o["items"]) >= 4, skip=(plain, taxed, largest))
    category = max(CATEGORIES, key=lambda k: units(c, k))
    return [
        (
            f"What is the total merchandise value, in cents, of all the orders customer {a} has placed, whatever "
            "their status? An order's merchandise value is the sum over its items of quantity times unit price.",
            sum(merchandise(o) for o in orders_of(a)),
        ),
        (
            f"Customer {b} has several orders. What is the total weight, in grams, of the heaviest one (the sum over "
            "its items of quantity times product weight)?",
            max(weight(o) for o in orders_of(b)),
        ),
        (
            f"What does shipping cost for order {plain}, in cents? Shipping is the base price of the customer's zone "
            "plus the zone's price per kilogram times the order's total weight in kilograms, rounded up to a whole "
            "kilogram.",
            shipping(plain),
        ),
        (
            f"How many units of products in the category '{category}' did customer {c} receive across their "
            "delivered orders (status 'delivered' only)?",
            units(c, category),
        ),
        (
            f"What is the total sales tax on order {taxed}, in cents? For each item the tax is quantity times unit "
            "price times the category's tax rate in percent, divided by 100 and rounded down to a whole cent; the "
            "order's tax is the sum over its items.",
            tax(taxed),
        ),
        (
            f"Counting delivered orders only, by how many cents does the total merchandise value of customer {a}'s "
            f"orders differ from that of customer {b}'s? Give the absolute difference.",
            abs(
                sum(merchandise(o) for o in orders_of(a, "delivered"))
                - sum(merchandise(o) for o in orders_of(b, "delivered"))
            ),
        ),
        (
            f"In order {largest}, which item has the largest line total (quantity times unit price)? Give that line "
            "total in cents.",
            max(p["unit_price_cents"] * q for p, q in lines(largest)),
        ),
        (
            f"What is the amount due for order {full}, in cents? It is the merchandise value, minus the coupon's "
            "percent off the merchandise value (the discount rounded down to a whole cent), plus sales tax (per item: "
            "quantity times unit price times the category's rate in percent, divided by 100, rounded down; tax is "
            "charged on the undiscounted prices), plus shipping (the zone's base price plus its price per kilogram "
            "times the total weight rounded up to a whole kilogram).",
            merchandise(full) - discount(full) + tax(full) + shipping(full),
        ),
    ]


def task(at: int, question: str, expected: int, family: str = "fc", tools: tuple = (), lookup=None) -> Task:
    def setup(work: Path) -> None:
        write(work / "QUESTION.md", question + "\n")

    def check(work: Path) -> tuple[bool, str]:
        reply = work / "reply.txt"
        found = re.findall(r"ANSWER:\s*\**\s*(-?[\d,]+)", reply.read_text(encoding="utf-8")) if reply.exists() else []
        got = found[-1].replace(",", "") if found else None
        return got == str(expected), f"got {got!r}, want {expected}"

    def solve(work: Path) -> None:
        write(work / "reply.txt", f"Worked out from the lookups.\nANSWER: {expected}\n")

    return Task(
        f"{family}-{at:02d}",
        family,
        question,
        setup,
        check,
        solve,
        driver="fc",
        tools=tools or TOOLS,
        call=lookup or call,
    )


TASKS = [task(at, *question) for at, question in enumerate(questions(), 1)]
