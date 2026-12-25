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

# ---------------------------------------------------------------- the harder requests

A_PLACED = ("orders.axs", "let placed = rebuild(o,", "let placed = rebuild(lock(s, o),")
A_CANCEL = ("orders.axs", "rebuild(o, status: model.Cancelled", "rebuild(lock(s, o), status: model.Cancelled")
def a_lock(field, now):
    return ("orders.axs", "fn replace(", f'''// The order as it leaves the draft state: later changes do not concern it.
fn lock(s: model.State, o: model.Order) -> model.Order {{
    if o.status != model.Draft {{ return o }}
    model.Order(id: o.id, customer: o.customer, {field}: {now}, status: o.status, lines: o.lines, coupon: o.coupon,
        picks: o.picks, returns: o.returns)
}}

fn replace(''')
A_ADD_PRICE = "price: s.products[p].price))"

AXON.update({
"tax-change": [("model.axs", "type State {", "type Rates { standard: Int, reduced: Int, exempt: Int }\n\ntype State {\n    rates: Rates,"),
    ("model.axs", "State(products: [],", "State(rates: Rates(standard: 20, reduced: 10, exempt: 0), products: [],"),
    ("model.axs", "State(products: s", "State(rates: s.rates, products: s"), ("model.axs", "State(products: products", "State(rates: s.rates, products: products"),
    ("model.axs", "pub fn status_name", '''pub fn with_rates(s: State, rates: Rates) -> State {
    State(rates: rates, products: s.products, locations: s.locations, bins: s.bins, customers: s.customers, coupons: s.coupons, orders: s.orders)
}

pub fn status_name'''),
    ("model.axs", "id: Str, customer: Str, status", "id: Str, customer: Str, rates: Rates, status"),
    ("orders.axs", A_KEEP, "customer: o.customer, rates: o.rates, status:"), ("orders.axs", A_NEW, "customer: customer, rates: s.rates, status:"),
    a_lock("rates", "s.rates"), A_PLACED, A_CANCEL,
    ("pricing.axs", '''pub fn tax_percent(c: model.Category) -> Int
ensures result >= 0 && result <= 100
{ match c { model.Standard => 20, model.Reduced => 10, model.Exempt => 0 } }''', '''pub fn tax_percent(r: model.Rates, c: model.Category) -> Int
{ match c { model.Standard => r.standard, model.Reduced => r.reduced, model.Exempt => r.exempt } }'''),
    ("pricing.axs", "tax_percent(s.products[i].category)", "tax_percent(if o.status == model.Draft { s.rates } else { o.rates }, s.products[i].category)"),
    ("pricing.axs", "    s.products.all(", "    [s.rates, o.rates].all(|r| [r.standard, r.reduced, r.exempt].all(|p| p >= 0 && p <= 90)) && s.products.all("),
    ("catalog.axs", "pub fn add_customer", '''pub fn set_tax(s: model.State, category: Str, percent: Str) -> model.Outcome {
    match model.parse_category(category) {
        None => model.Refused("bad category " + category),
        Some(c) => match money.parse_within(percent, lo: 0, hi: 90) {
            None => model.Refused("bad percent " + percent),
            Some(p) => {
                let r = s.rates
                let rates = match c {
                    model.Standard => model.Rates(standard: p, reduced: r.reduced, exempt: r.exempt),
                    model.Reduced => model.Rates(standard: r.standard, reduced: p, exempt: r.exempt),
                    model.Exempt => model.Rates(standard: r.standard, reduced: r.reduced, exempt: p)
                }
                model.Done(model.with_rates(s, rates), ["ok tax " + category + " " + show(p)])
            }
        }
    }
}

pub fn add_customer'''), acmd("tax", "n != 2", "tax CATEGORY PERCENT", "catalog.set_tax(s, category: w[1], percent: w[2])")],
"tier-change": [("model.axs", "id: Str, customer: Str, status", "id: Str, customer: Str, tier: Tier, status"),
    ("orders.axs", A_KEEP, "customer: o.customer, tier: o.tier, status:"), ("orders.axs", A_NEW, "customer: customer, tier: lookup.tier_of(s, customer), status:"),
    a_lock("tier", "lookup.tier_of(s, o.customer)"), A_PLACED, A_CANCEL,
    ("pricing.axs", "tier_percent(lookup.tier_of(s, o.customer))", "tier_percent(order_tier(s, o))"),
    ("pricing.axs", "// Quantities and prices", '''// The tier that applies: a draft follows the customer.
pub fn order_tier(s: model.State, o: model.Order) -> model.Tier {
    if o.status == model.Draft { lookup.tier_of(s, o.customer) } else { o.tier }
}

// Quantities and prices'''), ("reports.axs", "lookup.tier_of(s, o.customer)", "pricing.order_tier(s, o)"),
    ("catalog.axs", "pub fn add_coupon", '''pub fn set_tier(s: model.State, id: Str, tier: Str) -> model.Outcome {
    match lookup.customer(s, id) {
        None => model.Refused("unknown customer " + id),
        Some(i) => match model.parse_tier(tier) {
            None => model.Refused("bad tier " + tier),
            Some(t) => model.Done(model.with_customers(s, s.customers.set(i, model.Customer(id: id, tier: t, name: s.customers[i].name))),
                ["ok tier " + id + " " + tier])
        }
    }
}

pub fn add_coupon'''), acmd("tier", "n != 2", "tier CUSTOMER TIER", "catalog.set_tier(s, id: w[1], tier: w[2])")],
"rename": [("orders.axs", "pub fn units_ordered", '''fn renamed(o: model.Order, sku: Str, new: Str) -> model.Order {
    model.Order(id: o.id, customer: o.customer, status: o.status, coupon: o.coupon,
        lines: o.lines.map(|l| if l.sku == sku { model.Line(sku: new, qty: l.qty, price: l.price) } else { l }),
        picks: o.picks.map(|p| if p.sku == sku { model.Pick(sku: new, location: p.location, qty: p.qty) } else { p }),
        returns: o.returns.map(|r| if r.sku == sku { model.Return(sku: new, qty: r.qty) } else { r }))
}

pub fn rename(s: model.State, sku: Str, new: Str) -> model.Outcome {
    match lookup.product(s, sku) {
        None => model.Refused("unknown product " + sku),
        Some(i) => {
            if is_some(lookup.product(s, new)) { return model.Refused("duplicate product " + new) }
            let p = s.products[i]
            let a = model.with_products(s, s.products.set(i, model.Product(sku: new, price: p.price, category: p.category, name: p.name)))
            let b = model.with_bins(a, s.bins.map(|b| if b.sku == sku {
                model.Bin(sku: new, location: b.location, on_hand: b.on_hand, reserved: b.reserved) } else { b }))
            model.Done(model.with_orders(b, s.orders.map(|o| renamed(o, sku, new))), ["ok rename " + sku + " " + new])
        }
    }
}

pub fn units_ordered'''), acmd("rename", "n != 2", "rename SKU NEW", "orders.rename(s, sku: w[1], new: w[2])")],
"undo": [("app.axs", "    var out: List<Str> = []\n    for line in lines {\n        match execute", '''    var past: List<model.State> = []
    var out: List<Str> = []
    for line in lines {
        if words(line) == ["undo"] {
            if past.len() == 0 { out.push("error: nothing to undo") }
            else { s = past.last(); past = past.pop(); out.push("ok undo") }
            continue
        }
        match execute'''), ("app.axs", "=> { s = next;", '=> { if printed[0].starts_with("ok ") { past.push(s) } s = next;'),
    ("app.axs", ACMD, '    else if cmd == "undo" { usage("undo") }\n' + ACMD)],
"close": [("orders.axs", "pub fn units_ordered", '''pub fn close_location(s: model.State, name: Str) -> model.Outcome {
    if !s.locations.contains(name) { return model.Refused("unknown location " + name) }
    if s.locations.len() == 1 { return model.Refused("last location " + name) }
    let open = s.locations.filter(|l| l != name)
    let to = open[0]
    var bins = s.bins.filter(|b| b.location != name)
    for b in s.bins { if b.location == name { bins = stock.adjust(bins, sku: b.sku, location: to, hand: b.on_hand, held: b.reserved) } }
    let orders = s.orders.map(|o| rebuild(o, status: o.status, lines: o.lines, picks: o.picks.map(|p|
        if p.location == name { model.Pick(sku: p.sku, location: to, qty: p.qty) } else { p })))
    model.Done(model.with_orders(model.with_bins(model.with_locations(s, open), bins), orders), ["ok close " + name])
}

pub fn units_ordered'''), acmd("close", "n != 1", "close LOCATION", "orders.close_location(s, w[1])")],
"origin": [("orders.axs", "let bins = stock.adjust(s.bins, sku: sku, location: s.locations[0], hand: n, held: 0)",
            "let bins = stock.put_back(s.bins, o.picks.filter(|p| p.sku == sku), before: units_returned(o, sku), qty: n)"),
    ("stock.axs", "fn two_bins", '''// Return units to where they were picked; the first `before` units are back already.
pub fn put_back(bins: List<model.Bin>, picks: List<model.Pick>, before: Int, qty: Int) -> List<model.Bin> {
    var all = bins
    var skip = before
    var left = qty
    for p in picks {
        let here = min(max(0, p.qty - skip), left)
        skip = max(0, skip - p.qty)
        left = left - here
        if here > 0 { all = adjust(all, sku: p.sku, location: p.location, hand: here, held: 0) }
    }
    all
}

fn two_bins''')],
"split": [("orders.axs", "pub fn units_ordered", '''pub fn split(s: model.State, id: Str, new: Str, sku: Str) -> model.Outcome {
''' + A_ORDER + '''            if o.status != model.Placed { return wrong_status(o) }
            if is_some(lookup.order(s, new)) { return model.Refused("duplicate order " + new) }
            let stay = o.lines.filter(|l| l.sku != sku)
            if stay.len() == o.lines.len() { return model.Refused(sku + " is not in order " + id) }
            if stay.len() == 0 { return model.Refused("order " + id + " would be empty") }
            let moved = model.Order(id: new, customer: o.customer, status: o.status, lines: o.lines.filter(|l| l.sku == sku),
                coupon: o.coupon, picks: o.picks.filter(|p| p.sku == sku), returns: [])
            let rest = replace(s, i, rebuild(o, status: o.status, lines: stay, picks: o.picks.filter(|p| p.sku != sku)))
            model.Done(model.with_orders(rest, rest.orders.push(moved)), ["ok split " + id + " " + new])
        }
    }
}

pub fn units_ordered'''), acmd("split", "n != 3", "split ORDER NEW SKU", "orders.split(s, id: w[1], new: w[2], sku: w[3])")],
"add-to-placed": [("orders.axs", '''            if o.status != model.Draft { return wrong_status(o) }
            match lookup.product''', '''            if o.status != model.Draft && o.status != model.Placed { return wrong_status(o) }
            match lookup.product'''),
    ("orders.axs", '''                        model.Done(replace(s, i, rebuild(o, status: o.status, lines: lines, picks: o.picks)),''', '''                        let have = stock.available(s.bins, sku)
                        if o.status == model.Placed && n > have {
                            return model.Refused("not enough " + sku + ": need " + show(n) + ", have " + show(have))
                        }
                        let more = if o.status == model.Placed { stock.allocate(s.bins, locations: s.locations, sku: sku, qty: n) } else { [] }
                        let held = model.with_bins(s, stock.reserve(s.bins, more))
                        model.Done(replace(held, i, rebuild(o, status: o.status, lines: lines, picks: o.picks + more)),''')],
"partial-ship": [("app.axs", '''if n != 1 { usage("ship ORDER") }''', '''if n == 3 { orders.ship_part(s, id: w[1], sku: w[2], qty: w[3]) } else if n != 1 { usage("ship ORDER [SKU QTY]") }'''),
    ("orders.axs", "            let freed = ", '''            if o.status == model.Placed && o.picks.map(|p| p.qty).sum() < o.lines.map(|l| l.qty).sum() {
                return model.Refused("order " + id + " is partly shipped")
            }
            let freed = '''),
    ("orders.axs", "pub fn cancel(", '''pub fn ship_part(s: model.State, id: Str, sku: Str, qty: Str) -> model.Outcome {
''' + A_ORDER + '''            if o.status != model.Placed { return wrong_status(o) }
            if is_none(lookup.product(s, sku)) { return model.Refused("unknown product " + sku) }
            match money.parse_quantity(qty) {
                None => model.Refused("bad quantity " + qty),
                Some(n) => {
                    let left = o.picks.filter(|p| p.sku == sku).map(|p| p.qty).sum()
                    if n > left { return model.Refused("cannot ship " + show(n) + " " + sku + ": " + show(left) + " left") }
                    var go: List<model.Pick> = []
                    var stay: List<model.Pick> = []
                    var todo = n
                    for p in o.picks {
                        let k = if p.sku == sku { min(p.qty, todo) } else { 0 }
                        todo = todo - k
                        if k > 0 { go.push(model.Pick(sku: p.sku, location: p.location, qty: k)) }
                        if k < p.qty { stay.push(model.Pick(sku: p.sku, location: p.location, qty: p.qty - k)) }
                    }
                    let status = if stay.len() == 0 { model.Shipped } else { model.Placed }
                    let gone = model.with_bins(s, stock.dispatch(s.bins, go))
                    model.Done(replace(gone, i, rebuild(o, status: status, lines: o.lines, picks: stay)),
                        ["ok shipped " + id + " " + sku + " " + show(n)])
                }
            }
        }
    }
}

pub fn cancel(''')],
"backorder": [("model.axs", "id: Str, customer: Str, status", "id: Str, customer: Str, turn: Int, status"),
    ("orders.axs", A_KEEP, "customer: o.customer, turn: o.turn, status:"), ("orders.axs", A_NEW, "customer: customer, turn: 0, status:"),
    ("orders.axs", '''    for l in o.lines {
        let need = o.lines.filter(|x| x.sku == l.sku).map(|x| x.qty).sum()
        let have = stock.available(s.bins, l.sku)
        if need > have { return "not enough " + l.sku + ": need " + show(need) + ", have " + show(have) }
    }
''', ""),
    ("orders.axs", '''            let placed = rebuild(o, status: model.Placed, lines: lines, picks: picks)
            model.Done(replace(model.with_bins(s, bins), i, placed), ["ok placed " + id + " " + money.show_money(total)])''',
     '''            let turn = s.orders.fold(0, |m, x| max(m, x.turn)) + 1
            let placed = model.Order(id: o.id, customer: o.customer, turn: turn, status: model.Placed, lines: lines, coupon: o.coupon,
                picks: picks, returns: o.returns)
            let wait = if missing(placed) > 0 { " waiting " + show(missing(placed)) } else { "" }
            model.Done(replace(model.with_bins(s, bins), i, placed), ["ok placed " + id + " " + money.show_money(total) + wait])'''),
    ("orders.axs", "            let gone = ", '''            if missing(o) > 0 { return model.Refused("order " + id + " waits for " + show(missing(o)) + " units") }
            let gone = '''),
    ("orders.axs", 'model.Done(replace(freed, i, rebuild(o, status: model.Cancelled, lines: o.lines, picks: [])),', 'model.Done(feed(replace(freed, i, rebuild(o, status: model.Cancelled, lines: o.lines, picks: []))),'),
    ("orders.axs", "model.Done(replace(model.with_bins(s, bins), i, changed), [\"ok returned", "model.Done(feed(replace(model.with_bins(s, bins), i, changed)), [\"ok returned"),
    ("app.axs", "catalog.receive(s, sku: w[1], location: w[2], qty: w[3])", "orders.fed(catalog.receive(s, sku: w[1], location: w[2], qty: w[3]))"),
    ("orders.axs", "pub fn place(", '''// Units that a placed order still waits for.
fn missing(o: model.Order) -> Int { o.lines.map(|l| l.qty).sum() - o.picks.map(|p| p.qty).sum() }

// Give free units to the orders that wait for them, in the order in which they were placed.
pub fn feed(s: model.State) -> model.State {
    var now = s
    for turn in 1..s.orders.fold(0, |m, x| max(m, x.turn)) + 1 {
        match now.orders.position(|o| o.turn == turn && o.status == model.Placed) {
            Some(i) => {
                for l in now.orders[i].lines {
                    let o = now.orders[i]
                    let need = units_ordered(o, l.sku) - o.picks.filter(|p| p.sku == l.sku).map(|p| p.qty).sum()
                    if need > 0 {
                        let more = stock.allocate(now.bins, locations: now.locations, sku: l.sku, qty: need)
                        let held = model.with_bins(now, stock.reserve(now.bins, more))
                        now = replace(held, i, rebuild(o, status: o.status, lines: o.lines, picks: o.picks + more))
                    }
                }
            },
            None => {}
        }
    }
    now
}

pub fn fed(r: model.Outcome) -> model.Outcome {
    match r { model.Done(s, out) => model.Done(feed(s), out), model.Refused(why) => model.Refused(why) }
}

pub fn place('''),
    ("orders.axs", '''                let part = stock.allocate(bins''', '''                let part = stock.allocate(bins''')],
})

R_NEW = "        customer: customer.into(),\n"
R_LEAVE = ("orders.rs", "    s.orders[i].status = Status::Cancelled;", "    lock(s, i);\n    s.orders[i].status = Status::Cancelled;")
R_PLACE = ("orders.rs", "    let mut placed = s.orders[i].clone();", "    lock(s, i);\n    let mut placed = s.orders[i].clone();")
def r_lock(body):
    return ("orders.rs", "pub fn place(", f'''/// The order leaves the draft state: later changes do not concern it.
fn lock(s: &mut State, i: usize) {{
    if s.orders[i].status == Status::Draft {{
        {body}
    }}
}}

pub fn place(''')

RUST.update({
"tax-change": [("model.rs", "#[derive(Debug, Default)]\npub struct State {\n", '''/// Tax percentages.
#[derive(Debug, Clone, Copy)]
pub struct Rates {
    pub standard: i64,
    pub reduced: i64,
    pub exempt: i64,
}

impl Default for Rates {
    fn default() -> Self {
        Rates { standard: 20, reduced: 10, exempt: 0 }
    }
}

#[derive(Debug, Default)]
pub struct State {
    pub rates: Rates,
'''), ("model.rs", "    pub customer: String,\n", "    pub customer: String,\n    pub rates: Rates,\n"), ("orders.rs", R_NEW, R_NEW + "        rates: s.rates,\n"),
    r_lock("s.orders[i].rates = s.rates;"), R_PLACE, R_LEAVE,
    ("pricing.rs", '''tax_percent(c: Category) -> i64 {
    match c {
        Category::Standard => 20,
        Category::Reduced => 10,
        Category::Exempt => 0,''', '''tax_percent(r: Rates, c: Category) -> i64 {
    match c {
        Category::Standard => r.standard,
        Category::Reduced => r.reduced,
        Category::Exempt => r.exempt,'''), ("pricing.rs", "Order, State", "Order, Rates, State"),
    ("pricing.rs", "    let rate = s.product(&l.sku).map_or(0, |p| tax_percent(p.category));", '''    let rates = if o.status == Status::Draft { s.rates } else { o.rates };
    let rate = s.product(&l.sku).map_or(0, |p| tax_percent(rates, p.category));'''),
    rcmd("tax", "[category, percent]", "tax CATEGORY PERCENT", "catalog::set_tax(s, category, percent)"), ("catalog.rs", "pub fn add_customer", '''pub fn set_tax(s: &mut State, category: &str, percent: &str) -> Outcome {
    let c = Category::parse(category).ok_or(format!("bad category {category}"))?;
    let p = money::parse_within(percent, 0, 90).ok_or(format!("bad percent {percent}"))?;
    match c {
        Category::Standard => s.rates.standard = p,
        Category::Reduced => s.rates.reduced = p,
        Category::Exempt => s.rates.exempt = p,
    }
    Ok(vec![format!("ok tax {category} {p}")])
}

pub fn add_customer''')],
"tier-change": [("model.rs", "    pub customer: String,\n", "    pub customer: String,\n    pub tier: Tier,\n"), ("orders.rs", R_NEW, R_NEW + "        tier: s.tier_of(customer),\n"),
    r_lock("s.orders[i].tier = s.tier_of(&s.orders[i].customer);"), R_PLACE, R_LEAVE,
    ("lookup.rs", "    pub fn tier_of(", '''    /// The tier that applies to an order: a draft follows the customer.
    pub fn order_tier(&self, o: &Order) -> Tier {
        if o.status == Status::Draft {
            self.tier_of(&o.customer)
        } else {
            o.tier
        }
    }

    pub fn tier_of('''), ("pricing.rs", "s.tier_of(&o.customer)", "s.order_tier(o)"), ("reports.rs", "s.tier_of(&o.customer)", "s.order_tier(o)"),
    rcmd("tier", "[id, tier]", "tier CUSTOMER TIER", "catalog::set_tier(s, id, tier)"), ("catalog.rs", "pub fn add_coupon", '''pub fn set_tier(s: &mut State, id: &str, tier: &str) -> Outcome {
    let c = s.customers.iter_mut().find(|c| c.id == id).ok_or(format!("unknown customer {id}"))?;
    c.tier = Tier::parse(tier).ok_or(format!("bad tier {tier}"))?;
    Ok(vec![format!("ok tier {id} {tier}")])
}

pub fn add_coupon''')],
"rename": [rcmd("rename", "[sku, new]", "rename SKU NEW", "orders::rename(s, sku, new)"), ("orders.rs", "pub fn units_ordered", '''pub fn rename(s: &mut State, sku: &str, new: &str) -> Outcome {
    if s.product(sku).is_none() {
        return Err(format!("unknown product {sku}"));
    }
    if s.product(new).is_some() {
        return Err(format!("duplicate product {new}"));
    }
    let names = s.products.iter_mut().map(|p| &mut p.sku).chain(s.bins.iter_mut().map(|b| &mut b.sku));
    let in_orders = s.orders.iter_mut().flat_map(|o| {
        let lines = o.lines.iter_mut().map(|l| &mut l.sku);
        lines.chain(o.picks.iter_mut().map(|p| &mut p.sku)).chain(o.returns.iter_mut().map(|r| &mut r.sku))
    });
    names.chain(in_orders).filter(|n| *n == sku).for_each(|n| *n = new.into());
    Ok(vec![format!("ok rename {sku} {new}")])
}

pub fn units_ordered''')],
"undo": [("model.rs", "#[derive(Debug, Default)]\npub struct State", "#[derive(Debug, Default, Clone)]\npub struct State"),
    ("lib.rs", "    let mut out = Vec::new();\n    for line in lines {\n        match execute(&mut s, line) {\n            Ok(printed) => out.extend(printed),", '''    let mut out = Vec::new();
    let mut past: Vec<State> = Vec::new();
    for line in lines {
        if line.split(' ').filter(|w| !w.is_empty()).eq(["undo"]) {
            match past.pop() {
                Some(before) => {
                    s = before;
                    out.push("ok undo".to_string());
                }
                None => out.push("error: nothing to undo".to_string()),
            }
            continue;
        }
        let before = s.clone();
        match execute(&mut s, line) {
            Ok(printed) => {
                if printed[0].starts_with("ok ") {
                    past.push(before);
                }
                out.extend(printed)
            }'''), ("lib.rs", RCMD, '        ("undo", _) => usage("undo"),\n' + RCMD)],
"close": [rcmd("close", "[name]", "close LOCATION", "orders::close_location(s, name)"), ("orders.rs", "pub fn units_ordered", '''pub fn close_location(s: &mut State, name: &str) -> Outcome {
    if !s.locations.iter().any(|l| l == name) {
        return Err(format!("unknown location {name}"));
    }
    if s.locations.len() == 1 {
        return Err(format!("last location {name}"));
    }
    s.locations.retain(|l| l != name);
    let to = s.locations[0].clone();
    let (moved, mut bins): (Vec<_>, Vec<_>) = std::mem::take(&mut s.bins).into_iter().partition(|b| b.location == name);
    for b in moved {
        stock::adjust(&mut bins, &b.sku, &to, b.on_hand, b.reserved);
    }
    s.bins = bins;
    for p in s.orders.iter_mut().flat_map(|o| &mut o.picks).filter(|p| p.location == name) {
        p.location = to.clone();
    }
    Ok(vec![format!("ok close {name}")])
}

pub fn units_ordered''')],
"origin": [("orders.rs", '''    s.orders[i].returns.push(Return { sku: sku.into(), qty: n });
    let first = s.locations[0].clone();
    stock::adjust(&mut s.bins, sku, &first, n, 0);
''', '''    let (mut skip, mut todo) = (units_returned(&s.orders[i], sku), n);
    for p in s.orders[i].picks.iter().filter(|p| p.sku == sku) {
        let here = (p.qty - skip).max(0).min(todo);
        skip = (skip - p.qty).max(0);
        todo -= here;
        stock::adjust(&mut s.bins, sku, &p.location, here, 0);
    }
    s.orders[i].returns.push(Return { sku: sku.into(), qty: n });
''')],
"split": [rcmd("split", "[id, new, sku]", "split ORDER NEW SKU", "orders::split(s, id, new, sku)"), ("orders.rs", "pub fn units_ordered", '''pub fn split(s: &mut State, id: &str, new: &str, sku: &str) -> Outcome {
    let i = s.order_in(id, &[Status::Placed])?;
    if s.order(new).is_some() {
        return Err(format!("duplicate order {new}"));
    }
    let o = &mut s.orders[i];
    if o.lines.iter().all(|l| l.sku != sku) {
        return Err(format!("{sku} is not in order {id}"));
    }
    if o.lines.iter().all(|l| l.sku == sku) {
        return Err(format!("order {id} would be empty"));
    }
    let mut moved = o.clone();
    moved.id = new.into();
    moved.lines.retain(|l| l.sku == sku);
    moved.picks.retain(|p| p.sku == sku);
    o.lines.retain(|l| l.sku != sku);
    o.picks.retain(|p| p.sku != sku);
    s.orders.push(moved);
    Ok(vec![format!("ok split {id} {new}")])
}

pub fn units_ordered''')],
"add-to-placed": [("orders.rs", '''    let i = s.order_in(id, &[Status::Draft])?;
    let price''', '''    let i = s.order_in(id, &[Status::Draft, Status::Placed])?;
    let price'''), ("orders.rs", "    s.orders[i].lines.push(", '''    if s.orders[i].status == Status::Placed {
        let have = stock::available(&s.bins, sku);
        if n > have {
            return Err(format!("not enough {sku}: need {n}, have {have}"));
        }
        let more = stock::allocate(&s.bins, &s.locations, sku, n);
        stock::reserve(&mut s.bins, &more);
        s.orders[i].picks.extend(more);
    }
    s.orders[i].lines.push(''')],
"partial-ship": [("lib.rs", '''        ("ship", _) => usage("ship ORDER"),''', '''        ("ship", [id, sku, qty]) => orders::ship_part(s, id, sku, qty),
        ("ship", _) => usage("ship ORDER [SKU QTY]"),'''),
    ("orders.rs", "    stock::release(&mut s.bins, &s.orders[i].picks);\n    s.orders[i].picks.clear();\n    s.orders[i].status = Status::Cancelled;", '''    let o = &s.orders[i];
    let reserved: i64 = o.picks.iter().map(|p| p.qty).sum();
    if o.status == Status::Placed && reserved < o.lines.iter().map(|l| l.qty).sum() {
        return Err(format!("order {id} is partly shipped"));
    }
    stock::release(&mut s.bins, &s.orders[i].picks);
    s.orders[i].picks.clear();
    s.orders[i].status = Status::Cancelled;'''),
    ("orders.rs", "pub fn cancel(", '''pub fn ship_part(s: &mut State, id: &str, sku: &str, qty: &str) -> Outcome {
    let i = s.order_in(id, &[Status::Placed])?;
    if s.product(sku).is_none() {
        return Err(format!("unknown product {sku}"));
    }
    let n = money::parse_quantity(qty).ok_or(format!("bad quantity {qty}"))?;
    let left: i64 = s.orders[i].picks.iter().filter(|p| p.sku == sku).map(|p| p.qty).sum();
    if n > left {
        return Err(format!("cannot ship {n} {sku}: {left} left"));
    }
    let mut todo = n;
    for p in s.orders[i].picks.iter_mut().filter(|p| p.sku == sku) {
        let go = p.qty.min(todo);
        todo -= go;
        p.qty -= go;
        stock::adjust(&mut s.bins, sku, &p.location, -go, -go);
    }
    s.orders[i].picks.retain(|p| p.qty > 0);
    if s.orders[i].picks.is_empty() {
        s.orders[i].status = Status::Shipped;
    }
    Ok(vec![format!("ok shipped {id} {sku} {n}")])
}

pub fn cancel(''')],
"backorder": [("model.rs", "    pub customer: String,\n", "    pub customer: String,\n    pub turn: usize,\n"), ("orders.rs", R_NEW, R_NEW + "        turn: 0,\n"),
    ("orders.rs", '''    for l in &o.lines {
        let need = units_ordered(o, &l.sku);
        let have = stock::available(&s.bins, &l.sku);
        if need > have {
            return Err(format!("not enough {}: need {need}, have {have}", l.sku));
        }
    }
''', ""), ("orders.rs", "    placed.status = Status::Placed;\n", "    placed.status = Status::Placed;\n    placed.turn = s.orders.iter().map(|o| o.turn).max().unwrap_or(0) + 1;\n    let wait = missing(&placed);\n"),
    ("orders.rs", '''    Ok(vec![format!("ok placed {id} {}", money::show(total))])''', '''    let wait = if wait > 0 { format!(" waiting {wait}") } else { String::new() };
    Ok(vec![format!("ok placed {id} {}{wait}", money::show(total))])'''),
    ("orders.rs", "    stock::dispatch(", '''    let wait = missing(&s.orders[i]);
    if wait > 0 {
        return Err(format!("order {id} waits for {wait} units"));
    }
    stock::dispatch('''), ("orders.rs", "    s.orders[i].status = Status::Cancelled;", "    s.orders[i].status = Status::Cancelled;\n    feed(s);"),
    ("orders.rs", "    stock::adjust(&mut s.bins, sku, &first, n, 0);", "    stock::adjust(&mut s.bins, sku, &first, n, 0);\n    feed(s);"),
    ("catalog.rs", "    Ok(vec![format!(\"ok stock", "    crate::orders::feed(s);\n    Ok(vec![format!(\"ok stock"),
    ("orders.rs", "pub fn place(", '''/// Units that a placed order still waits for.
fn missing(o: &Order) -> i64 {
    o.lines.iter().map(|l| l.qty).sum::<i64>() - o.picks.iter().map(|p| p.qty).sum::<i64>()
}

/// Give free units to the orders that wait for them, in the order in which they were placed.
pub fn feed(s: &mut State) {
    let mut waiting: Vec<usize> = (0..s.orders.len()).filter(|&i| s.orders[i].status == Status::Placed).collect();
    waiting.sort_by_key(|&i| s.orders[i].turn);
    for i in waiting {
        for l in s.orders[i].lines.clone() {
            let got: i64 = s.orders[i].picks.iter().filter(|p| p.sku == l.sku).map(|p| p.qty).sum();
            let more = stock::allocate(&s.bins, &s.locations, &l.sku, units_ordered(&s.orders[i], &l.sku) - got);
            stock::reserve(&mut s.bins, &more);
            s.orders[i].picks.extend(more);
        }
    }
}

pub fn place(''')],
})
