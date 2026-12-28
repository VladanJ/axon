#!/usr/bin/env python3
"""The reference for the maintenance benchmark: the warehouse program, and each change request as a flag.

run(lines) is what both applications (axon/, rust/) do now; run(lines, {"transfer"}) is what they must do after the
change request `transfer` (tasks.py). Hidden tests are computed from this file. An agent never sees it.
"""

import copy

RATES = {"standard": 20, "reduced": 10, "exempt": 0}
TIERS = {"basic": 0, "silver": 5, "gold": 10}


class Err(Exception): pass


def cents(s):
    whole, dot, frac = s.partition(".")
    ok = whole.isdigit() and len(whole) <= 7 and (not dot or (len(frac) == 2 and frac.isdigit()))
    if not ok: raise Err(f"bad price {s}")
    return int(whole) * 100 + int(frac or 0)


def money(c): return f"{c // 100}.{c % 100:02d}"


def quantity(s):
    if not (s.isdigit() and len(s) <= 6 and 1 <= int(s) <= 100000): raise Err(f"bad quantity {s}")
    return int(s)


class App:
    def __init__(self, on=()):
        self.on = frozenset(on)
        self.products, self.locations, self.customers, self.coupons, self.orders = {}, [], {}, {}, {}
        self.queue, self.past = [], []  # placed orders in that order; the states before each successful command
        self.bins = {}  # (sku, location) -> [on hand, reserved]
        self.rates = dict(RATES, **({"luxury": 25} if "luxury" in self.on else {}))
        self.tiers = dict(TIERS, **({"platinum": 15} if "platinum" in self.on else {}))

    # ---- lookups
    def product(self, sku):
        if sku not in self.products: raise Err(f"unknown product {sku}")
        return self.products[sku]

    def location(self, loc):
        if loc not in self.locations: raise Err(f"unknown location {loc}")

    def order(self, oid, *states):
        if oid not in self.orders: raise Err(f"unknown order {oid}")
        o = self.orders[oid]
        if states and o["state"] not in states: raise Err(f"order {oid} is {o['state']}")
        return o

    def available(self, sku): return sum(h - r for (s, _), (h, r) in self.bins.items() if s == sku)

    def lock(self, o):
        """An order leaves the draft state: what a later `tax` or `tier` changes does not concern it."""
        if o["state"] == "draft": o["rates"], o["tier"] = dict(self.rates), self.customers[o["customer"]]["tier"]

    def tier(self, o): return o["tier"] or self.customers[o["customer"]]["tier"]

    def feed(self):
        """Give free units to the orders that wait for them, the one placed first first."""
        if "backorder" not in self.on: return
        for o in self.queue:
            if o["state"] != "placed": continue
            for sku in dict.fromkeys(l[0] for l in o["lines"]):
                self.pick(o, sku, self.waits(o, sku))

    def waits(self, o, sku=None):
        return sum(l[1] for l in o["lines"] if sku in (None, l[0])) - sum(n for s, _, n in o["picks"] if sku in (None, s))

    # ---- pricing
    def percent(self, amount, p): return (amount * p + 50) // 100 if "half-up" in self.on else amount * p // 100

    def priced(self, o):
        """[(sku, qty, price, gross, net, tax)] per line"""
        out = []
        for sku, qty, price in o["lines"]:
            if o["state"] == "draft" and "lock-price" not in self.on: price = self.products[sku]["price"]
            gross = net = price * qty
            if qty >= 10 if "bulk-at-ten" in self.on else qty > 10: net -= self.percent(net, 5)
            net -= self.percent(net, self.tiers[self.tier(o)])
            if o["coupon"]: net -= self.percent(net, self.coupons[o["coupon"]]["percent"])
            out.append((sku, qty, price, gross, net, self.percent(net, (o["rates"] or self.rates)[self.products[sku]["category"]])))
        return out

    def totals(self, o):
        """(subtotal, discount, shipping, tax, total)"""
        p = self.priced(o)
        gross, net, tax = sum(x[3] for x in p), sum(x[4] for x in p), sum(x[5] for x in p)
        ship = 500 if "shipping-fee" in self.on and p and net < 5000 \
            and self.customers[o["customer"]]["tier"] != "gold" else 0
        return gross, gross - net, ship, tax, net + ship + tax

    # ---- commands
    USAGE = {"product": (4, 99, "SKU PRICE CATEGORY NAME"), "price": (2, 2, "SKU PRICE"), "location": (1, 1, "NAME"),
             "receive": (3, 3, "SKU LOCATION QTY"), "customer": (3, 99, "ID TIER NAME"),
             "coupon": (3, 3, "CODE PERCENT MINIMUM"), "order": (2, 2, "ID CUSTOMER"), "add": (3, 3, "ORDER SKU QTY"),
             "use": (2, 2, "ORDER COUPON"), "place": (1, 1, "ORDER"), "ship": (1, 1, "ORDER"), "cancel": (1, 1, "ORDER"),
             "return": (3, 3, "ORDER SKU QTY"), "show": (1, 1, "ORDER"), "stock": (1, 1, "SKU"),
             "report": (1, 1, "KIND")}
    EXTRA = {"remove": ("remove", (2, 2, "ORDER SKU")), "note": ("note", (2, 99, "ORDER TEXT")),
             "transfer": ("transfer", (4, 4, "SKU FROM TO QTY")), "coupon-limit": ("coupon", (3, 4, "CODE PERCENT MINIMUM [LIMIT]")),
             "credit-limit": ("limit", (2, 2, "CUSTOMER AMOUNT")), "pay": ("pay", (2, 2, "ORDER AMOUNT")),
             "reopen": ("reopen", (1, 1, "ORDER")), "low-stock": ("report", (1, 2, "KIND")),
             "tax-change": ("tax", (2, 2, "CATEGORY PERCENT")), "tier-change": ("tier", (2, 2, "CUSTOMER TIER")),
             "rename": ("rename", (2, 2, "SKU NEW")), "undo": ("undo", (0, 0, "")), "close": ("close", (1, 1, "LOCATION")),
             "split": ("split", (3, 3, "ORDER NEW SKU")), "partial-ship": ("ship", (1, 3, "ORDER [SKU QTY]"))}
    SKU_ARG = {"product": 0, "price": 0, "receive": 0, "add": 1, "return": 1, "stock": 0}

    def execute(self, line):
        words = line.split()
        if not words: return ["error: empty command"]
        cmd, args = words[0], words[1:]
        usage = dict(self.USAGE, **{c: u for f, (c, u) in self.EXTRA.items() if f in self.on})
        if cmd not in usage: return [f"error: unknown command {cmd}"]
        lo, hi, text = usage[cmd]
        if not lo <= len(args) <= hi or cmd == "ship" and len(args) == 2: return [f"error: usage: {cmd} {text}".rstrip()]
        if "any-case" in self.on and cmd in self.SKU_ARG: args[self.SKU_ARG[cmd]] = args[self.SKU_ARG[cmd]].upper()
        try:
            r = getattr(self, "do_" + cmd)(*args)
            return r if isinstance(r, list) else ["ok " + r]
        except Err as e:
            return [f"error: {e}"]

    def do_product(self, sku, price, category, *name):
        if sku in self.products: raise Err(f"duplicate product {sku}")
        p = cents(price)
        if category not in self.rates: raise Err(f"bad category {category}")
        self.products[sku] = {"price": p, "category": category, "name": " ".join(name)}
        return f"product {sku}"

    def do_price(self, sku, price):
        self.product(sku)["price"] = cents(price)
        if "stored" in self.on:  # rules.py: the lines of a draft are kept up to date, which shows once the draft is cancelled
            for l in (l for o in self.orders.values() if o["state"] == "draft" for l in o["lines"] if l[0] == sku): l[2] = cents(price)
        return f"price {sku} {money(cents(price))}"

    def do_location(self, loc):
        if loc in self.locations: raise Err(f"duplicate location {loc}")
        self.locations.append(loc)
        return f"location {loc}"

    def do_receive(self, sku, loc, qty):
        self.product(sku); self.location(loc)
        b = self.bins.setdefault((sku, loc), [0, 0]) if quantity(qty) else None
        b[0] += quantity(qty)
        self.feed()
        return f"stock {sku} {loc} {b[0]}"

    def do_customer(self, cid, tier, *name):
        if cid in self.customers: raise Err(f"duplicate customer {cid}")
        if tier not in self.tiers: raise Err(f"bad tier {tier}")
        self.customers[cid] = {"tier": tier, "name": " ".join(name), "limit": None}
        return f"customer {cid}"

    def do_coupon(self, code, percent, minimum, limit=None):
        if code in self.coupons: raise Err(f"duplicate coupon {code}")
        if not (percent.isdigit() and len(percent) <= 6 and 1 <= int(percent) <= 90): raise Err(f"bad percent {percent}")
        self.coupons[code] = {"percent": int(percent), "minimum": cents(minimum),
                              "limit": quantity(limit) if limit else None}
        return f"coupon {code}"

    def do_order(self, oid, cid):
        if oid in self.orders: raise Err(f"duplicate order {oid}")
        if cid not in self.customers: raise Err(f"unknown customer {cid}")
        self.orders[oid] = {"customer": cid, "state": "draft", "lines": [], "coupon": None, "picks": [], "returns": [],
                            "note": None, "paid": 0, "rates": None, "tier": None}
        return f"order {oid}"

    def do_add(self, oid, sku, qty):
        o = self.order(oid, "draft", *(["placed"] if "add-to-placed" in self.on else [])); p = self.product(sku); n = quantity(qty)
        if o["state"] == "placed":
            if n > self.available(sku): raise Err(f"not enough {sku}: need {n}, have {self.available(sku)}")
            self.pick(o, sku, n)
        old = next((l for l in o["lines"] if l[0] == sku), None) if "merge-lines" in self.on else None
        if old: old[1] += n
        else: o["lines"].append([sku, n, p["price"]])
        return f"add {oid} {sku} {n}"

    def do_use(self, oid, code):
        o = self.order(oid, "draft")
        if code not in self.coupons: raise Err(f"unknown coupon {code}")
        o["coupon"] = code
        return f"use {oid} {code}"

    def do_place(self, oid):
        o = self.order(oid, "draft")
        if not o["lines"]: raise Err(f"order {oid} is empty")
        gross, _, _, _, total = self.totals(o)
        if o["coupon"]:
            c = self.coupons[o["coupon"]]
            if gross < c["minimum"]: raise Err(f"coupon {o['coupon']} needs {money(c['minimum'])}")
            used = sum(x["coupon"] == o["coupon"] and x["state"] in ("placed", "shipped") for x in self.orders.values())
            if c["limit"] is not None and used >= c["limit"]: raise Err(f"coupon {o['coupon']} is used up")
        for sku, _, _ in o["lines"]:
            need = sum(q for s, q, _ in o["lines"] if s == sku)
            if need > self.available(sku) and "backorder" not in self.on: raise Err(f"not enough {sku}: need {need}, have {self.available(sku)}")
        limit = self.customers[o["customer"]]["limit"]
        if limit is not None:
            open_ = total + sum(self.totals(x)[4] for x in self.orders.values()
                                if x["customer"] == o["customer"] and x["state"] == "placed")
            if open_ > limit: raise Err(f"customer {o['customer']} over limit: {money(open_)} > {money(limit)}")
        o["lines"] = [[s, q, pr] for s, q, pr, *_ in self.priced(o)]
        self.lock(o)
        o["state"], o["picks"] = "placed", []
        self.queue.append(o)
        for sku, qty, _ in o["lines"]: self.pick(o, sku, qty)
        return f"placed {oid} {money(total)}" + (f" waiting {self.waits(o)}" if self.waits(o) else "")

    def pick(self, o, sku, qty):
        free = [(loc, self.bins[sku, loc][0] - self.bins[sku, loc][1]) for loc in self.locations if (sku, loc) in self.bins]
        if "one-location" in self.on: free = [x for x in free if x[1] >= qty][:1] or free
        for loc, n in free:
            take = min(n, qty)
            if take > 0: self.bins[sku, loc][1] += take; o["picks"].append((sku, loc, take)); qty -= take

    def do_ship(self, oid, sku=None, qty=None):
        o = self.order(oid, "placed")
        if self.waits(o) and "backorder" in self.on: raise Err(f"order {oid} waits for {self.waits(o)} units")
        if sku:
            self.product(sku); n = quantity(qty); left = sum(k for s, _, k in o["picks"] if s == sku)
            if n > left: raise Err(f"cannot ship {n} {sku}: {left} left")
            rest = []
            for s, loc, k in o["picks"]:
                go = min(k, n) if s == sku else 0
                n -= go; self.bins[s, loc][0] -= go; self.bins[s, loc][1] -= go
                if k > go: rest.append((s, loc, k - go))
            o["picks"] = rest
            if not rest: o["state"] = "shipped"
            return f"shipped {oid} {sku} {quantity(qty)}"
        owes = self.totals(o)[4] - o["paid"]
        if "pay" in self.on and owes: raise Err(f"order {oid} owes {money(owes)}")
        for sku, loc, n in o["picks"]: self.bins[sku, loc][0] -= n; self.bins[sku, loc][1] -= n
        o["state"] = "shipped"
        return f"shipped {oid}"

    def release(self, o):
        for sku, loc, n in o["picks"]: self.bins[sku, loc][1] -= n
        o["picks"] = []

    def do_cancel(self, oid):
        o = self.order(oid, "draft", "placed")
        if "partial-ship" in self.on and o["state"] == "placed" and self.waits(o): raise Err(f"order {oid} is partly shipped")
        self.lock(o); self.release(o); o["state"] = "cancelled"; self.feed()
        return f"cancelled {oid}"

    def do_return(self, oid, sku, qty):
        o = self.order(oid, "shipped"); self.product(sku); n = quantity(qty)
        units = sum(q for s, q, _ in o["lines"] if s == sku)
        left = units - sum(q for s, q in o["returns"] if s == sku)
        if n > left: raise Err(f"cannot return {n} {sku}: {left} left")
        if "origin" in self.on:
            skip, todo = units - left, n
            for s, loc, k in o["picks"]:
                if s != sku: continue
                here = min(max(0, k - skip), todo); skip = max(0, skip - k); todo -= here
                self.bins[sku, loc][0] += here
        else: self.bins.setdefault((sku, self.locations[0]), [0, 0])[0] += n
        o["returns"].append((sku, n)); self.feed()
        paid = sum(x[4] + x[5] for x in self.priced(o) if x[0] == sku)
        return f"returned {oid} {sku} {n}" + (f" refund {money(paid * n // units)}" if "refund" in self.on else "")

    def do_show(self, oid):
        o = self.order(oid)
        gross, discount, ship, tax, total = self.totals(o)
        return [f"order {oid} {o['state']} customer {o['customer']} {self.tier(o)}"] + \
            ([f"  note {o['note']}"] if o["note"] else []) + \
            [f"  {s} x{q} @ {money(p)} = {money(g)}" for s, q, p, g, _, _ in self.priced(o)] + \
            ([f"  coupon {o['coupon']}"] if o["coupon"] else []) + \
            [f"  subtotal {money(gross)}", f"  discount {money(discount)}"] + \
            ([f"  shipping {money(ship)}"] if ship else []) + [f"  tax {money(tax)}", f"  total {money(total)}"]

    def do_stock(self, sku):
        self.product(sku)
        mine = [(loc, *self.bins[sku, loc]) for loc in self.locations if (sku, loc) in self.bins]
        hand, held = sum(x[1] for x in mine), sum(x[2] for x in mine)
        return [f"{sku} on hand {hand} reserved {held} available {hand - held}"] + \
            [f"  {loc} {h} reserved {r}" for loc, h, r in mine if h > 0]

    def do_report(self, kind, *arg):
        if kind == "low" and "low-stock" in self.on:
            if not arg: raise Err("usage: report low QTY")
            n = quantity(arg[0])
            return [f"{s} available {self.available(s)}" for s in self.products if self.available(s) < n] or ["none"]
        if arg: raise Err("usage: report KIND")
        if kind == "stock":
            return [f"{s} available {self.available(s)} value {money(self.available(s) * p['price'])}"
                    for s, p in self.products.items()] or ["none"]
        shipped = [o for o in self.orders.values() if o["state"] == "shipped"]
        if kind == "sales":
            rows = {}
            for o in shipped:
                p = self.priced(o)
                for sku in {x[0] for x in p}:
                    units, net = sum(x[1] for x in p if x[0] == sku), sum(x[4] for x in p if x[0] == sku)
                    if "net-sales" in self.on:
                        left = units - sum(q for s, q in o["returns"] if s == sku)
                        units, net = left, net * left // units
                    r = rows.setdefault(sku, [0, 0]); r[0] += units; r[1] += net
            rows = {s: r for s, r in rows.items() if r[0]}
            return [f"{s} units {rows[s][0]} revenue {money(rows[s][1])}" for s in sorted(rows)] + \
                [f"total units {sum(r[0] for r in rows.values())} revenue {money(sum(r[1] for r in rows.values()))}"]
        if kind == "customers" and "top-customers" in self.on:
            spent = {}
            for o in shipped: spent[o["customer"]] = spent.get(o["customer"], 0) + self.totals(o)[4]
            return [f"{c} spent {money(v)}" for c, v in sorted(spent.items(), key=lambda x: (-x[1], x[0]))] or ["none"]
        raise Err(f"unknown report {kind}")

    # ---- commands that exist only after a change
    def do_remove(self, oid, sku):
        o = self.order(oid, "draft")
        if all(l[0] != sku for l in o["lines"]): raise Err(f"{sku} is not in order {oid}")
        o["lines"] = [l for l in o["lines"] if l[0] != sku]
        return f"remove {oid} {sku}"

    def do_note(self, oid, *text):
        self.order(oid)["note"] = " ".join(text)
        return f"note {oid}"

    def do_transfer(self, sku, a, b, qty):
        self.product(sku); self.location(a); self.location(b)
        if a == b: raise Err(f"same location {a}")
        n = quantity(qty); h, r = self.bins.get((sku, a), (0, 0))
        if n > h - r: raise Err(f"not enough {sku} at {a}: need {n}, have {h - r}")
        self.bins[sku, a][0] -= n; self.bins.setdefault((sku, b), [0, 0])[0] += n
        return f"transfer {sku} {a} {b} {n}"

    def do_limit(self, cid, amount):
        if cid not in self.customers: raise Err(f"unknown customer {cid}")
        self.customers[cid]["limit"] = cents(amount)
        return f"limit {cid} {money(cents(amount))}"

    def do_pay(self, oid, amount):
        o = self.order(oid, "placed", "shipped"); n = cents(amount); owes = self.totals(o)[4] - o["paid"]
        if n > owes: raise Err(f"order {oid} owes {money(owes)}")
        o["paid"] += n
        return f"paid {oid} {money(n)} owes {money(owes - n)}"

    def do_tax(self, category, percent):
        if category not in self.rates: raise Err(f"bad category {category}")
        if not (percent.isdigit() and len(percent) <= 6 and int(percent) <= 90): raise Err(f"bad percent {percent}")
        self.rates[category] = int(percent)
        return f"tax {category} {int(percent)}"

    def do_tier(self, cid, tier):
        if cid not in self.customers: raise Err(f"unknown customer {cid}")
        if tier not in self.tiers: raise Err(f"bad tier {tier}")
        self.customers[cid]["tier"] = tier
        return f"tier {cid} {tier}"

    def do_rename(self, sku, new):
        self.product(sku)
        if new in self.products: raise Err(f"duplicate product {new}")
        to = lambda s: new if s == sku else s
        self.products = {to(s): p for s, p in self.products.items()}
        self.bins = {(to(s), l): b for (s, l), b in self.bins.items()}
        for o in self.orders.values():
            for k in ("lines", "picks", "returns"): o[k] = [type(x)([to(x[0]), *x[1:]]) for x in o[k]]
        return f"rename {sku} {new}"

    def do_close(self, loc):
        self.location(loc)
        if len(self.locations) == 1: raise Err(f"last location {loc}")
        self.locations.remove(loc); to = self.locations[0]
        for sku in [s for s, l in self.bins if l == loc]:
            h, r = self.bins.pop((sku, loc)); b = self.bins.setdefault((sku, to), [0, 0]); b[0] += h; b[1] += r
        for o in self.orders.values(): o["picks"] = [(s, to if l == loc else l, n) for s, l, n in o["picks"]]
        return f"close {loc}"

    def do_split(self, oid, new, sku):
        o = self.order(oid, "placed")
        if new in self.orders: raise Err(f"duplicate order {new}")
        if all(l[0] != sku for l in o["lines"]): raise Err(f"{sku} is not in order {oid}")
        if all(l[0] == sku for l in o["lines"]): raise Err(f"order {oid} would be empty")
        self.orders[new] = dict(o, lines=[l for l in o["lines"] if l[0] == sku], picks=[p for p in o["picks"] if p[0] == sku])
        o["lines"], o["picks"] = [l for l in o["lines"] if l[0] != sku], [p for p in o["picks"] if p[0] != sku]
        return f"split {oid} {new}"

    def do_reopen(self, oid):
        o = self.order(oid, "placed"); self.release(o); o["state"] = "draft"
        return f"reopened {oid}"


def run(lines, on=()):
    app, out = App(on), []
    for line in lines:
        before = copy.deepcopy(app) if "undo" in app.on else None
        if before and line.split() == ["undo"]:
            if app.past: app = app.past[-1]; out.append("ok undo")
            else: out.append("error: nothing to undo")
            continue
        printed = app.execute(line); out += printed
        if before and printed[0].startswith("ok "): app.past = [*before.past, before]
    return out
