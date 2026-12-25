// The life of an order: draft -> placed -> shipped, or cancelled before it ships.
module orders

import model
import money
import lookup
import stock
import pricing

fn rebuild(o: model.Order, status: model.Status, lines: List<model.Line>, picks: List<model.Pick>) -> model.Order {
    model.Order(id: o.id, customer: o.customer, status: status, lines: lines, coupon: o.coupon, picks: picks, returns: o.returns)
}

fn replace(s: model.State, i: Int, o: model.Order) -> model.State
requires i >= 0 && i < s.orders.len()
{ model.with_orders(s, s.orders.set(i, o)) }

fn wrong_status(o: model.Order) -> model.Outcome { model.Refused("order " + o.id + " is " + model.status_name(o.status)) }

pub fn create(s: model.State, id: Str, customer: Str) -> model.Outcome {
    if is_some(lookup.order(s, id)) { return model.Refused("duplicate order " + id) }
    if is_none(lookup.customer(s, customer)) { return model.Refused("unknown customer " + customer) }
    let o = model.Order(id: id, customer: customer, status: model.Draft, lines: [], coupon: None, picks: [], returns: [])
    model.Done(model.with_orders(s, s.orders.push(o)), ["ok order " + id])
}

pub fn add_line(s: model.State, id: Str, sku: Str, qty: Str) -> model.Outcome {
    match lookup.order(s, id) {
        None => model.Refused("unknown order " + id),
        Some(i) => {
            let o = s.orders[i]
            if o.status != model.Draft { return wrong_status(o) }
            match lookup.product(s, sku) {
                None => model.Refused("unknown product " + sku),
                Some(p) => match money.parse_quantity(qty) {
                    None => model.Refused("bad quantity " + qty),
                    Some(n) => {
                        let lines = o.lines.push(model.Line(sku: sku, qty: n, price: s.products[p].price))
                        model.Done(replace(s, i, rebuild(o, status: o.status, lines: lines, picks: o.picks)),
                            ["ok add " + id + " " + sku + " " + show(n)])
                    }
                }
            }
        }
    }
}

pub fn use_coupon(s: model.State, id: Str, code: Str) -> model.Outcome {
    match lookup.order(s, id) {
        None => model.Refused("unknown order " + id),
        Some(i) => {
            let o = s.orders[i]
            if o.status != model.Draft { return wrong_status(o) }
            if is_none(lookup.coupon(s, code)) { return model.Refused("unknown coupon " + code) }
            let changed = model.Order(id: o.id, customer: o.customer, status: o.status, lines: o.lines, coupon: Some(code),
                picks: o.picks, returns: o.returns)
            model.Done(replace(s, i, changed), ["ok use " + id + " " + code])
        }
    }
}

// Why an order cannot be placed; "" if it can.
fn obstacle(s: model.State, o: model.Order) -> Str {
    if o.lines.len() == 0 { return "order " + o.id + " is empty" }
    match o.coupon {
        Some(code) => match lookup.coupon(s, code) {
            Some(i) => if pricing.totals(s, o).subtotal < s.coupons[i].minimum {
                return "coupon " + code + " needs " + money.show_money(s.coupons[i].minimum)
            },
            None => {}
        },
        None => {}
    }
    for l in o.lines {
        let need = o.lines.filter(|x| x.sku == l.sku).map(|x| x.qty).sum()
        let have = stock.available(s.bins, l.sku)
        if need > have { return "not enough " + l.sku + ": need " + show(need) + ", have " + show(have) }
    }
    ""
}

pub fn place(s: model.State, id: Str) -> model.Outcome {
    match lookup.order(s, id) {
        None => model.Refused("unknown order " + id),
        Some(i) => {
            let o = s.orders[i]
            if o.status != model.Draft { return wrong_status(o) }
            let why = obstacle(s, o)
            if why != "" { return model.Refused(why) }
            let total = pricing.totals(s, o).total
            let lines = o.lines.map(|l| model.Line(sku: l.sku, qty: l.qty, price: pricing.unit_price(s, o, l)))
            var bins = s.bins
            var picks: List<model.Pick> = []
            for l in lines {
                let part = stock.allocate(bins, locations: s.locations, sku: l.sku, qty: l.qty)
                bins = stock.reserve(bins, part)
                picks = picks + part
            }
            let placed = rebuild(o, status: model.Placed, lines: lines, picks: picks)
            model.Done(replace(model.with_bins(s, bins), i, placed), ["ok placed " + id + " " + money.show_money(total)])
        }
    }
}

pub fn ship(s: model.State, id: Str) -> model.Outcome {
    match lookup.order(s, id) {
        None => model.Refused("unknown order " + id),
        Some(i) => {
            let o = s.orders[i]
            if o.status != model.Placed { return wrong_status(o) }
            let gone = model.with_bins(s, stock.dispatch(s.bins, o.picks))
            model.Done(replace(gone, i, rebuild(o, status: model.Shipped, lines: o.lines, picks: o.picks)), ["ok shipped " + id])
        }
    }
}

pub fn cancel(s: model.State, id: Str) -> model.Outcome {
    match lookup.order(s, id) {
        None => model.Refused("unknown order " + id),
        Some(i) => {
            let o = s.orders[i]
            if o.status == model.Shipped || o.status == model.Cancelled { return wrong_status(o) }
            let freed = model.with_bins(s, stock.release(s.bins, o.picks))
            model.Done(replace(freed, i, rebuild(o, status: model.Cancelled, lines: o.lines, picks: [])), ["ok cancelled " + id])
        }
    }
}

pub fn units_ordered(o: model.Order, sku: Str) -> Int { o.lines.filter(|l| l.sku == sku).map(|l| l.qty).sum() }
pub fn units_returned(o: model.Order, sku: Str) -> Int { o.returns.filter(|r| r.sku == sku).map(|r| r.qty).sum() }

// Returned units go back on hand at the first location.
pub fn take_back(s: model.State, id: Str, sku: Str, qty: Str) -> model.Outcome {
    match lookup.order(s, id) {
        None => model.Refused("unknown order " + id),
        Some(i) => {
            let o = s.orders[i]
            if o.status != model.Shipped { return wrong_status(o) }
            if is_none(lookup.product(s, sku)) { return model.Refused("unknown product " + sku) }
            match money.parse_quantity(qty) {
                None => model.Refused("bad quantity " + qty),
                Some(n) => {
                    let left = units_ordered(o, sku) - units_returned(o, sku)
                    if n > left {
                        return model.Refused("cannot return " + show(n) + " " + sku + ": " + show(left) + " left")
                    }
                    let changed = model.Order(id: o.id, customer: o.customer, status: o.status, lines: o.lines,
                        coupon: o.coupon, picks: o.picks, returns: o.returns.push(model.Return(sku: sku, qty: n)))
                    let bins = stock.adjust(s.bins, sku: sku, location: s.locations[0], hand: n, held: 0)
                    model.Done(replace(model.with_bins(s, bins), i, changed), ["ok returned " + id + " " + sku + " " + show(n)])
                }
            }
        }
    }
}
