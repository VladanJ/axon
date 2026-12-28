#!/usr/bin/env python3
"""The change requests of the maintenance benchmark, and the scripts that test them.

A hidden test is a script of commands with the output of reference.py. `cases(id)` gives two kinds: `change` scripts, where
the requested change shows in the output, and `keep` scripts, whose output must stay what it was.
"""
import random
import reference as R

TASKS = {
"luxury": """Add the product category `luxury`, taxed at 25%.""",
"platinum": """Add the customer tier `platinum` with a discount of 15%.""",
"bulk-at-ten": """Bug report: "Our price list says the 5% bulk discount starts at 10 units of a product on a line. I ordered
exactly 10 and paid the full price." Make the program match the price list.""",
"half-up": """Accounting wants every percentage (all discounts and the tax) rounded to the nearest cent, with half a cent
rounded up. Now each is rounded down. The steps of the calculation and their order stay the same.""",
"remove": """Add the command `remove ORDER SKU`. It removes all lines with that SKU from a draft and prints
`ok remove ORDER SKU`. An unknown order and an order that is not a draft are refused as in `add`. If no line of the order has
that SKU, it is refused with `error: SKU is not in order ORDER`, also when no such product exists.""",
"merge-lines": """When `add` names a SKU that the draft already contains, increase the quantity of the existing line and do not add a second
one. The line keeps its place. What `add` prints stays the same (the quantity that was added).""",
"note": """Add the command `note ORDER TEXT...` (one or more words). It sets the note of an order in any status, replacing an
earlier one, and prints `ok note ORDER`. Words are joined by one space. `show` prints `  note TEXT` directly below its first line if the
order has a note. With fewer words: `error: usage: note ORDER TEXT`.""",
"transfer": """Add the command `transfer SKU FROM TO QTY`, which moves units on hand between two locations and prints
`ok transfer SKU FROM TO QTY`. Refuse, in this order: an unknown product, an unknown FROM, an unknown TO (worded as in `receive`),
`error: same location FROM` if both are the same, a bad quantity, and
`error: not enough SKU at FROM: need QTY, have N`, where N counts only units at FROM that are not reserved.""",
"low-stock": """Add `report low QTY`: for every product with fewer than QTY available units, in the order in which the products were
created, print `SKU available N`; print `none` if there are none. QTY follows the rules for quantities, with the same error.
`report low` without QTY prints `error: usage: report low QTY`. The other reports still take no further words:
otherwise print `error: usage: report KIND` as now.""",
"coupon-limit": """A coupon can get a limit on its uses: `coupon CODE PERCENT MINIMUM [LIMIT]`. LIMIT follows the rules for
quantities, with the same error, and is checked last. Without it the coupon is unlimited. `place` is refused with `error: coupon CODE is used up`
when LIMIT orders with this coupon are already placed or shipped; this is checked after the minimum and before
the stock. Cancelling a placed order frees its use. The usage text becomes `usage: coupon CODE PERCENT MINIMUM [LIMIT]`.""",
"shipping-fee": """Charge 5.00 for shipping when the subtotal minus the discount is below 50.00. Gold customers never pay it, and
an order without lines does not either. The fee is not taxed. It is part of the total everywhere. `show` prints `  shipping 5.00` between the
discount and the tax, only when it is charged.""",
"lock-price": """A line must keep the unit price that the product had when the line was added. Now a draft follows later
`price` commands, and customers complain that an order became more expensive before they placed it.""",
"one-location": """When an order is placed, take each line from a single location if one can cover the whole line: the first
such location in the order in which they were created. Only if there is none, split the line as now.""",
"refund": """`return` must also say how much money goes back: `ok returned ORDER SKU QTY refund AMOUNT`. AMOUNT is what
the customer paid for this SKU in the order (after all discounts, with tax, over all lines with that SKU), times QTY,
divided by the number of units of this SKU in the order, rounded down to a cent.""",
"top-customers": """Add `report customers`: for each customer with at least one shipped order, print `ID spent AMOUNT`, where AMOUNT is the sum of
the totals of their shipped orders (returns do not count). Highest amount first; equal amounts by ID. Print `none` if
there are none.""",
"any-case": """SKUs must not depend on upper or lower case: `Mug`, `mug` and `MUG` are the same product. They are stored and
printed in upper case everywhere, also in error messages, however they were typed.""",
"credit-limit": """Add the command `limit CUSTOMER AMOUNT`, which sets or replaces a customer's credit limit and prints
`ok limit CUSTOMER AMOUNT` (AMOUNT printed like a price). An unknown customer (`error: unknown customer CUSTOMER`) and a bad amount
(`error: bad price AMOUNT`) are refused, in this order. `place` is refused with
`error: customer CUSTOMER over limit: SUM > LIMIT` if the total of this order plus the totals of the customer's orders that are
placed and not yet shipped exceeds the limit. This is the last check of `place`. Customers without a limit are not checked.""",
"pay": """Add the command `pay ORDER AMOUNT` for placed and shipped orders. Payments add up. It prints
`ok paid ORDER AMOUNT owes REST` (both printed like prices). Refuse, in this order: an unknown order, a draft or cancelled order (`error: order ORDER is
draft`), a bad amount (`error: bad price AMOUNT`), and more than what is still owed (`error: order ORDER owes REST`, with what is owed now). From now on `ship`
is refused with `error: order ORDER owes REST` until the order is fully paid.""",
"net-sales": """Bug report: "`report sales` still counts goods that customers sent back." Units that were returned must not count.
For each order and SKU, the revenue is the amount before tax for this SKU, times the units kept, divided by the units ordered, rounded
down to a cent. A product with no units left does not get a line. The last line is the sum of the others.""",
"reopen": """Add the command `reopen ORDER`. It turns a placed order back into a draft, gives its reserved units
free, and prints `ok reopened ORDER`. Any other status is refused as in `ship`. The order can then be changed and placed again.""",
}

HARD = {
"tax-change": """Add the command `tax CATEGORY PERCENT`, which changes the tax rate of a product category. PERCENT is a whole number from 0
to 90. It prints `ok tax CATEGORY PERCENT`. Refuse, in this order: `error: bad category CATEGORY`, `error: bad percent PERCENT`. Only drafts follow the
new rate. An order that is no longer a draft, also because it was cancelled, keeps the rates that applied when it stopped being one.""",
"tier-change": """Add the command `tier CUSTOMER TIER`, which moves a customer to another tier and prints `ok tier CUSTOMER TIER`. Refuse, in this
order: `error: unknown customer CUSTOMER`, `error: bad tier TIER`. Only drafts follow the new tier. An order that is no longer a draft, also because it was
cancelled, keeps the tier that applied when it stopped being one; `show` prints the tier that applies to the order.""",
"rename": """Add the command `rename SKU NEW`, which gives a product another SKU and prints `ok rename SKU NEW`. Refuse, in this order:
`error: unknown product SKU`, `error: duplicate product NEW` (also when both are the same). It stays the same product: from then on every
command and report behaves as if it had always been called NEW.""",
"undo": """Add the command `undo` (no arguments: `error: usage: undo`). It takes back the last command that printed `ok ...` and has not been taken back yet, so that everything is as
before that command, and prints `ok undo`. Several in a row go further back. `undo` itself cannot be undone. If there is nothing to take back:
`error: nothing to undo`.""",
"close": """Add the command `close LOCATION`, which closes a location and prints `ok close LOCATION`. Refuse, in this order: `error: unknown location LOCATION`,
`error: last location LOCATION` if it is the only one. Its units, also the reserved ones, move to the first of the remaining locations. Placed orders stay placed and
ship from there. A location with that name can be created again later and is then a new, empty one.""",
"origin": """Units that come back with `return` must go to the locations they were taken from, not to the first location. The units of an
order were taken in the order of its lines, and for each line from the locations in the order in which they were created. They go back in the same order: the first units
returned go where the first were taken, until as many are back there as were taken, then to the next. All returns of the SKU for this order count together.""",
"split": """Add the command `split ORDER NEW SKU`. It moves all lines with this SKU from a placed order to a new order NEW, which is also placed, and
prints `ok split ORDER NEW`. NEW has the same customer and coupon, and the lines keep their unit prices. Nothing changes in the stock: the units reserved for the lines now
belong to NEW. The minimum of the coupon is not checked again. Refuse, in this order: an unknown order and an order that is not placed (worded as in `ship`), `error: duplicate order NEW`,
`error: SKU is not in order ORDER`, `error: order ORDER would be empty`.""",
"add-to-placed": """`add` must also work for placed orders. The units are reserved at once, from the locations in the usual order. The new line gets the current price of the
product, the other lines keep theirs. After the checks that `add` already makes, refuse with `error: not enough SKU: need QTY, have N` if fewer than QTY units are available. What `add` prints stays
the same. Shipped and cancelled orders are refused as now.""",
"partial-ship": """An order can be shipped in parts: `ship ORDER SKU QTY` ships some units of one product and prints `ok shipped ORDER SKU QTY`. The units leave
the locations in the order in which they were reserved. The order stays `placed` until all its units have left; then it is `shipped`, exactly as after `ship ORDER`, which ships
everything that is left. Refuse, after the checks that `ship` already makes: an unknown product and a bad quantity (worded as in `return`), and
`error: cannot ship QTY SKU: N left`. A placed order of which some units have left cannot be cancelled: `error: order ORDER is partly shipped`. The usage text becomes
`usage: ship ORDER [SKU QTY]`; two words are refused with it too.""",
"backorder": """`place` must no longer be refused because of missing stock. The order reserves what is available and waits for the rest; if it has to wait, the answer is
`ok placed ORDER TOTAL waiting N`, with the number of missing units of all lines together. As soon as units become available, whatever the reason, they are reserved for the orders that wait
for them: the order that was placed first gets them first. They are taken from the locations in the usual order. `ship` is refused with `error: order ORDER waits for N units` as
long as units are missing. A waiting order can be cancelled like any other placed order.""",
}
EASY = list(TASKS)
TASKS.update(HARD)

SKUS, LOCS, IDS = ["mug", "tea", "pen"], ["north", "south", "east"], ["o1", "o2", "o3"]


def script(rng, task):
    """A random session: a small shop, then commands that mostly make sense."""
    pick = rng.choice
    cats = ["standard", "reduced", "exempt"] + (["luxury"] * 3 if task == "luxury" else [])
    tiers = ["basic", "silver", "gold"] + (["platinum"] * 3 if task == "platinum" else [])

    def sku():
        s = pick(SKUS + ["cup"]) if rng.random() < .06 else pick(SKUS)
        return pick([s, s.upper(), s.title()]) if task == "any-case" else s

    def price(): return pick(["0.99", "3.33", "12.50", "7", "19.95", "1.07", "45"])
    def qty(): return pick(["1", "2", "3", "5", "9", "10", "10", "11", "14", "20", "0" if rng.random() < .2 else "4"])
    skus, locs = rng.sample(SKUS, rng.randint(2, 3)), rng.sample(LOCS, rng.randint(1, 3))
    out = [f"product {s} {price()} {pick(cats)} Good {s}" for s in skus] + [f"location {l}" for l in locs]
    out += [f"receive {s} {pick(locs)} {rng.randint(3, 30)}" for s in skus for _ in range(rng.randint(1, 3))]
    out += [f"customer {c} {pick(tiers)} Customer {c}" for c in ["ann", "bob"]]
    limit = lambda: pick(["", " 1", " 1", " 2", " 0"]) if task == "coupon-limit" else ""
    out += [f"coupon TEN 10 {pick(['0', '20.00', '60'])}{limit()}", f"coupon HALF 33 5{limit()}"]

    def oid(): return pick(IDS)
    extra = {
        "remove": lambda: f"remove {oid()} {sku()}",
        "note": lambda: f"note {oid()}" + pick(["", " fragile", " ring  twice", " call first"]),
        "transfer": lambda: f"transfer {sku()} {pick(LOCS)} {pick(LOCS)} {qty()}",
        "low-stock": lambda: "report " + pick(["low", "low 0", "low 5", "low 10", "low 25", "low 5 5", "stock 5"]),
        "coupon-limit": lambda: f"use {oid()} {pick(['TEN', 'HALF'])}",
        "lock-price": lambda: f"price {sku()} {price()}",
        "merge-lines": lambda: f"add {oid()} {sku()} {qty()}",
        "refund": lambda: f"return {oid()} {sku()} {qty()}",
        "top-customers": lambda: "report customers",
        "credit-limit": lambda: f"limit {pick(['ann', 'bob', 'ann', 'bob', 'eve'])} {pick(['10', '50.00', '100', '250', '2.5'])}",
        "pay": lambda: f"pay {oid()} {pick(['1.00', '10', '25.50', '999999', 'x', '0'])}",
        "net-sales": lambda: pick([f"return {oid()} {sku()} {pick(['1', '2', '3', '5'])}", "report sales"]),
        "reopen": lambda: f"reopen {oid()}",
        "tax-change": lambda: f"tax {pick(['standard', 'reduced', 'exempt', 'standard', 'reduced', 'food'])} {pick(['0', '7', '19', '25', '90', '91', 'x'])}",
        "tier-change": lambda: f"tier {pick(['ann', 'bob', 'ann', 'bob', 'eve'])} {pick(['basic', 'silver', 'gold', 'basic', 'gold', 'iron'])}",
        "rename": lambda: f"rename {sku()} {pick(['cup', 'ink', 'mug', 'ale'])}",
        "undo": lambda: pick(["undo"] * 9 + ["undo 2"]),
        "close": lambda: pick([f"close {pick(LOCS)}", f"close {pick(LOCS)}", f"location {pick(LOCS)}"]),
        "origin": lambda: f"return {oid()} {sku()} {pick(['1', '2', '3', '5', '8'])}",
        "split": lambda: f"split {oid()} {pick(['o4', 'o5', 'o1'])} {sku()}",
        "add-to-placed": lambda: f"add {oid()} {sku()} {qty()}",
        "partial-ship": lambda: f"ship {oid()} {sku()}" + pick([" 1", " 2", " 3", " 5", " 8", " 8", " 0", ""]),
        "backorder": lambda: pick([f"receive {sku()} {pick(LOCS)} {qty()}", f"place {oid()}", f"cancel {oid()}", f"ship {oid()}"]),
    }.get(task, lambda: f"show {oid()}")
    common = [
        (5, lambda: f"add {oid()} {sku()} {qty()}"), (3, lambda: f"place {oid()}"), (2, lambda: f"ship {oid()}"),
        (1, lambda: f"cancel {oid()}"), (2, lambda: f"show {oid()}"), (1, lambda: f"stock {sku()}"),
        (1, lambda: f"use {oid()} {pick(['TEN', 'HALF', 'NONE'])}"), (1, lambda: f"return {oid()} {sku()} {qty()}"),
        (1, lambda: f"price {sku()} {price()}"), (1, lambda: f"receive {sku()} {pick(LOCS)} {qty()}"),
        (1, lambda: "report " + pick(["sales", "stock", "all"])), (5, extra)]
    acts = [f for n, f in common for _ in range(n)]
    for i, o in enumerate(IDS[:rng.randint(1, 3)]):
        out += [f"order {o} {pick(['ann', 'bob'])}"] + [f"add {o} {sku()} {qty()}" for _ in range(rng.randint(1, 3))]
    if task in HARD or task == "hard":  # orders that get somewhere, and more that can happen to them
        out += [f"place {o}" for o in rng.sample(IDS, 3) if rng.random() < .75]
        out += [f"ship {o}" for o in IDS if rng.random() < .3]
        out += [pick(acts)() for _ in range(rng.randint(10, 18))]
    out += [pick(acts)() for _ in range(rng.randint(8, 22))]
    if task == "pay":  # paying what is owed needs a number that only the program knows
        app = R.App({"pay"})
        done = []
        for line in out:
            app.execute(line); done.append(line)
            if line.startswith("place") and rng.random() < .8:
                o = app.orders.get(line.split()[1])
                if o and o["state"] == "placed": done.append(f"pay {line.split()[1]} {R.money(app.totals(o)[4] - o['paid'])}")
                app.execute(done[-1])
                if rng.random() < .7: done.append(f"ship {line.split()[1]}"); app.execute(done[-1])
        out = done
    more = task in HARD or task == "hard"
    return out + [f"show {o}" for o in IDS + (["o4", "o5"] if more else [])] + [f"stock {s}" for s in SKUS + (["cup", "ink", "ale"] if more else [])] + ["report sales", "report stock"]


def cases(task, n_change=40, n_keep=20, seed=1, always=()):
    """[{kind, script, expected}]: fixed by the seed. `always`: flags of the reference for the program as it is (see rules.py)."""
    rng, got = random.Random(f"{seed}:{task}"), {"change": [], "keep": []}
    want = {"change": n_change, "keep": 0 if task == "any-case" else n_keep}  # there, every output changes
    for i in range(20000):
        kind_wanted = "keep" if len(got["change"]) >= n_change else "change"
        s = script(rng, task if kind_wanted == "change" or i % 2 else "hard" if task in HARD else "")
        old, new = R.run(s, {*always}), R.run(s, {*always, task})
        kind = "keep" if old == new else "change"
        if len(got[kind]) < want[kind]: got[kind].append({"kind": kind, "script": s, "expected": new})
        if all(len(got[k]) == want[k] for k in want): return got["change"] + got["keep"]
    raise RuntimeError(f"{task}: only {({k: len(v) for k, v in got.items()})} cases found")


if __name__ == "__main__":
    for t in TASKS:
        cs = cases(t); refused = sum(l.startswith("error") for c in cs for l in c["expected"])
        print(f"{t:14} {len(cs)} cases, {sum(len(c['script']) for c in cs)} commands, {refused} refusals")
