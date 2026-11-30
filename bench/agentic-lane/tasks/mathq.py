"""math: twelve word problems whose answers need exact computation. The answer goes to answer.txt."""

import datetime
import itertools
import math
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path

from tasks import Task, answer_is, write

ENDING = " Write only the final answer to a file named answer.txt in the current directory: {form}, and nothing else."
BLOCKED = ((2, 3), (3, 3), (4, 6), (5, 1), (6, 6), (7, 4), (8, 8), (9, 2), (1, 7), (6, 9))
LINES = (
    (12, 1349), (3, 8999), (25, 275), (7, 4410), (10, 1999), (1, 125000), (48, 89), (9, 3333), (16, 745),
    (2, 15990), (11, 620), (5, 7777), (30, 149), (4, 2650), (13, 999), (8, 5125), (22, 310), (6, 11849),
)  # fmt: skip


def digit_sum() -> int:
    return sum(int(d) for d in str(7**413))


def primes_between() -> int:
    top = 300_000
    sieve = bytearray([1]) * (top + 1)
    sieve[0:2] = b"\x00\x00"
    for n in range(2, math.isqrt(top) + 1):
        if sieve[n]:
            sieve[n * n :: n] = bytearray(len(range(n * n, top + 1, n)))
    return sum(sieve[250_000:])


def keypad() -> int:
    return (pow(17, 1234, 1_000_003) + pow(23, 987, 1_000_003)) % 1_000_003


def lattice() -> int:
    ways = [[0] * 11 for _ in range(11)]
    ways[0][0] = 1
    for row, col in itertools.product(range(11), repeat=2):
        if (row, col) in BLOCKED or (row, col) == (0, 0):
            continue
        ways[row][col] = (ways[row - 1][col] if row else 0) + (ways[row][col - 1] if col else 0)
    return ways[10][10]


def half_up(value: Fraction) -> int:
    return math.floor(value + Fraction(1, 2))


def loan_interest() -> int:
    balance, rate, months = 1_850_000, Fraction(69, 1000) / 12, 48
    payment = half_up(balance * rate / (1 - (1 + rate) ** -months))
    paid = 0
    for month in range(1, months + 1):
        interest = half_up(balance * rate)
        paid += interest
        balance -= balance if month == months else payment - interest
    return paid


def fridays() -> int:
    months = itertools.product(range(1950, 2050), range(1, 13))
    return sum(1 for year, month in months if datetime.date(year, month, 13).weekday() == 4)


def units_sold() -> int:
    stock, sold, previous_close = 500, 0, 500
    for day in range(1, 61):
        if previous_close < 100:
            stock += 120
        sale = min(stock, (37 * day) % 23 + 5)
        stock -= sale
        sold += sale
        previous_close = stock
    return sold


def coin_ways() -> int:
    ways = [1] + [0] * 500
    for coin in (1, 2, 5, 10, 20, 50, 100, 200):
        for amount in range(coin, 501):
            ways[amount] += ways[amount - coin]
    return ways[500]


def collatz() -> int:
    lengths = {1: 0}
    best = at = 1
    for start in range(2, 100_000):
        n, count = start, 0
        while n not in lengths:
            n = n // 2 if n % 2 == 0 else 3 * n + 1
            count += 1
        lengths[start] = count + lengths[n]
        if lengths[start] > best:
            best, at = lengths[start], start
    return at


def dice() -> str:
    hits = sum(1 for roll in itertools.product(range(1, 7), repeat=6) if sum(roll) >= 27)
    share = Fraction(hits, 6**6)
    return f"{share.numerator}/{share.denominator}"


def derangements() -> int:
    return sum((-1) ** k * math.factorial(12) // math.factorial(k) for k in range(13))


def invoice() -> int:
    subtotal = 0
    for quantity, cents in LINES:
        line = quantity * cents
        subtotal += line - (line * 5 // 100 if quantity >= 10 else 0)
    return subtotal + half_up(Fraction(subtotal * 825, 10_000))


def invoice_text() -> str:
    return "; ".join(f"{quantity} at ${cents // 100}.{cents % 100:02d}" for quantity, cents in LINES)


PROBLEMS: tuple[tuple[str, str, Callable[[], object]], ...] = (
    (
        "A lab numbers its samples with powers of seven. What is the sum of the decimal digits of 7 raised to the "
        "power 413?",
        "one integer",
        digit_sum,
    ),
    ("How many prime numbers p are there with 250,000 <= p <= 300,000?", "one integer", primes_between),
    (
        "A door code is the remainder when 17^1234 + 23^987 is divided by 1,000,003. What is the code?",
        "one integer",
        keypad,
    ),
    (
        "A robot starts at the top-left corner (row 0, column 0) of a grid of cells with rows 0 to 10 and columns 0 to "
        "10, and must reach the bottom-right corner (row 10, column 10). Each move goes one cell right or one cell "
        f"down. These cells (row, column) are blocked and cannot be entered: {', '.join(str(c) for c in BLOCKED)}. "
        "How many different paths are there?",
        "one integer",
        lattice,
    ),
    (
        "A loan of $18,500.00 is repaid in 48 monthly payments at a nominal annual interest rate of 6.9%, compounded "
        "monthly (the monthly rate is 6.9% / 12, exactly). The monthly payment is P * r / (1 - (1 + r)^-48) for "
        "principal P and monthly rate r, rounded to the nearest cent with halves rounded up. Each month the interest "
        "is the outstanding balance times r, rounded to the nearest cent with halves rounded up; the rest of the "
        "payment reduces the balance. The 48th payment is whatever clears the balance plus that month's interest. "
        "What is the total interest paid over the 48 months?",
        "one integer, the amount in cents",
        loan_interest,
    ),
    (
        "How many times does the 13th day of a month fall on a Friday from 1 January 1950 to 31 December 2049 "
        "inclusive (Gregorian calendar)?",
        "one integer",
        fridays,
    ),
    (
        "A shop opens day 1 with 500 units in stock. On day d (d = 1 to 60) customers want (37 * d mod 23) + 5 units; "
        "the shop sells that many, or all it has if it has fewer. Before opening on any day after day 1, if the "
        "previous day's closing stock was below 100 units, a delivery of 120 units is added. How many units does the "
        "shop sell in total over the 60 days?",
        "one integer",
        units_sold,
    ),
    (
        "In how many ways can exactly 5.00 be paid using any number of coins worth 0.01, 0.02, 0.05, 0.10, 0.20, "
        "0.50, 1.00 and 2.00 (the order of the coins does not matter)?",
        "one integer",
        coin_ways,
    ),
    (
        "Take a positive integer n; if it is even halve it, otherwise replace it with 3n + 1; repeat until it "
        "reaches 1. Which starting number below 100,000 takes the most steps to reach 1?",
        "one integer, the starting number",
        collatz,
    ),
    (
        "Six fair six-sided dice are rolled. What is the probability that their sum is at least 27?",
        "a fraction in lowest terms written as p/q",
        dice,
    ),
    (
        "Twelve guests each leave a coat at a party. At the end the coats are handed back at random, one to each "
        "guest. In how many of the possible ways does no guest get their own coat?",
        "one integer",
        derangements,
    ),
    (
        f"An invoice has these lines, as quantity at unit price: {invoice_text()}. A line with a quantity of 10 or "
        "more gets a 5% discount on that line, the discount rounded down to a whole cent. Sales tax of 8.25% is then "
        "charged on the discounted subtotal, rounded to the nearest cent with halves rounded up. What is the invoice "
        "total including tax?",
        "one integer, the amount in cents",
        invoice,
    ),
)


def task(at: int, question: str, form: str, expected: Callable[[], object]) -> Task:
    def setup(work: Path) -> None:
        write(work / "PROBLEM.md", question + "\n")

    def check(work: Path) -> tuple[bool, str]:
        return answer_is(work / "answer.txt", expected())

    def solve(work: Path) -> None:
        write(work / "answer.txt", f"{expected()}\n")

    return Task(f"math-{at:02d}", "math", question + ENDING.format(form=form), setup, check, solve)


TASKS = [task(at, *problem) for at, problem in enumerate(PROBLEMS, 1)]
