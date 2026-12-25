#!/usr/bin/env python3
"""One correct solution per change request and language, as replacements [(file, old, new)] (every occurrence).
`bench.py selftest` checks that they pass the hidden tests, so each request is solvable as worded. Not shown to agents."""

ACMD = '    else { model.Refused("unknown command " + cmd) }'
RCMD = '        _ => Err(format!("unknown command {cmd}")),'
def acmd(name, n, usage, call):
    return ("app.axs", ACMD, f'    else if cmd == "{name}" {{ if {n} {{ usage("{usage}") }} else {{ {call} }} }}\n{ACMD}')
def rcmd(name, pat, usage, call):
    return ("lib.rs", RCMD, f'        ("{name}", {pat}) => {call},\n        ("{name}", _) => usage("{usage}"),\n{RCMD}')

A_ORDER = '''    match lookup.order(s, id) {
        None => model.Refused("unknown order " + id),
        Some(i) => {
            let o = s.orders[i]
'''
A_KEEP, A_NEW = "customer: o.customer, status:", "customer: customer, status:"  # the places that rebuild or create an order
A_TOTAL = "result.total == result.subtotal - result.discount + result.tax"

AXON = {
"luxury": [("model.axs", "Reduced | Exempt", "Reduced | Exempt | Luxury"),
           ("model.axs", '{ Some(Exempt) } else', '{ Some(Exempt) } else if s == "luxury" { Some(Luxury) } else'),
           ("pricing.axs", "model.Exempt => 0", "model.Exempt => 0, model.Luxury => 25")],
"platinum": [("model.axs", "Silver | Gold", "Silver | Gold | Platinum"), ("model.axs", 'Gold => "gold"', 'Gold => "gold", Platinum => "platinum"'),
             ("model.axs", '{ Some(Gold) } else', '{ Some(Gold) } else if s == "platinum" { Some(Platinum) } else'),
             ("pricing.axs", "model.Gold => 10", "model.Gold => 10, model.Platinum => 15")],
"bulk-at-ten": [("pricing.axs", "qty > 10", "qty >= 10")],
"half-up": [("money.axs", "{ amount * p / 100 }", "{ (amount * p + 50) / 100 }"), ("money.axs", "percent(199, 10) == 19", "percent(199, 10) == 20")],
"remove": [acmd("remove", "n != 2", "remove ORDER SKU", "orders.remove(s, id: w[1], sku: w[2])"),
           ("orders.axs", "pub fn use_coupon", '''pub fn remove(s: model.State, id: Str, sku: Str) -> model.Outcome {
''' + A_ORDER + '''            if o.status != model.Draft { return wrong_status(o) }
            let lines = o.lines.filter(|l| l.sku != sku)
            if lines.len() == o.lines.len() { return model.Refused(sku + " is not in order " + id) }
            model.Done(replace(s, i, rebuild(o, status: o.status, lines: lines, picks: o.picks)), ["ok remove " + id + " " + sku])
        }
    }
}

pub fn use_coupon''')],
"merge-lines": [("orders.axs", "let lines = o.lines.push(model.Line(sku: sku, qty: n, price: s.products[p].price))",
                 '''let lines = match o.lines.position(|l| l.sku == sku) {
                            Some(j) => o.lines.set(j, model.Line(sku: sku, qty: o.lines[j].qty + n, price: o.lines[j].price)),
                            None => o.lines + [model.Line(sku: sku, qty: n, price: s.products[p].price)]
                        }''')],
"note": [("model.axs", "id: Str, customer: Str, status", "id: Str, customer: Str, note: Str, status"),
         ("orders.axs", A_KEEP, "customer: o.customer, note: o.note, status:"), ("orders.axs", A_NEW, 'customer: customer, note: "", status:'),
         ("orders.axs", "pub fn units_ordered", '''pub fn set_note(s: model.State, id: Str, text: Str) -> model.Outcome {
''' + A_ORDER + '''            let changed = model.Order(id: o.id, customer: o.customer, note: text, status: o.status, lines: o.lines,
                coupon: o.coupon, picks: o.picks, returns: o.returns)
            model.Done(replace(s, i, changed), ["ok note " + id])
        }
    }
}

pub fn units_ordered'''),
         ("reports.axs", "            out = out + pricing", '            if o.note != "" { out.push("  note " + o.note) }\n            out = out + pricing'),
         acmd("note", "n < 2", "note ORDER TEXT", "orders.set_note(s, id: w[1], text: rest(w, 2))")],
"transfer": [("catalog.axs", "pub fn add_customer", '''pub fn transfer(s: model.State, sku: Str, from: Str, to: Str, qty: Str) -> model.Outcome {
    if is_none(lookup.product(s, sku)) { return model.Refused("unknown product " + sku) }
    if !s.locations.contains(from) { return model.Refused("unknown location " + from) }
    if !s.locations.contains(to) { return model.Refused("unknown location " + to) }
    if from == to { return model.Refused("same location " + from) }
    match money.parse_quantity(qty) {
        None => model.Refused("bad quantity " + qty),
        Some(n) => {
            let have = stock.free_at(s.bins, sku: sku, location: from)
            if n > have { return model.Refused("not enough " + sku + " at " + from + ": need " + show(n) + ", have " + show(have)) }
            let less = stock.adjust(s.bins, sku: sku, location: from, hand: 0 - n, held: 0)
            model.Done(model.with_bins(s, stock.adjust(less, sku: sku, location: to, hand: n, held: 0)),
                ["ok transfer " + sku + " " + from + " " + to + " " + show(n)])
        }
    }
}

pub fn add_customer'''),
             acmd("transfer", "n != 4", "transfer SKU FROM TO QTY", "catalog.transfer(s, sku: w[1], from: w[2], to: w[3], qty: w[4])")],
"low-stock": [("app.axs", '{ if n != 1 { usage("report KIND") }', '''{
        if n == 1 && w[1] == "low" { usage("report low QTY") }
        else if n == 2 && w[1] == "low" { reports.low(s, w[2]) }
        else if n != 1 { usage("report KIND") }'''),
              ("reports.axs", "pub fn report(", '''pub fn low(s: model.State, qty: Str) -> model.Outcome {
    match money.parse_quantity(qty) {
        None => model.Refused("bad quantity " + qty),
        Some(n) => {
            let few = s.products.filter(|p| stock.available(s.bins, p.sku) < n)
            model.Done(s, or_none(few.map(|p| p.sku + " available " + show(stock.available(s.bins, p.sku)))))
        }
    }
}

pub fn report(''')],
"coupon-limit": [("model.axs", "percent: Int, minimum: Int }", "percent: Int, minimum: Int, limit: Option<Int> }"),
                 ("app.axs", '''if n != 3 { usage("coupon CODE PERCENT MINIMUM") }''', '''if n < 3 || n > 4 { usage("coupon CODE PERCENT MINIMUM [LIMIT]") }'''),
                 ("app.axs", "minimum: w[3])", 'minimum: w[3], limit: rest(w, 4))'),
                 ("catalog.axs", "percent: Str, minimum: Str)", "percent: Str, minimum: Str, limit: Str)"),
                 ("catalog.axs", '''            Some(m) => model.Done(''', '''            Some(m) => if limit != "" && is_none(money.parse_quantity(limit)) { model.Refused("bad quantity " + limit) } else { model.Done('''),
                 ("catalog.axs", '''minimum: m))), ["ok coupon " + code])''', '''minimum: m, limit: money.parse_quantity(limit)))), ["ok coupon " + code]) }'''),
                 ("orders.axs", '''            Some(i) => if pricing.totals(s, o).subtotal < s.coupons[i].minimum {
                return "coupon " + code + " needs " + money.show_money(s.coupons[i].minimum)
            },''', '''            Some(i) => {
                if pricing.totals(s, o).subtotal < s.coupons[i].minimum {
                    return "coupon " + code + " needs " + money.show_money(s.coupons[i].minimum)
                }
                let used = s.orders.count(|x| x.coupon == Some(code) && (x.status == model.Placed || x.status == model.Shipped))
                if used >= unwrap_or(s.coupons[i].limit, 1000000) { return "coupon " + code + " is used up" }
            },''')],
"shipping-fee": [("pricing.axs", "discount: Int, tax", "discount: Int, shipping: Int, tax"), ("pricing.axs", A_TOTAL, A_TOTAL + " + result.shipping"),
                 ("pricing.axs", "    Totals(subtotal: gross, discount: gross - net, tax: tax, total: net + tax)",
                  '''    let fee = if lines.len() > 0 && net < 5000 && lookup.tier_of(s, o.customer) != model.Gold { 500 } else { 0 }
    Totals(subtotal: gross, discount: gross - net, shipping: fee, tax: tax, total: net + fee + tax)'''),
                 ("reports.axs", '            out.push("  tax "', '            if t.shipping > 0 { out.push("  shipping " + money.show_money(t.shipping)) }\n            out.push("  tax "')],
"lock-price": [("pricing.axs", '''    match lookup.product(s, l.sku) {
        Some(i) => if o.status == model.Draft { s.products[i].price } else { l.price },
        None => l.price
    }''', "    l.price")],
"one-location": [("stock.axs", "    var picks: List<model.Pick> = []\n    var missing", '''    for l in locations {
        if free_at(bins, sku: sku, location: l) >= qty { return [model.Pick(sku: sku, location: l, qty: qty)] }
    }
    var picks: List<model.Pick> = []
    var missing''')],
"refund": [("orders.axs", '''" " + sku + " " + show(n)])
                }
            }
        }
    }
}
''', '''" " + sku + " " + show(n) + " refund " + money.show_money(back)])
                }
            }
        }
    }
}
'''), ("orders.axs", "let changed = model.Order(id: o.id, customer: o.customer, status: o.status, lines: o.lines,\n",
       '''let paid = pricing.price_order(s, o).filter(|l| l.sku == sku).map(|l| l.net + l.tax).sum()
                    let back = paid * n / units_ordered(o, sku)
                    let changed = model.Order(id: o.id, customer: o.customer, status: o.status, lines: o.lines,\n''')],
"top-customers": [("reports.axs", '    else { model.Refused("unknown report', '    else if kind == "customers" { model.Done(s, customer_report(s)) }\n    else { model.Refused("unknown report'),
                  ("reports.axs", "pub fn report(", '''fn shipped_to(s: model.State, id: Str) -> List<model.Order> {
    s.orders.filter(|o| o.customer == id && o.status == model.Shipped)
}

fn spent(s: model.State, id: Str) -> Int { shipped_to(s, id).map(|o| pricing.totals(s, o).total).sum() }

fn customer_report(s: model.State) -> List<Str> {
    let ids = s.customers.map(|c| c.id).filter(|id| shipped_to(s, id).len() > 0).sort()
    var out: List<Str> = []
    var last = -1
    for amount in ids.map(|id| spent(s, id)).sort().reverse() {
        if amount != last {
            for id in ids { if spent(s, id) == amount { out.push(id + " spent " + money.show_money(amount)) } }
        }
        last = amount
    }
    or_none(out)
}

pub fn report(''')],
"any-case": [("app.axs", "    let w = words(line)\n    if w.len() == 0", "    let w = upper_sku(words(line))\n    if w.len() == 0"),
             ("app.axs", "pub fn execute(", '''// The word that is a SKU, in upper case.
fn upper_sku(w: List<Str>) -> List<Str> {
    if w.len() == 0 { return w }
    let i = if ["product", "price", "receive", "stock"].contains(w[0]) { 1 } else if ["add", "return"].contains(w[0]) { 2 } else { 0 }
    if i == 0 || i >= w.len() { w } else { w.set(i, w[i].upper()) }
}

pub fn execute(''')],
"credit-limit": [("model.axs", "tier: Tier, name: Str }", "tier: Tier, name: Str, limit: Option<Int> }"), ("catalog.axs", "tier: t, name: name)", "tier: t, name: name, limit: None)"),
                 ("catalog.axs", "pub fn add_coupon", '''pub fn set_limit(s: model.State, id: Str, amount: Str) -> model.Outcome {
    match lookup.customer(s, id) {
        None => model.Refused("unknown customer " + id),
        Some(i) => match money.parse(amount) {
            None => model.Refused("bad price " + amount),
            Some(m) => {
                let c = s.customers[i]
                let changed = model.Customer(id: c.id, tier: c.tier, name: c.name, limit: Some(m))
                model.Done(model.with_customers(s, s.customers.set(i, changed)), ["ok limit " + id + " " + money.show_money(m)])
            }
        }
    }
}

pub fn add_coupon'''), acmd("limit", "n != 2", "limit CUSTOMER AMOUNT", "catalog.set_limit(s, id: w[1], amount: w[2])"),
                 ("orders.axs", '''    ""
}''', '''    match lookup.customer(s, o.customer) {
        Some(i) => match s.customers[i].limit {
            Some(max_open) => {
                let others = s.orders.filter(|x| x.customer == o.customer && x.status == model.Placed)
                let sum = pricing.totals(s, o).total + others.map(|x| pricing.totals(s, x).total).sum()
                if sum > max_open {
                    return "customer " + o.customer + " over limit: " + money.show_money(sum) + " > " + money.show_money(max_open)
                }
            },
            None => {}
        },
        None => {}
    }
    ""
}''')],
"pay": [("model.axs", "id: Str, customer: Str, status", "id: Str, customer: Str, paid: Int, status"),
        ("orders.axs", A_KEEP, "customer: o.customer, paid: o.paid, status:"), ("orders.axs", A_NEW, "customer: customer, paid: 0, status:"),
        ("orders.axs", "            let gone = ", '''            let owes = pricing.totals(s, o).total - o.paid
            if owes > 0 { return model.Refused("order " + id + " owes " + money.show_money(owes)) }
            let gone = '''),
        ("orders.axs", "pub fn cancel(", '''pub fn pay(s: model.State, id: Str, amount: Str) -> model.Outcome {
''' + A_ORDER + '''            if o.status != model.Placed && o.status != model.Shipped { return wrong_status(o) }
            match money.parse(amount) {
                None => model.Refused("bad price " + amount),
                Some(m) => {
                    let owes = pricing.totals(s, o).total - o.paid
                    if m > owes { return model.Refused("order " + id + " owes " + money.show_money(owes)) }
                    let changed = model.Order(id: o.id, customer: o.customer, paid: o.paid + m, status: o.status, lines: o.lines,
                        coupon: o.coupon, picks: o.picks, returns: o.returns)
                    model.Done(replace(s, i, changed),
                        ["ok paid " + id + " " + money.show_money(m) + " owes " + money.show_money(owes - m)])
                }
            }
        }
    }
}

pub fn cancel('''), acmd("pay", "n != 2", "pay ORDER AMOUNT", "orders.pay(s, id: w[1], amount: w[2])")],
"net-sales": [("reports.axs", "import pricing", "import pricing\nimport orders"),
              ("reports.axs", "    var sold: List<pricing.Priced> = []\n    for o in s.orders { if o.status == model.Shipped { sold = sold + pricing.price_order(s, o) } }\n", '''    var all_units = 0
    var all_revenue = 0
'''), ("reports.axs", '''        let mine = sold.filter(|l| l.sku == sku)
        if mine.len() > 0 {
            out.push(sku + " units " + show(mine.map(|l| l.qty).sum()) + " revenue " + money.show_money(mine.map(|l| l.net).sum()))
        }''', '''        var units = 0
        var revenue = 0
        for o in s.orders {
            let ordered = orders.units_ordered(o, sku)
            if o.status == model.Shipped && ordered > 0 {
                let kept = ordered - orders.units_returned(o, sku)
                units = units + kept
                revenue = revenue + pricing.price_order(s, o).filter(|l| l.sku == sku).map(|l| l.net).sum() * kept / ordered
            }
        }
        if units > 0 { out.push(sku + " units " + show(units) + " revenue " + money.show_money(revenue)) }
        all_units = all_units + units
        all_revenue = all_revenue + revenue'''),
              ("reports.axs", 'show(sold.map(|l| l.qty).sum()) + " revenue " + money.show_money(sold.map(|l| l.net).sum())', 'show(all_units) + " revenue " + money.show_money(all_revenue)')],
"reopen": [("orders.axs", "pub fn units_ordered", '''pub fn reopen(s: model.State, id: Str) -> model.Outcome {
''' + A_ORDER + '''            if o.status != model.Placed { return wrong_status(o) }
            let freed = model.with_bins(s, stock.release(s.bins, o.picks))
            model.Done(replace(freed, i, rebuild(o, status: model.Draft, lines: o.lines, picks: [])), ["ok reopened " + id])
        }
    }
}

pub fn units_ordered'''), acmd("reopen", "n != 1", "reopen ORDER", "orders.reopen(s, w[1])")],
}

RUST = {
"luxury": [("model.rs", "    Exempt,\n", "    Exempt,\n    Luxury,\n"), ("model.rs", '"exempt" => Some(Category::Exempt),', '"exempt" => Some(Category::Exempt),\n            "luxury" => Some(Category::Luxury),'),
           ("pricing.rs", "Category::Exempt => 0,", "Category::Exempt => 0,\n        Category::Luxury => 25,")],
"platinum": [("model.rs", "    Gold,\n}", "    Gold,\n    Platinum,\n}"), ("model.rs", 'Tier::Gold => "gold",', 'Tier::Gold => "gold",\n            Tier::Platinum => "platinum",'),
             ("model.rs", '"gold" => Some(Tier::Gold),', '"gold" => Some(Tier::Gold),\n            "platinum" => Some(Tier::Platinum),'), ("pricing.rs", "Tier::Gold => 10,", "Tier::Gold => 10,\n        Tier::Platinum => 15,")],
"bulk-at-ten": [("pricing.rs", "qty > 10", "qty >= 10")],
"half-up": [("money.rs", "    amount * p / 100", "    (amount * p + 50) / 100"), ("money.rs", "percent(199, 10), 19", "percent(199, 10), 20")],
"remove": [rcmd("remove", "[id, sku]", "remove ORDER SKU", "orders::remove(s, id, sku)"), ("orders.rs", "pub fn use_coupon", '''pub fn remove(s: &mut State, id: &str, sku: &str) -> Outcome {
    let i = s.order_in(id, &[Status::Draft])?;
    if units_ordered(&s.orders[i], sku) == 0 {
        return Err(format!("{sku} is not in order {id}"));
    }
    s.orders[i].lines.retain(|l| l.sku != sku);
    Ok(vec![format!("ok remove {id} {sku}")])
}

pub fn use_coupon''')],
"merge-lines": [("orders.rs", "    s.orders[i].lines.push(Line { sku: sku.into(), qty: n, price });", '''    match s.orders[i].lines.iter_mut().find(|l| l.sku == sku) {
        Some(l) => l.qty += n,
        None => s.orders[i].lines.push(Line { sku: sku.into(), qty: n, price }),
    }''')],
"note": [("model.rs", "    pub customer: String,\n", "    pub customer: String,\n    pub note: Option<String>,\n"), ("orders.rs", "        customer: customer.into(),\n", "        customer: customer.into(),\n        note: None,\n"),
         ("orders.rs", "pub fn units_ordered", '''pub fn set_note(s: &mut State, id: &str, text: String) -> Outcome {
    let o = s.orders.iter_mut().find(|o| o.id == id).ok_or(format!("unknown order {id}"))?;
    o.note = Some(text);
    Ok(vec![format!("ok note {id}")])
}

pub fn units_ordered'''), ("reports.rs", "    for l in pricing::price_order(s, o) {", '''    if let Some(n) = &o.note {
        out.push(format!("  note {n}"));
    }
    for l in pricing::price_order(s, o) {'''), rcmd("note", "[id, text @ ..]) if !text.is_empty(", "note ORDER TEXT", 'orders::set_note(s, id, text.join(" "))')],
"transfer": [rcmd("transfer", "[sku, from, to, qty]", "transfer SKU FROM TO QTY", "catalog::transfer(s, sku, from, to, qty)"), ("catalog.rs", "pub fn add_customer", '''pub fn transfer(s: &mut State, sku: &str, from: &str, to: &str, qty: &str) -> Outcome {
    if s.product(sku).is_none() {
        return Err(format!("unknown product {sku}"));
    }
    for location in [from, to] {
        if !s.locations.iter().any(|l| l == location) {
            return Err(format!("unknown location {location}"));
        }
    }
    if from == to {
        return Err(format!("same location {from}"));
    }
    let n = money::parse_quantity(qty).ok_or(format!("bad quantity {qty}"))?;
    let have = stock::free_at(&s.bins, sku, from);
    if n > have {
        return Err(format!("not enough {sku} at {from}: need {n}, have {have}"));
    }
    stock::adjust(&mut s.bins, sku, from, -n, 0);
    stock::adjust(&mut s.bins, sku, to, n, 0);
    Ok(vec![format!("ok transfer {sku} {from} {to} {n}")])
}

pub fn add_customer''')],
"low-stock": [("lib.rs", '        ("report", [kind])', '        ("report", ["low"]) => usage("report low QTY"),\n        ("report", ["low", qty]) => reports::low(s, qty),\n        ("report", [kind])'),
              ("reports.rs", "pub fn report(", '''pub fn low(s: &State, qty: &str) -> Outcome {
    let n = money::parse_quantity(qty).ok_or(format!("bad quantity {qty}"))?;
    let rows = s.products.iter().map(|p| (&p.sku, stock::available(&s.bins, &p.sku)));
    Ok(or_none(rows.filter(|r| r.1 < n).map(|(sku, have)| format!("{sku} available {have}")).collect()))
}

pub fn report(''')],
"coupon-limit": [("model.rs", "    pub minimum: i64,\n", "    pub minimum: i64,\n    pub limit: Option<i64>,\n"),
                 ("lib.rs", "catalog::add_coupon(s, code, percent, minimum),", "catalog::add_coupon(s, code, percent, minimum, None),\n        (\"coupon\", [code, percent, minimum, limit]) => catalog::add_coupon(s, code, percent, minimum, Some(limit)),"),
                 ("lib.rs", "PERCENT MINIMUM", "PERCENT MINIMUM [LIMIT]"), ("catalog.rs", "minimum: &str)", "minimum: &str, limit: Option<&str>)"),
                 ("catalog.rs", "    s.coupons.push(Coupon { code: code.into(), percent, minimum });", '''    let limit = match limit {
        Some(l) => Some(money::parse_quantity(l).ok_or(format!("bad quantity {l}"))?),
        None => None,
    };
    s.coupons.push(Coupon { code: code.into(), percent, minimum, limit });'''),
                 ("orders.rs", "money::show(c.minimum)));\n        }\n", '''money::show(c.minimum)));
        }
        let uses = |x: &&Order| x.coupon == o.coupon && matches!(x.status, Status::Placed | Status::Shipped);
        if c.limit.is_some_and(|l| s.orders.iter().filter(uses).count() as i64 >= l) {
            return Err(format!("coupon {} is used up", c.code));
        }
''')],
"shipping-fee": [("pricing.rs", "    pub discount: i64,\n", "    pub discount: i64,\n    pub shipping: i64,\n"), ("pricing.rs", "    Totals { subtotal, discount: subtotal - net, tax, total: net + tax }", '''    let shipping = if !lines.is_empty() && net < 5000 && s.tier_of(&o.customer) != Tier::Gold { 500 } else { 0 };
    Totals { subtotal, discount: subtotal - net, shipping, tax, total: net + shipping + tax }'''),
                 ("reports.rs", '    out.push(format!("  tax', '    if t.shipping > 0 {\n        out.push(format!("  shipping {}", money::show(t.shipping)));\n    }\n    out.push(format!("  tax')],
"lock-price": [("pricing.rs", '''    match s.product(&l.sku) {
        Some(p) if o.status == Status::Draft => p.price,
        _ => l.price,
    }''', "    let _ = (s, o, Status::Draft);\n    l.price")],
"one-location": [("stock.rs", "    let mut picks = Vec::new();", '''    if let Some(l) = locations.iter().find(|l| free_at(bins, sku, l) >= qty) {
        return vec![Pick { sku: sku.into(), location: l.clone(), qty }];
    }
    let mut picks = Vec::new();''')],
"refund": [("orders.rs", '    Ok(vec![format!("ok returned {id} {sku} {n}")])', '''    let o = &s.orders[i];
    let paid: i64 = pricing::price_order(s, o).iter().filter(|l| l.sku == sku).map(|l| l.net + l.tax).sum();
    Ok(vec![format!("ok returned {id} {sku} {n} refund {}", money::show(paid * n / units_ordered(o, sku)))])''')],
"top-customers": [("reports.rs", '        _ => Err(format!("unknown report', '        "customers" => Ok(customer_report(s)),\n        _ => Err(format!("unknown report'), ("reports.rs", "pub fn report(", '''fn customer_report(s: &State) -> Vec<String> {
    let mut spent: Vec<(i64, &str)> = Vec::new();
    for c in &s.customers {
        let shipped: Vec<_> = s.orders.iter().filter(|o| o.customer == c.id && o.status == Status::Shipped).collect();
        if !shipped.is_empty() {
            spent.push((-shipped.iter().map(|o| pricing::totals(s, o).total).sum::<i64>(), &c.id));
        }
    }
    spent.sort();
    or_none(spent.iter().map(|(a, id)| format!("{id} spent {}", money::show(-a))).collect())
}

pub fn report(''')],
"any-case": [("lib.rs", "    let words: Vec<&str> = line", '''    let mut line = line.to_string();
    let place = match line.split(' ').find(|w| !w.is_empty()) {
        Some("product" | "price" | "receive" | "stock") => 1,
        Some("add" | "return") => 2,
        _ => 0,
    };
    if place > 0 {
        let mut words: Vec<String> = line.split(' ').filter(|w| !w.is_empty()).map(String::from).collect();
        if let Some(w) = words.get_mut(place) {
            *w = w.to_ascii_uppercase();
        }
        line = words.join(" ");
    }
    let words: Vec<&str> = line''')],
"credit-limit": [("model.rs", "    pub tier: Tier,\n", "    pub tier: Tier,\n    pub limit: Option<i64>,\n"), ("catalog.rs", "Customer { id: id.into(), tier,", "Customer { id: id.into(), tier, limit: None,"),
                 rcmd("limit", "[id, amount]", "limit CUSTOMER AMOUNT", "catalog::set_limit(s, id, amount)"), ("catalog.rs", "pub fn add_coupon", '''pub fn set_limit(s: &mut State, id: &str, amount: &str) -> Outcome {
    let c = s.customers.iter_mut().find(|c| c.id == id).ok_or(format!("unknown customer {id}"))?;
    let limit = money::parse(amount).ok_or(format!("bad price {amount}"))?;
    c.limit = Some(limit);
    Ok(vec![format!("ok limit {id} {}", money::show(limit))])
}

pub fn add_coupon'''), ("orders.rs", "    Ok(())\n", '''    if let Some(limit) = s.customer(&o.customer).and_then(|c| c.limit) {
        let open = s.orders.iter().filter(|x| x.customer == o.customer && x.status == Status::Placed);
        let sum = pricing::totals(s, o).total + open.map(|x| pricing::totals(s, x).total).sum::<i64>();
        if sum > limit {
            return Err(format!("customer {} over limit: {} > {}", o.customer, money::show(sum), money::show(limit)));
        }
    }
    Ok(())
''')],
"pay": [("model.rs", "    pub customer: String,\n", "    pub customer: String,\n    pub paid: i64,\n"), ("orders.rs", "        customer: customer.into(),\n", "        customer: customer.into(),\n        paid: 0,\n"),
        rcmd("pay", "[id, amount]", "pay ORDER AMOUNT", "orders::pay(s, id, amount)"), ("orders.rs", "    stock::dispatch(", '''    let owes = pricing::totals(s, &s.orders[i]).total - s.orders[i].paid;
    if owes > 0 {
        return Err(format!("order {id} owes {}", money::show(owes)));
    }
    stock::dispatch('''), ("orders.rs", "pub fn cancel(", '''pub fn pay(s: &mut State, id: &str, amount: &str) -> Outcome {
    let i = s.order_in(id, &[Status::Placed, Status::Shipped])?;
    let n = money::parse(amount).ok_or(format!("bad price {amount}"))?;
    let owes = pricing::totals(s, &s.orders[i]).total - s.orders[i].paid;
    if n > owes {
        return Err(format!("order {id} owes {}", money::show(owes)));
    }
    s.orders[i].paid += n;
    Ok(vec![format!("ok paid {id} {} owes {}", money::show(n), money::show(owes - n))])
}

pub fn cancel(''')],
"net-sales": [("reports.rs", "use crate::{money,", "use crate::orders::{units_ordered, units_returned};\nuse crate::{money,"), ("reports.rs", '''    let sold: Vec<_> = shipped.flat_map(|o| pricing::price_order(s, o)).collect();
''', '''    let mut sold: Vec<pricing::Priced> = shipped.clone().flat_map(|o| pricing::price_order(s, o)).collect();
    sold.sort_by(|a, b| a.sku.cmp(&b.sku));
    sold.dedup_by(|a, b| a.sku == b.sku);
    for row in &mut sold {
        (row.qty, row.net) = (0, 0);
        for o in shipped.clone() {
            let ordered = units_ordered(o, &row.sku);
            if ordered > 0 {
                let kept = ordered - units_returned(o, &row.sku);
                let net: i64 = pricing::price_order(s, o).iter().filter(|l| l.sku == row.sku).map(|l| l.net).sum();
                row.qty += kept;
                row.net += net * kept / ordered;
            }
        }
    }
    sold.retain(|r| r.qty > 0);
''')],
"reopen": [rcmd("reopen", "[id]", "reopen ORDER", "orders::reopen(s, id)"), ("orders.rs", "pub fn units_ordered", '''pub fn reopen(s: &mut State, id: &str) -> Outcome {
    let i = s.order_in(id, &[Status::Placed])?;
    stock::release(&mut s.bins, &s.orders[i].picks);
    s.orders[i].picks.clear();
    s.orders[i].status = Status::Draft;
    Ok(vec![format!("ok reopened {id}")])
}

pub fn units_ordered''')],
}
