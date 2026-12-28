#!/usr/bin/env python3
"""A second version of both programs: it stores facts that the first one computes (v0.109).

It behaves like the first version, so the requests stay the same, and so does the reference, except that a draft, once cancelled, shows the last prices
and not those from when its lines were added (flag `stored`). But it keeps, as larger programs do,

  - for every product the number of units that can still be sold (`free`),
  - for every order the sum of its lines (`subtotal`),
  - in the lines of a draft always the current price.

Each stored fact comes with a rule about data in another place. The requests don't mention these rules. The variants differ only in how the rules are written:

  axon-notes, rust-notes   as comments at the types
  axon-rules               as the same comments and as `invariant` of the types
  rust-rules               as the same comments and as State::check, which runs after every command in debug builds, so also in tests
"""
import gold

NOTES = {
    "bin": "Never reserved more than on hand.",
    "free": "`free` is the number of units that can still be sold: on hand minus reserved, over all locations.",
    "subtotal": "`subtotal` is the sum of price times quantity over the lines.",
    "picks": "A placed order has picked exactly the units of its lines. Drafts and cancelled orders have no picks.",
    "held": "The reserved units of a bin are those that placed orders have picked there.",
    "draft": "The lines of a draft have the current price of their product; from `place` on they keep it.",
}

AXON_HELP = '''
fn price_of(products: List<Product>, sku: Str) -> Int { products.filter(|p| p.sku == sku).map(|p| p.price).sum() }
fn free_units(bins: List<Bin>, sku: Str) -> Int { bins.filter(|b| b.sku == sku).map(|b| b.on_hand - b.reserved).sum() }
fn value_of(lines: List<Line>) -> Int { lines.map(|l| l.price * l.qty).sum() }
fn ordered(lines: List<Line>, sku: Str) -> Int { lines.filter(|l| l.sku == sku).map(|l| l.qty).sum() }
fn picked(picks: List<Pick>, sku: Str) -> Int { picks.filter(|p| p.sku == sku).map(|p| p.qty).sum() }
fn held_at(orders: List<Order>, sku: Str, location: Str) -> Int {
    orders.filter(|o| o.status == Placed).map(|o| o.picks.filter(|p| p.sku == sku && p.location == location).map(|p| p.qty).sum()).sum()
}
'''


def axon(rules):
    inv = lambda *xs: "".join(f"\n  invariant {x}" for x in xs) if rules else ""
    return [
        ("model.axs", "type Product { sku: Str, price: Int, category: Category, name: Str }\n"
                      "type Bin { sku: Str, location: Str, on_hand: Int, reserved: Int }",
         f"// {NOTES['free']}\ntype Product {{ sku: Str, price: Int, category: Category, name: Str, free: Int }}\n"
         f"// {NOTES['bin']}\ntype Bin {{ sku: Str, location: Str, on_hand: Int, reserved: Int }}" + inv("reserved >= 0 && reserved <= on_hand")),
        ("model.axs", "// `price` is the unit price that holds once the order is placed; a draft follows the catalogue.\n", f"// {NOTES['draft']}\n"),
        ("model.axs", "type Order {\n    id: Str, customer: Str, status: Status, lines: List<Line>, coupon: Option<Str>,\n    picks: List<Pick>, returns: List<Return>\n}",
         f"// {NOTES['subtotal']}\n// {NOTES['picks']}\ntype Order {{\n    id: Str, customer: Str, status: Status, lines: List<Line>, coupon: Option<Str>,\n"
         "    picks: List<Pick>, returns: List<Return>, subtotal: Int\n}"
         + inv("subtotal == value_of(lines)", "status != Placed || lines.all(|l| picked(picks, l.sku) == ordered(lines, l.sku))",
               "status == Placed || status == Shipped || picks.len() == 0")),
        ("model.axs", "type State {\n    products: List<Product>, locations: List<Str>, bins: List<Bin>, customers: List<Customer>,\n    coupons: List<Coupon>, orders: List<Order>\n}\n",
         f"// {NOTES['held']}\ntype State {{\n    products: List<Product>, locations: List<Str>, bins: List<Bin>, customers: List<Customer>,\n    coupons: List<Coupon>, orders: List<Order>\n}}"
         + inv("products.all(|p| p.free == free_units(bins, p.sku))", "bins.all(|b| b.reserved == held_at(orders, b.sku, b.location))",
               "orders.all(|o| o.status != Draft || o.lines.all(|l| l.price == price_of(products, l.sku)))") + "\n" + (AXON_HELP if rules else "")),
        ("model.axs", "pub fn with_bins(s: State, bins: List<Bin>) -> State {\n    State(products: s.products, locations: s.locations, bins: bins, customers: s.customers, coupons: s.coupons, orders: s.orders)\n}",
         "pub fn with_stock(s: State, products: List<Product>, bins: List<Bin>, orders: List<Order>) -> State {\n"
         "    State(products: products, locations: s.locations, bins: bins, customers: s.customers, coupons: s.coupons, orders: orders)\n}"),
        ("catalog.axs", "model.Product(sku: sku, price: cents, category: c, name: name)", "model.Product(sku: sku, price: cents, category: c, name: name, free: 0)"),
        ("catalog.axs", """                let changed = model.Product(sku: p.sku, price: cents, category: p.category, name: p.name)
                model.Done(model.with_products(s, s.products.set(i, changed)), ["ok price " + sku + " " + money.show_money(cents)])""",
         """                let changed = model.Product(sku: p.sku, price: cents, category: p.category, name: p.name, free: p.free)
                let orders = s.orders.map(|o| if o.status == model.Draft { reprice(o, sku, cents) } else { o })
                model.Done(model.with_stock(s, products: s.products.set(i, changed), bins: s.bins, orders: orders),
                    ["ok price " + sku + " " + money.show_money(cents)])"""),
        ("catalog.axs", "pub fn set_price", """fn reprice(o: model.Order, sku: Str, price: Int) -> model.Order {
    let lines = o.lines.map(|l| if l.sku == sku { model.Line(sku: sku, qty: l.qty, price: price) } else { l })
    model.Order(id: o.id, customer: o.customer, status: o.status, lines: lines, coupon: o.coupon, picks: o.picks,
        returns: o.returns, subtotal: lines.map(|l| l.price * l.qty).sum())
}

pub fn set_price"""),
        ("catalog.axs", "model.Done(model.with_bins(s, bins), [", "model.Done(model.with_stock(s, products: stock.add_free(s.products, sku, n), bins: bins, orders: s.orders),\n                ["),
        ("stock.axs", """pub fn available(bins: List<model.Bin>, sku: Str) -> Int
requires sane(bins)
ensures result >= 0
{ on_hand(bins, sku) - reserved(bins, sku) }
""", """// `n` more units of a product can be sold, or fewer if `n` is negative.
pub fn add_free(products: List<model.Product>, sku: Str, n: Int) -> List<model.Product> {
    products.map(|p| if p.sku == sku { model.Product(sku: p.sku, price: p.price, category: p.category, name: p.name, free: p.free + n) } else { p })
}
"""),
        ("stock.axs", "pub fn on_hand(", """// The units of the picks fit into what is free in their bins, or were reserved there.
fn units(picks: List<model.Pick>, b: model.Bin) -> Int { picks.filter(|p| p.sku == b.sku && p.location == b.location).map(|p| p.qty).sum() }
fn known(bins: List<model.Bin>, picks: List<model.Pick>) -> Bool { picks.all(|p| is_some(find_bin(bins, sku: p.sku, location: p.location))) }
fn fit(bins: List<model.Bin>, picks: List<model.Pick>) -> Bool { known(bins, picks) && bins.all(|b| units(picks, b) <= b.on_hand - b.reserved) }
fn held(bins: List<model.Bin>, picks: List<model.Pick>) -> Bool { known(bins, picks) && bins.all(|b| units(picks, b) <= b.reserved) }

pub fn on_hand("""),
        ("stock.axs", "requires sane(bins) && sane_picks(picks)\n{\n    var all = bins\n    for p in picks { all = adjust(all, sku: p.sku, location: p.location, hand: 0, held: p.qty) }",
         "requires sane(bins) && sane_picks(picks) && fit(bins, picks)\n{\n    var all = bins\n    for p in picks { all = adjust(all, sku: p.sku, location: p.location, hand: 0, held: p.qty) }"),
        ("stock.axs", "requires sane(bins) && sane_picks(picks)\n", "requires sane(bins) && sane_picks(picks) && held(bins, picks)\n"),
        ("orders.axs", "fn replace(s: model.State, i: Int, o: model.Order) -> model.State\nrequires i >= 0 && i < s.orders.len()\n{ model.with_orders(s, s.orders.set(i, o)) }",
         "fn replace(s: model.State, i: Int, o: model.Order) -> model.State { model.with_orders(s, s.orders.set(i, o)) }"),
        ("pricing.axs", "        && o.lines.all(|l| l.qty >= 1", "        && o.subtotal >= 0 && o.subtotal <= 1000000000000000000 && o.lines.all(|l| l.qty >= 1"),
        ("stock.axs", 'test available_a: available(two_bins(), "A") == 12\n', ""),
        ("pricing.axs", """// The unit price: a draft follows the catalogue, a placed order keeps its price.
pub fn unit_price(s: model.State, o: model.Order, l: model.Line) -> Int {
    match lookup.product(s, l.sku) {
        Some(i) => if o.status == model.Draft { s.products[i].price } else { l.price },
        None => l.price
    }
}

""", ""),
        ("pricing.axs", "    let price = unit_price(s, o, l)\n    let gross = price * l.qty\n", "    let gross = l.price * l.qty\n"),
        ("pricing.axs", "Priced(sku: l.sku, qty: l.qty, price: price,", "Priced(sku: l.sku, qty: l.qty, price: l.price,"),
        ("pricing.axs", "ensures result.discount >= 0 && result.tax >= 0", "ensures result.tax >= 0"),
        ("pricing.axs", "    let gross = lines.map(|l| l.gross).sum()\n", ""),
        ("pricing.axs", "Totals(subtotal: gross, discount: gross - net,", "Totals(subtotal: o.subtotal, discount: o.subtotal - net,"),
        ("orders.axs", """fn rebuild(o: model.Order, status: model.Status, lines: List<model.Line>, picks: List<model.Pick>) -> model.Order {
    model.Order(id: o.id, customer: o.customer, status: status, lines: lines, coupon: o.coupon, picks: picks, returns: o.returns)
}""", """fn with_status(o: model.Order, status: model.Status, picks: List<model.Pick>) -> model.Order {
    model.Order(id: o.id, customer: o.customer, status: status, lines: o.lines, coupon: o.coupon, picks: picks, returns: o.returns, subtotal: o.subtotal)
}"""),
        ("orders.axs", "coupon: None, picks: [], returns: [])", "coupon: None, picks: [], returns: [], subtotal: 0)"),
        ("orders.axs", """                        let lines = o.lines.push(model.Line(sku: sku, qty: n, price: s.products[p].price))
                        model.Done(replace(s, i, rebuild(o, status: o.status, lines: lines, picks: o.picks)),""",
         """                        let price = s.products[p].price
                        let longer = model.Order(id: o.id, customer: o.customer, status: o.status, lines: o.lines.push(model.Line(sku: sku, qty: n, price: price)),
                            coupon: o.coupon, picks: o.picks, returns: o.returns, subtotal: o.subtotal + price * n)
                        model.Done(replace(s, i, longer),"""),
        ("orders.axs", "                picks: o.picks, returns: o.returns)", "                picks: o.picks, returns: o.returns, subtotal: o.subtotal)"),
        ("orders.axs", "        let have = stock.available(s.bins, l.sku)\n", "        let have = match lookup.product(s, l.sku) { Some(i) => s.products[i].free, None => 0 }\n"),
        ("orders.axs", "            let lines = o.lines.map(|l| model.Line(sku: l.sku, qty: l.qty, price: pricing.unit_price(s, o, l)))\n", ""),
        ("orders.axs", "            var picks: List<model.Pick> = []\n            for l in lines {", "            var products = s.products\n            var picks: List<model.Pick> = []\n            for l in o.lines {"),
        ("orders.axs", "                bins = stock.reserve(bins, part)\n", "                bins = stock.reserve(bins, part)\n                products = stock.add_free(products, l.sku, 0 - l.qty)\n"),
        ("orders.axs", """            let placed = rebuild(o, status: model.Placed, lines: lines, picks: picks)
            model.Done(replace(model.with_bins(s, bins), i, placed), [""", """            let placed = with_status(o, status: model.Placed, picks: picks)
            model.Done(model.with_stock(s, products: products, bins: bins, orders: s.orders.set(i, placed)), ["""),
        ("orders.axs", """            let gone = model.with_bins(s, stock.dispatch(s.bins, o.picks))
            model.Done(replace(gone, i, rebuild(o, status: model.Shipped, lines: o.lines, picks: o.picks)), [""",
         """            let orders = s.orders.set(i, with_status(o, status: model.Shipped, picks: o.picks))
            model.Done(model.with_stock(s, products: s.products, bins: stock.dispatch(s.bins, o.picks), orders: orders), ["""),
        ("orders.axs", """            let freed = model.with_bins(s, stock.release(s.bins, o.picks))
            model.Done(replace(freed, i, rebuild(o, status: model.Cancelled, lines: o.lines, picks: [])), [""",
         """            var products = s.products
            for p in o.picks { products = stock.add_free(products, p.sku, p.qty) }
            let orders = s.orders.set(i, with_status(o, status: model.Cancelled, picks: []))
            model.Done(model.with_stock(s, products: products, bins: stock.release(s.bins, o.picks), orders: orders), ["""),
        ("orders.axs", "returns: o.returns.push(model.Return(sku: sku, qty: n)))", "returns: o.returns.push(model.Return(sku: sku, qty: n)), subtotal: o.subtotal)"),
        ("orders.axs", "model.Done(replace(model.with_bins(s, bins), i, changed), [\"ok returned",
         "model.Done(model.with_stock(s, products: stock.add_free(s.products, sku, n), bins: bins, orders: s.orders.set(i, changed)),\n                        [\"ok returned"),
        ("reports.axs", "    if is_none(lookup.product(s, sku)) { return model.Refused(\"unknown product \" + sku) }\n", "    let Some(at) = lookup.product(s, sku) else { return model.Refused(\"unknown product \" + sku) }\n"),
        ("reports.axs", "show(stock.available(s.bins, sku))]", "show(s.products[at].free)]"),
        ("reports.axs", "show(stock.available(s.bins, p.sku)) + \" value \"", "show(p.free) + \" value \""),
        ("reports.axs", "stock.available(s.bins, p.sku) * p.price", "p.free * p.price"),
    ]


RUST_CHECK = '''impl State {
    /// The rules at the types above. `execute` calls this after every command, in debug builds.
    pub fn check(&self) {
        for b in &self.bins {
            assert!(0 <= b.reserved && b.reserved <= b.on_hand, "reserved more than on hand: {b:?}");
            let placed = self.orders.iter().filter(|o| o.status == Status::Placed).flat_map(|o| &o.picks);
            let held: i64 = placed.filter(|p| p.sku == b.sku && p.location == b.location).map(|p| p.qty).sum();
            assert!(b.reserved == held, "reserved units are not those picked by placed orders: {b:?}, picked {held}");
        }
        for p in &self.products {
            let free: i64 = self.bins.iter().filter(|b| b.sku == p.sku).map(|b| b.on_hand - b.reserved).sum();
            assert!(p.free == free, "free units: {p:?}, but the bins have {free}");
        }
        for o in &self.orders {
            assert!(o.subtotal == o.lines.iter().map(|l| l.price * l.qty).sum::<i64>(), "subtotal is not the sum of the lines: {o:?}");
            for l in &o.lines {
                let ordered: i64 = o.lines.iter().filter(|x| x.sku == l.sku).map(|x| x.qty).sum();
                let picked: i64 = o.picks.iter().filter(|x| x.sku == l.sku).map(|x| x.qty).sum();
                assert!(o.status != Status::Placed || picked == ordered, "a placed order has not picked its lines: {o:?}");
                let now = self.products.iter().find(|p| p.sku == l.sku).map(|p| p.price);
                assert!(o.status != Status::Draft || now == Some(l.price), "a draft without the current price: {o:?}");
            }
            assert!(matches!(o.status, Status::Placed | Status::Shipped) || o.picks.is_empty(), "picks without a placed order: {o:?}");
        }
    }
}

'''


def rust(rules):
    out = [
        ("model.rs", "#[derive(Debug, Clone)]\npub struct Product {\n    pub sku: String,\n    pub price: i64,\n    pub category: Category,\n    pub name: String,\n}",
         f"/// {NOTES['free']}\n#[derive(Debug, Clone)]\npub struct Product {{\n    pub sku: String,\n    pub price: i64,\n    pub category: Category,\n    pub name: String,\n    pub free: i64,\n}}"),
        ("model.rs", "#[derive(Debug, Clone, PartialEq, Eq)]\npub struct Bin {", f"/// {NOTES['bin']}\n#[derive(Debug, Clone, PartialEq, Eq)]\npub struct Bin {{"),
        ("model.rs", "/// `price` is the unit price that holds once the order is placed; a draft follows the catalogue.\n", f"/// {NOTES['draft']}\n"),
        ("model.rs", "#[derive(Debug, Clone)]\npub struct Order {", f"/// {NOTES['subtotal']}\n/// {NOTES['picks']}\n#[derive(Debug, Clone)]\npub struct Order {{"),
        ("model.rs", "    pub returns: Vec<Return>,\n}", "    pub returns: Vec<Return>,\n    pub subtotal: i64,\n}"),
        ("model.rs", "#[derive(Debug, Default)]\npub struct State {", f"/// {NOTES['held']}\n#[derive(Debug, Default)]\npub struct State {{"),
        ("catalog.rs", "category, name: name.into() });", "category, name: name.into(), free: 0 });"),
        ("catalog.rs", "    Ok(vec![format!(\"ok price {sku} {}\", money::show(p.price))])", """    let price = p.price;
    for o in s.orders.iter_mut().filter(|o| o.status == Status::Draft) {
        for l in o.lines.iter_mut().filter(|l| l.sku == sku) {
            o.subtotal += (price - l.price) * l.qty;
            l.price = price;
        }
    }
    Ok(vec![format!("ok price {sku} {}", money::show(price))])"""),
        ("catalog.rs", "Outcome, Product, State, Tier};", "Outcome, Product, State, Status, Tier};"),
        ("catalog.rs", "    stock::adjust(&mut s.bins, sku, location, n, 0);\n", "    stock::adjust(&mut s.bins, sku, location, n, 0);\n    s.add_free(sku, n);\n"),
        ("lookup.rs", "    pub fn tier_of(", """    /// `n` more units of a product can be sold, or fewer if `n` is negative.
    pub fn add_free(&mut self, sku: &str, n: i64) {
        for p in self.products.iter_mut().filter(|p| p.sku == sku) {
            p.free += n;
        }
    }

    pub fn tier_of("""),
        ("stock.rs", "pub fn available(bins: &[Bin], sku: &str) -> i64 {\n    on_hand(bins, sku) - reserved(bins, sku)\n}\n\n", ""),
        ("stock.rs", "        assert_eq!(available(&bins, \"A\"), 12);\n", ""),
        ("stock.rs", "        assert_eq!(available(&bins, \"A\"), 5);\n", "        assert_eq!(reserved(&bins, \"A\"), 9);\n"),
        ("pricing.rs", """/// The unit price: a draft follows the catalogue, a placed order keeps its price.
pub fn unit_price(s: &State, o: &Order, l: &Line) -> i64 {
    match s.product(&l.sku) {
        Some(p) if o.status == Status::Draft => p.price,
        _ => l.price,
    }
}

""", ""),
        ("pricing.rs", "Order, State, Status, Tier};", "Order, State, Tier};"),
        ("pricing.rs", "    let price = unit_price(s, o, l);\n    let gross = price * l.qty;\n", "    let gross = l.price * l.qty;\n"),
        ("pricing.rs", "qty: l.qty, price, gross,", "qty: l.qty, price: l.price, gross,"),
        ("pricing.rs", "    let subtotal: i64 = lines.iter().map(|l| l.gross).sum();\n", ""),
        ("pricing.rs", "Totals { subtotal, discount: subtotal - net,", "Totals { subtotal: o.subtotal, discount: o.subtotal - net,"),
        ("orders.rs", "        returns: vec![],\n", "        returns: vec![],\n        subtotal: 0,\n"),
        ("orders.rs", "    s.orders[i].lines.push(Line { sku: sku.into(), qty: n, price });\n", "    s.orders[i].lines.push(Line { sku: sku.into(), qty: n, price });\n    s.orders[i].subtotal += price * n;\n"),
        ("orders.rs", "        let have = stock::available(&s.bins, &l.sku);\n", "        let have = s.product(&l.sku).map_or(0, |p| p.free);\n"),
        ("orders.rs", "    for l in &mut placed.lines {\n        l.price = pricing::unit_price(s, &s.orders[i], l);\n    }\n", ""),
        ("orders.rs", "        placed.picks.extend(part);\n", "        placed.picks.extend(part);\n        s.add_free(&l.sku, -l.qty);\n"),
        ("orders.rs", "    stock::release(&mut s.bins, &s.orders[i].picks);\n    s.orders[i].picks.clear();\n", "    let picks = std::mem::take(&mut s.orders[i].picks);\n    stock::release(&mut s.bins, &picks);\n    for p in &picks {\n        s.add_free(&p.sku, p.qty);\n    }\n"),
        ("orders.rs", "    stock::adjust(&mut s.bins, sku, &first, n, 0);\n", "    stock::adjust(&mut s.bins, sku, &first, n, 0);\n    s.add_free(sku, n);\n"),
        ("reports.rs", "    if s.product(sku).is_none() {\n        return Err(format!(\"unknown product {sku}\"));\n    }\n", "    let free = s.product(sku).ok_or(format!(\"unknown product {sku}\"))?.free;\n"),
        ("reports.rs", "        \"{sku} on hand {} reserved {} available {}\",", "        \"{sku} on hand {} reserved {} available {free}\","),
        ("reports.rs", "        stock::reserved(&s.bins, sku),\n        stock::available(&s.bins, sku)\n", "        stock::reserved(&s.bins, sku)\n"),
        ("reports.rs", """            .map(|p| {
                let n = stock::available(&s.bins, &p.sku);
                format!("{} available {n} value {}", p.sku, money::show(n * p.price))
            })""", """            .map(|p| format!("{} available {} value {}", p.sku, p.free, money::show(p.free * p.price)))"""),
    ]
    if rules: out += [
        ("model.rs", "/// The lines to print, or why the command was refused.", RUST_CHECK + "/// The lines to print, or why the command was refused."),
        ("lib.rs", "pub fn execute(s: &mut State, line: &str) -> Outcome {\n", """pub fn execute(s: &mut State, line: &str) -> Outcome {
    let result = command(s, line);
    if cfg!(debug_assertions) {
        s.check();
    }
    result
}

fn command(s: &mut State, line: &str) -> Outcome {
"""),
    ]
    return out


VARIANTS = {"axon-notes": axon(False), "axon-rules": axon(True), "rust-notes": rust(False), "rust-rules": rust(True)}

# ------------------------------------------------------------------ known solutions for these versions

VALUE = "lines.map(|l| l.price * l.qty).sum()"


def changed(name, old, new):
    """The known solution for the first version, with replacements."""
    def f(edits):
        out = []
        for file, a, b in edits:
            for x, y in zip(old, new): b = b.replace(x, y)
            out.append((file, a, b))
        if not any(b != d for (_, _, b), (_, _, d) in zip(out, edits)): raise ValueError(f"{name}: nothing replaced")
        return out
    return f


def app(t): return next(e for e in gold.AXON[t] if e[0] == "app.axs")
def orders(t): return next(b for f, a, b in gold.AXON[t] if f == "orders.axs")
def lib(t): return next(e for e in gold.RUST[t] if e[0] == "lib.rs")
def orders_rs(t): return next(b for f, a, b in gold.RUST[t] if f == "orders.rs")


AXON_WITH = """fn with_lines(o: model.Order, id: Str, lines: List<model.Line>, picks: List<model.Pick>, returns: List<model.Return>) -> model.Order {
    model.Order(id: id, customer: o.customer, status: o.status, lines: lines, coupon: o.coupon, picks: picks, returns: returns,
        subtotal: lines.map(|l| l.price * l.qty).sum())
}

"""
FREE = "            var products = s.products\n            for p in o.picks { products = stock.add_free(products, p.sku, p.qty) }\n"

AXON = {
    "remove": [app("remove"), ("orders.axs", "pub fn use_coupon", AXON_WITH + orders("remove").replace(
        "rebuild(o, status: o.status, lines: lines, picks: o.picks)", "with_lines(o, id: o.id, lines: lines, picks: o.picks, returns: o.returns)"))],
    "merge-lines": [("orders.axs", "lines: o.lines.push(model.Line(sku: sku, qty: n, price: price)),", """lines: match o.lines.position(|l| l.sku == sku) {
                                Some(j) => o.lines.set(j, model.Line(sku: sku, qty: o.lines[j].qty + n, price: price)),
                                None => o.lines + [model.Line(sku: sku, qty: n, price: price)]
                            },""")],
    "reopen": [app("reopen"), ("orders.axs", "pub fn units_ordered", """pub fn reopen(s: model.State, id: Str) -> model.Outcome {
    match lookup.order(s, id) {
        None => model.Refused("unknown order " + id),
        Some(i) => {
            let o = s.orders[i]
            if o.status != model.Placed { return wrong_status(o) }
""" + FREE + """            let lines = o.lines.map(|l| model.Line(sku: l.sku, qty: l.qty, price: match lookup.product(s, l.sku) { Some(k) => s.products[k].price, None => l.price }))
            let draft = model.Order(id: id, customer: o.customer, status: model.Draft, lines: lines, coupon: o.coupon, picks: [], returns: o.returns,
                subtotal: lines.map(|l| l.price * l.qty).sum())
            model.Done(model.with_stock(s, products: products, bins: stock.release(s.bins, o.picks), orders: s.orders.set(i, draft)), ["ok reopened " + id])
        }
    }
}

pub fn units_ordered""")],
    "transfer": changed("transfer", ["model.with_bins(s, stock.adjust(less, sku: sku, location: to, hand: n, held: 0))"],
                        ["model.with_stock(s, products: s.products, bins: stock.adjust(less, sku: sku, location: to, hand: n, held: 0), orders: s.orders)"])(gold.AXON["transfer"]),
    "close": changed("close", ["rebuild(o, status: o.status, lines: o.lines, picks:", "model.with_orders(model.with_bins(model.with_locations(s, open), bins), orders)"],
                     ["with_status(o, status: o.status, picks:", "model.with_stock(model.with_locations(s, open), products: s.products, bins: bins, orders: orders)"])(gold.AXON["close"]),
    "split": [app("split"), ("orders.axs", "pub fn units_ordered", AXON_WITH + """pub fn split(s: model.State, id: Str, new: Str, sku: Str) -> model.Outcome {
    match lookup.order(s, id) {
        None => model.Refused("unknown order " + id),
        Some(i) => {
            let o = s.orders[i]
            if o.status != model.Placed { return wrong_status(o) }
            if is_some(lookup.order(s, new)) { return model.Refused("duplicate order " + new) }
            let stay = o.lines.filter(|l| l.sku != sku)
            if stay.len() == o.lines.len() { return model.Refused(sku + " is not in order " + id) }
            if stay.len() == 0 { return model.Refused("order " + id + " would be empty") }
            let moved = with_lines(o, id: new, lines: o.lines.filter(|l| l.sku == sku), picks: o.picks.filter(|p| p.sku == sku), returns: [])
            let rest = with_lines(o, id: id, lines: stay, picks: o.picks.filter(|p| p.sku != sku), returns: o.returns)
            model.Done(model.with_orders(s, s.orders.set(i, rest) + [moved]), ["ok split " + id + " " + new])
        }
    }
}

pub fn units_ordered""")],
    "add-to-placed": [gold.AXON["add-to-placed"][0],
        ("orders.axs", "                        let longer = ", """                        let have = s.products[p].free
                        if o.status == model.Placed && n > have {
                            return model.Refused("not enough " + sku + ": need " + show(n) + ", have " + show(have))
                        }
                        let more = if o.status == model.Placed { stock.allocate(s.bins, locations: s.locations, sku: sku, qty: n) } else { [] }
                        let products = if o.status == model.Placed { stock.add_free(s.products, sku, 0 - n) } else { s.products }
                        let longer = """),
        ("orders.axs", "coupon: o.coupon, picks: o.picks, returns: o.returns, subtotal: o.subtotal + price * n)", "coupon: o.coupon, picks: o.picks + more, returns: o.returns, subtotal: o.subtotal + price * n)"),
        ("orders.axs", "model.Done(replace(s, i, longer),", "model.Done(model.with_stock(s, products: products, bins: stock.reserve(s.bins, more), orders: s.orders.set(i, longer)),")],
    "rename": [app("rename"), ("orders.axs", "pub fn units_ordered", orders("rename").replace("coupon: o.coupon,\n", "coupon: o.coupon, subtotal: o.subtotal,\n")
        .replace("""            let a = model.with_products(s, s.products.set(i, model.Product(sku: new, price: p.price, category: p.category, name: p.name)))
            let b = model.with_bins(a, s.bins.map(""", """            let products = s.products.set(i, model.Product(sku: new, price: p.price, category: p.category, name: p.name, free: p.free))
            let bins = s.bins.map(""").replace("reserved: b.reserved) } else { b }))\n            model.Done(model.with_orders(b, s.orders.map(|o| renamed(o, sku, new))),",
        "reserved: b.reserved) } else { b })\n            model.Done(model.with_stock(s, products: products, bins: bins, orders: s.orders.map(|o| renamed(o, sku, new))),"))],
}

SUM = "lines.iter().map(|l| l.price * l.qty).sum()"
RUST = {
    "remove": changed("remove", ["    s.orders[i].lines.retain(|l| l.sku != sku);\n"],
                      [f"    let o = &mut s.orders[i];\n    o.lines.retain(|l| l.sku != sku);\n    o.subtotal = o.{SUM};\n"])(gold.RUST["remove"]),
    "merge-lines": gold.RUST["merge-lines"],
    "reopen": [lib("reopen"), ("orders.rs", "pub fn units_ordered", """pub fn reopen(s: &mut State, id: &str) -> Outcome {
    let i = s.order_in(id, &[Status::Placed])?;
    let mut o = s.orders[i].clone();
    stock::release(&mut s.bins, &o.picks);
    for p in &o.picks {
        s.add_free(&p.sku, p.qty);
    }
    o.picks.clear();
    o.status = Status::Draft;
    for l in &mut o.lines {
        l.price = s.product(&l.sku).map_or(l.price, |p| p.price);
    }
    o.subtotal = o.lines.iter().map(|l| l.price * l.qty).sum();
    s.orders[i] = o;
    Ok(vec![format!("ok reopened {id}")])
}

pub fn units_ordered""")],
    "transfer": gold.RUST["transfer"],
    "close": gold.RUST["close"],
    "split": changed("split", ["    o.picks.retain(|p| p.sku != sku);\n"], [f"    o.picks.retain(|p| p.sku != sku);\n    o.subtotal = o.{SUM};\n    moved.subtotal = moved.{SUM};\n"])(gold.RUST["split"]),
    "add-to-placed": changed("add-to-placed", ["        let have = stock::available(&s.bins, sku);\n", "        s.orders[i].picks.extend(more);\n"],
                             ["        let have = s.product(sku).map_or(0, |p| p.free);\n", "        s.orders[i].picks.extend(more);\n        s.add_free(sku, -n);\n"])(gold.RUST["add-to-placed"]),
    "rename": gold.RUST["rename"],
}
TASKS = list(AXON)


def flags(lang): return frozenset({"stored"} if lang in VARIANTS else ())


def solution(lang, task): return {"axon": gold.AXON, "rust": gold.RUST, "axon-notes": AXON, "axon-rules": AXON, "rust-notes": RUST, "rust-rules": RUST}[lang][task]


# The solutions for the first version, as far as they still apply: what a model writes that does not know the rules. `selftest` requires that they fail.
FORGETFUL = {"axon-rules": {"remove": [app("remove"), ("orders.axs", "pub fn use_coupon", orders("remove").replace(
    "rebuild(o, status: o.status, lines: lines, picks: o.picks)", "model.Order(id: o.id, customer: o.customer, status: o.status, lines: lines, coupon: o.coupon, picks: o.picks, returns: o.returns, subtotal: o.subtotal)"))]},
             "rust-rules": {t: gold.RUST[t] for t in ("remove", "reopen", "split")}}
FORGETFUL["axon-notes"], FORGETFUL["rust-notes"] = FORGETFUL["axon-rules"], FORGETFUL["rust-rules"]
