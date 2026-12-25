#!/usr/bin/env python3
"""The reference for the maintenance benchmark: the warehouse program, and each change request as a flag.

run(lines) is what both applications (axon/, rust/) do now; run(lines, {"transfer"}) is what they must do after the
change request `transfer` (tasks.py). Hidden tests are computed from this file. An agent never sees it.
"""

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

    # ---- pricing
    def percent(self, amount, p): return (amount * p + 50) // 100 if "half-up" in self.on else amount * p // 100

    def priced(self, o):
        """[(sku, qty, price, gross, net, tax)] per line"""
        out = []
        for sku, qty, price in o["lines"]:
            if o["state"] == "draft" and "lock-price" not in self.on: price = self.products[sku]["price"]
            gross = net = price * qty
            if qty >= 10 if "bulk-at-ten" in self.on else qty > 10: net -= self.percent(net, 5)
            net -= self.percent(net, self.tiers[self.customers[o["customer"]]["tier"]])
            if o["coupon"]: net -= self.percent(net, self.coupons[o["coupon"]]["percent"])
            out.append((sku, qty, price, gross, net, self.percent(net, self.rates[self.products[sku]["category"]])))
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
             "reopen": ("reopen", (1, 1, "ORDER")), "low-stock": ("report", (1, 2, "KIND"))}
    SKU_ARG = {"product": 0, "price": 0, "receive": 0, "add": 1, "return": 1, "stock": 0}

    def execute(self, line):
        words = line.split()
        if not words: return ["error: empty command"]
        cmd, args = words[0], words[1:]
        usage = dict(self.USAGE, **{c: u for f, (c, u) in self.EXTRA.items() if f in self.on})
        if cmd not in usage: return [f"error: unknown command {cmd}"]
        lo, hi, text = usage[cmd]
        if not lo <= len(args) <= hi: return [f"error: usage: {cmd} {text}"]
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
        return f"price {sku} {money(cents(price))}"

    def do_location(self, loc):
        if loc in self.locations: raise Err(f"duplicate location {loc}")
        self.locations.append(loc)
        return f"location {loc}"

    def do_receive(self, sku, loc, qty):
        self.product(sku); self.location(loc)
        b = self.bins.setdefault((sku, loc), [0, 0]) if quantity(qty) else None
        b[0] += quantity(qty)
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
                            "note": None, "paid": 0}
        return f"order {oid}"

    def do_add(self, oid, sku, qty):
        o = self.order(oid, "draft"); p = self.product(sku); n = quantity(qty)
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
            if need > self.available(sku): raise Err(f"not enough {sku}: need {need}, have {self.available(sku)}")
        limit = self.customers[o["customer"]]["limit"]
        if limit is not None:
            open_ = total + sum(self.totals(x)[4] for x in self.orders.values()
                                if x["customer"] == o["customer"] and x["state"] == "placed")
            if open_ > limit: raise Err(f"customer {o['customer']} over limit: {money(open_)} > {money(limit)}")
        o["lines"] = [[s, q, pr] for s, q, pr, *_ in self.priced(o)]
        o["state"], o["picks"] = "placed", []
        for sku, qty, _ in o["lines"]:
            free = [(loc, self.bins[sku, loc][0] - self.bins[sku, loc][1]) for loc in self.locations if (sku, loc) in self.bins]
            if "one-location" in self.on: free = [x for x in free if x[1] >= qty][:1] or free
            for loc, n in free:
                take = min(n, qty)
                if take > 0: self.bins[sku, loc][1] += take; o["picks"].append((sku, loc, take)); qty -= take
        return f"placed {oid} {money(total)}"

    def do_ship(self, oid):
        o = self.order(oid, "placed")
        owes = self.totals(o)[4] - o["paid"]
        if "pay" in self.on and owes: raise Err(f"order {oid} owes {money(owes)}")
        for sku, loc, n in o["picks"]: self.bins[sku, loc][0] -= n; self.bins[sku, loc][1] -= n
        o["state"] = "shipped"
        return f"shipped {oid}"

    def release(self, o):
        for sku, loc, n in o["picks"]: self.bins[sku, loc][1] -= n
        o["picks"] = []

    def do_cancel(self, oid):
        o = self.order(oid, "draft", "placed"); self.release(o); o["state"] = "cancelled"
        return f"cancelled {oid}"

    def do_return(self, oid, sku, qty):
        o = self.order(oid, "shipped"); self.product(sku); n = quantity(qty)
        units = sum(q for s, q, _ in o["lines"] if s == sku)
        left = units - sum(q for s, q in o["returns"] if s == sku)
        if n > left: raise Err(f"cannot return {n} {sku}: {left} left")
        o["returns"].append((sku, n))
        self.bins.setdefault((sku, self.locations[0]), [0, 0])[0] += n
        paid = sum(x[4] + x[5] for x in self.priced(o) if x[0] == sku)
        return f"returned {oid} {sku} {n}" + (f" refund {money(paid * n // units)}" if "refund" in self.on else "")

    def do_show(self, oid):
        o = self.order(oid)
        gross, discount, ship, tax, total = self.totals(o)
        return [f"order {oid} {o['state']} customer {o['customer']} {self.customers[o['customer']]['tier']}"] + \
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

    def do_reopen(self, oid):
        o = self.order(oid, "placed"); self.release(o); o["state"] = "draft"
        return f"reopened {oid}"


def run(lines, on=()):
    app, out = App(on), []
    for line in lines: out += app.execute(line)
    return out
