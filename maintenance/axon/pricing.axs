// What an order costs. Every discount and the tax are computed per line, one after the other:
// bulk discount, customer tier, coupon, then tax on what is left.
module pricing

import model
import money
import lookup

type Priced { sku: Str, qty: Int, price: Int, gross: Int, net: Int, tax: Int }
type Totals { subtotal: Int, discount: Int, tax: Int, total: Int }

pub fn tier_percent(t: model.Tier) -> Int
ensures result >= 0 && result <= 100
{ match t { model.Basic => 0, model.Silver => 5, model.Gold => 10 } }

pub fn tax_percent(c: model.Category) -> Int
ensures result >= 0 && result <= 100
{ match c { model.Standard => 20, model.Reduced => 10, model.Exempt => 0 } }

// Large lines are 5% cheaper.
pub fn bulk_percent(qty: Int) -> Int
ensures result >= 0 && result <= 100
{ if qty > 10 { 5 } else { 0 } }

pub fn coupon_percent(s: model.State, o: model.Order) -> Int {
    match o.coupon {
        Some(code) => match lookup.coupon(s, code) { Some(i) => s.coupons[i].percent, None => 0 },
        None => 0
    }
}

fn less(amount: Int, p: Int) -> Int
requires amount >= 0 && amount <= 1000000000000000 && p >= 0 && p <= 100
ensures result >= 0 && result <= amount
{ amount - money.percent(amount, p) }

// The unit price: a draft follows the catalogue, a placed order keeps its price.
pub fn unit_price(s: model.State, o: model.Order, l: model.Line) -> Int {
    match lookup.product(s, l.sku) {
        Some(i) => if o.status == model.Draft { s.products[i].price } else { l.price },
        None => l.price
    }
}

// Quantities and prices that commands can produce.
pub fn sane_order(s: model.State, o: model.Order) -> Bool {
    s.products.all(|p| p.price >= 0 && p.price <= 999999999) && s.coupons.all(|c| c.percent >= 1 && c.percent <= 90)
        && o.lines.all(|l| l.qty >= 1 && l.qty <= 1000000 && l.price >= 0 && l.price <= 999999999)
}

pub fn price_line(s: model.State, o: model.Order, l: model.Line) -> Priced {
    let price = unit_price(s, o, l)
    let gross = price * l.qty
    let bulk = less(gross, bulk_percent(l.qty))
    let tiered = less(bulk, tier_percent(lookup.tier_of(s, o.customer)))
    let net = less(tiered, coupon_percent(s, o))
    let rate = match lookup.product(s, l.sku) { Some(i) => tax_percent(s.products[i].category), None => 0 }
    Priced(sku: l.sku, qty: l.qty, price: price, gross: gross, net: net, tax: money.percent(net, rate))
}

pub fn price_order(s: model.State, o: model.Order) -> List<Priced>
requires sane_order(s, o)
{ o.lines.map(|l| price_line(s, o, l)) }

pub fn totals(s: model.State, o: model.Order) -> Totals
requires sane_order(s, o)
ensures result.discount >= 0 && result.tax >= 0 && result.total == result.subtotal - result.discount + result.tax
{
    let lines = price_order(s, o)
    let gross = lines.map(|l| l.gross).sum()
    let net = lines.map(|l| l.net).sum()
    let tax = lines.map(|l| l.tax).sum()
    Totals(subtotal: gross, discount: gross - net, tax: tax, total: net + tax)
}

test bulk_large: bulk_percent(11) == 5
test bulk_small: bulk_percent(9) == 0
test less_five: less(1000, 5) == 950
