"""csv: ten questions over generated CSV files. The answer goes to answer.json; the reference recomputes it."""

import csv
import datetime
import io
import json
import random
import statistics
from collections import Counter, defaultdict
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path

from tasks import Task, json_is, write

REGIONS = ("north", "south", "east", "west", "central")
KINDS = ("hardware", "garden", "kitchen", "office", "outdoor", "toys")
TEAMS = ("Engineering", "Sales", "Support", "Finance", "Operations")
ENDING = (
    " Write the answer to a file named answer.json in the current directory, as one JSON object with exactly these "
    "keys: {keys}."
)


def text(header: list[str], rows: list[list]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return out.getvalue()


def money(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02d}"


def shop() -> tuple[list[list], list[list]]:
    """orders.csv and products.csv: 4,000 one-line orders over 120 products."""
    rng = random.Random(101)
    products = [[f"P{n:04d}", rng.choice(KINDS), money(rng.randrange(150, 30000))] for n in range(1, 121)]
    start = datetime.date(2025, 1, 1)
    orders = []
    for n in range(1, 4001):
        product = rng.choice(products)
        cost = int(product[2].replace(".", ""))
        price = cost + cost * rng.randrange(8, 90) // 100
        day = start + datetime.timedelta(days=rng.randrange(365))
        cancel = 4 + (9 if day.month == 8 else 0) + (5 if day.month == 2 else 0)
        status = rng.choices(("delivered", "cancelled", "returned"), (100 - cancel - 6, cancel, 6))[0]
        row = [f"A{n:05d}", day.isoformat(), f"K{rng.randrange(1, 601):04d}", rng.choice(REGIONS)]
        orders.append([*row, product[0], rng.randrange(1, 25), money(price), status])
    return orders, products


def sensors() -> list[list]:
    """sensors.csv: 12 sensors, one reading an hour for 20 days, with blanks, ERR and a few spikes."""
    rng = random.Random(202)
    start = datetime.datetime(2025, 6, 1)
    rows = []
    for sensor in range(1, 13):
        base = 21.0 + sensor * 0.7
        for hour in range(480):
            warm = 9.5 if 11 <= hour % 24 <= 17 else 0.0
            value = base + warm + rng.gauss(0, 0.8)
            roll = rng.random()
            if roll < 0.015:
                shown = ""
            elif roll < 0.03:
                shown = "ERR"
            elif roll < 0.036:
                shown = f"{value + rng.choice((-1, 1)) * rng.uniform(14, 25):.2f}"
            else:
                shown = f"{value:.2f}"
            stamp = (start + datetime.timedelta(hours=hour)).isoformat(timespec="minutes")
            rows.append([stamp, f"S{sensor:02d}", shown, rng.randrange(30, 80)])
    rng.shuffle(rows)
    return rows


def staff() -> list[list]:
    """employees.csv: 800 people; names hold commas, salaries are written like $71,250.00."""
    rng = random.Random(303)
    rows = []
    for n in range(1, 801):
        manager = "" if n <= 8 else f"E{rng.randrange(1, min(n, 60)):04d}"
        cents = rng.randrange(38_000, 190_000) * 100 + rng.choice((0, 0, 50, 25))
        family = rng.choice(("Okafor", "Lindqvist", "Tanaka", "Moreau", "Hale", "Varga"))
        name = f"{family}, {rng.choice('ABCDEFGHJK')}. {n}"
        hired = datetime.date(2012, 1, 1) + datetime.timedelta(days=rng.randrange(4700))
        rows.append(
            [f"E{n:04d}", name, rng.choice(TEAMS), f"${cents // 100:,}.{cents % 100:02d}", hired.isoformat(), manager]
        )
    return rows


ORDER_HEAD = ["order_id", "date", "customer_id", "region", "sku", "quantity", "unit_price", "status"]
PRODUCT_HEAD = ["sku", "category", "unit_cost"]
SENSOR_HEAD = ["timestamp", "sensor_id", "temperature_c", "humidity_pct"]
STAFF_HEAD = ["employee_id", "name", "department", "salary", "hire_date", "manager_id"]


def write_shop(work: Path) -> None:
    orders, products = shop()
    write(work / "data" / "orders.csv", text(ORDER_HEAD, orders))
    write(work / "data" / "products.csv", text(PRODUCT_HEAD, products))


def write_sensors(work: Path) -> None:
    write(work / "data" / "sensors.csv", text(SENSOR_HEAD, sensors()))


def write_staff(work: Path) -> None:
    write(work / "data" / "employees.csv", text(STAFF_HEAD, staff()))


def cents(shown: str) -> int:
    return int(shown.replace("$", "").replace(",", "").replace(".", ""))


def revenue(rows: list[list]) -> int:
    return sum(r[5] * cents(r[6]) for r in rows)


def delivered() -> list[list]:
    return [r for r in shop()[0] if r[7] == "delivered"]


def total_revenue() -> dict:
    return {"revenue": revenue(delivered()) / 100}


def best_region() -> dict:
    by: dict[str, int] = defaultdict(int)
    for r in delivered():
        if r[1][5:7] in ("07", "08", "09"):
            by[r[3]] += r[5] * cents(r[6])
    region = max(by, key=by.get)
    return {"region": region, "revenue": by[region] / 100}


def repeat_customers() -> dict:
    return {"customers": sum(1 for n in Counter(r[2] for r in delivered()).values() if n >= 5)}


def best_margin() -> dict:
    products = {p[0]: p for p in shop()[1]}
    by: dict[str, int] = defaultdict(int)
    for r in delivered():
        by[products[r[4]][1]] += r[5] * (cents(r[6]) - cents(products[r[4]][2]))
    kind = max(by, key=by.get)
    return {"category": kind, "margin": by[kind] / 100}


def worst_month() -> dict:
    every, cancelled = Counter(), Counter()
    for r in shop()[0]:
        every[r[1][:7]] += 1
        cancelled[r[1][:7]] += r[7] == "cancelled"
    month = max(every, key=lambda m: Fraction(cancelled[m], every[m]))
    return {"month": month, "rate": round(cancelled[month] / every[month], 4)}


def readings() -> dict[str, list[tuple[str, float | None]]]:
    by: dict[str, list[tuple[str, float | None]]] = defaultdict(list)
    for stamp, sensor, shown, _ in sorted(sensors()):
        by[sensor].append((stamp, None if shown in ("", "ERR") else float(shown)))
    return by


def warmest_sensor() -> dict:
    means = {s: statistics.fmean(v for _, v in rows if v is not None) for s, rows in readings().items()}
    sensor = max(means, key=means.get)
    return {"sensor": sensor, "mean": round(means[sensor], 3)}


def outliers() -> dict:
    count = 0
    for rows in readings().values():
        values = [v for _, v in rows if v is not None]
        mean, spread = statistics.fmean(values), statistics.pstdev(values)
        count += sum(1 for v in values if abs(v - mean) > 3 * spread)
    return {"outliers": count}


def hot_run() -> dict:
    best = run = 0
    for _, value in readings()["S07"]:
        run = run + 1 if value is not None and value > 35.0 else 0
        best = max(best, run)
    return {"hours": best}


def median_salary() -> dict:
    return {"median": statistics.median(cents(r[3]) for r in staff() if r[2] == "Engineering") / 100}


def top_manager() -> dict:
    reports: dict[str, list[int]] = defaultdict(list)
    for r in staff():
        if r[5]:
            reports[r[5]].append(cents(r[3]))
    manager = max(reports, key=lambda m: (len(reports[m]), sum(reports[m])))
    return {"manager_id": manager, "reports": len(reports[manager]), "total_salary": sum(reports[manager]) / 100}


SHOP = "data/orders.csv holds one order a row (order_id, date, customer_id, region, sku, quantity, unit_price, status)"
QUESTIONS: tuple[tuple[str, str, Callable[[Path], None], Callable[[], dict], float], ...] = (
    (
        f"{SHOP}. What is the total revenue (quantity times unit_price) of the orders whose status is delivered?",
        '"revenue" (a number with 2 decimals)',
        write_shop,
        total_revenue,
        0.011,
    ),
    (
        f"{SHOP}. Which region had the highest revenue (quantity times unit_price) from delivered orders dated in "
        "July, August or September 2025, and what was that revenue?",
        '"region" (a string) and "revenue" (a number with 2 decimals)',
        write_shop,
        best_region,
        0.011,
    ),
    (
        f"{SHOP}. How many distinct customers have five or more delivered orders?",
        '"customers" (an integer)',
        write_shop,
        repeat_customers,
        0,
    ),
    (
        f"{SHOP}, and data/products.csv holds each sku's category and unit_cost. Over delivered orders, the margin of "
        "an order is quantity times (unit_price minus unit_cost). Which product category has the highest total "
        "margin, and what is that margin?",
        '"category" (a string) and "margin" (a number with 2 decimals)',
        write_shop,
        best_margin,
        0.011,
    ),
    (
        f"{SHOP}. For each calendar month, the cancellation rate is the number of orders with status cancelled divided "
        "by the number of all orders dated in that month. Which month has the highest cancellation rate, and what is "
        "the rate?",
        '"month" (a string like 2025-03) and "rate" (a number rounded to 4 decimals, between 0 and 1)',
        write_shop,
        worst_month,
        0.00011,
    ),
    (
        "data/sensors.csv holds hourly readings (timestamp, sensor_id, temperature_c, humidity_pct) in no particular "
        "order. Some temperature_c cells are empty or hold ERR; ignore those readings. Which sensor has the highest "
        "mean temperature, and what is that mean?",
        '"sensor" (a string) and "mean" (a number rounded to 3 decimals)',
        write_sensors,
        warmest_sensor,
        0.0011,
    ),
    (
        "data/sensors.csv holds hourly readings (timestamp, sensor_id, temperature_c, humidity_pct). Some "
        "temperature_c cells are empty or hold ERR; ignore those readings. For each sensor take the mean and the "
        "population standard deviation (ddof = 0) of its valid temperatures. How many valid readings, over all "
        "sensors, lie more than 3 of their own sensor's standard deviations from their own sensor's mean?",
        '"outliers" (an integer)',
        write_sensors,
        outliers,
        0,
    ),
    (
        "data/sensors.csv holds hourly readings (timestamp, sensor_id, temperature_c, humidity_pct) in no particular "
        "order, one row per sensor per hour. For sensor S07, what is the longest run of consecutive hours with a "
        "temperature above 35.0? An hour whose temperature_c is empty or ERR ends a run.",
        '"hours" (an integer)',
        write_sensors,
        hot_run,
        0,
    ),
    (
        "data/employees.csv holds employee_id, name, department, salary, hire_date and manager_id. Salaries are "
        "written like $71,250.00. What is the median salary in the Engineering department?",
        '"median" (a number with 2 decimals, no currency sign)',
        write_staff,
        median_salary,
        0.011,
    ),
    (
        "data/employees.csv holds employee_id, name, department, salary, hire_date and manager_id (the employee_id of "
        "the person's manager; empty for the top level). Salaries are written like $71,250.00. Which manager has the "
        "most direct reports (if several tie, the one whose reports' salaries sum highest), how many reports is "
        "that, and what do those reports' salaries sum to?",
        '"manager_id" (a string), "reports" (an integer) and "total_salary" (a number with 2 decimals)',
        write_staff,
        top_manager,
        0.011,
    ),
)


def task(
    at: int, question: str, keys: str, setup: Callable[[Path], None], expected: Callable[[], dict], near: float
) -> Task:
    def check(work: Path) -> tuple[bool, str]:
        return json_is(work / "answer.json", expected(), near)

    def solve(work: Path) -> None:
        write(work / "answer.json", json.dumps(expected()) + "\n")

    return Task(f"csv-{at:02d}", "csv", question + ENDING.format(keys=keys), setup, check, solve)


TASKS = [task(at, *question) for at, question in enumerate(QUESTIONS, 1)]
