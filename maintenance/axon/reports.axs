// Commands that only print.
module reports

import model
import money
import lookup
import stock
import pricing

fn line_text(l: pricing.Priced) -> Str {
    "  " + l.sku + " x" + show(l.qty) + " @ " + money.show_money(l.price) + " = " + money.show_money(l.gross)
}

pub fn show_order(s: model.State, id: Str) -> model.Outcome {
    match lookup.order(s, id) {
        None => model.Refused("unknown order " + id),
        Some(i) => {
            let o = s.orders[i]
            let t = pricing.totals(s, o)
            var out = ["order " + id + " " + model.status_name(o.status) + " customer " + o.customer + " "
                + model.tier_name(lookup.tier_of(s, o.customer))]
            out = out + pricing.price_order(s, o).map(|l| line_text(l))
            match o.coupon {
                Some(code) => { out.push("  coupon " + code) },
                None => {}
            }
            out.push("  subtotal " + money.show_money(t.subtotal))
            out.push("  discount " + money.show_money(t.discount))
            out.push("  tax " + money.show_money(t.tax))
            out.push("  total " + money.show_money(t.total))
            model.Done(s, out)
        }
    }
}

pub fn show_stock(s: model.State, sku: Str) -> model.Outcome {
    if is_none(lookup.product(s, sku)) { return model.Refused("unknown product " + sku) }
    var out = [sku + " on hand " + show(stock.on_hand(s.bins, sku)) + " reserved " + show(stock.reserved(s.bins, sku))
        + " available " + show(stock.available(s.bins, sku))]
    for l in s.locations {
        match stock.find_bin(s.bins, sku: sku, location: l) {
            Some(i) => if s.bins[i].on_hand > 0 {
                out.push("  " + l + " " + show(s.bins[i].on_hand) + " reserved " + show(s.bins[i].reserved))
            },
            None => {}
        }
    }
    model.Done(s, out)
}

fn or_none(lines: List<Str>) -> List<Str> { if lines.len() == 0 { ["none"] } else { lines } }

fn stock_report(s: model.State) -> List<Str> {
    or_none(s.products.map(|p| p.sku + " available " + show(stock.available(s.bins, p.sku)) + " value "
        + money.show_money(stock.available(s.bins, p.sku) * p.price)))
}

// Per product: the units shipped, and what was charged for them before tax.
fn sales_report(s: model.State) -> List<Str> {
    var sold: List<pricing.Priced> = []
    for o in s.orders { if o.status == model.Shipped { sold = sold + pricing.price_order(s, o) } }
    var out: List<Str> = []
    for sku in s.products.map(|p| p.sku).sort() {
        let mine = sold.filter(|l| l.sku == sku)
        if mine.len() > 0 {
            out.push(sku + " units " + show(mine.map(|l| l.qty).sum()) + " revenue " + money.show_money(mine.map(|l| l.net).sum()))
        }
    }
    out.push("total units " + show(sold.map(|l| l.qty).sum()) + " revenue " + money.show_money(sold.map(|l| l.net).sum()))
    out
}

pub fn report(s: model.State, kind: Str) -> model.Outcome {
    if kind == "stock" { model.Done(s, stock_report(s)) }
    else if kind == "sales" { model.Done(s, sales_report(s)) }
    else { model.Refused("unknown report " + kind) }
}
