// Commands that set things up: products, prices, locations, deliveries, customers, coupons.
module catalog

import model
import money
import lookup
import stock

pub fn add_product(s: model.State, sku: Str, price: Str, category: Str, name: Str) -> model.Outcome {
    if is_some(lookup.product(s, sku)) { return model.Refused("duplicate product " + sku) }
    match money.parse(price) {
        None => model.Refused("bad price " + price),
        Some(cents) => match model.parse_category(category) {
            None => model.Refused("bad category " + category),
            Some(c) => model.Done(
                model.with_products(s, s.products.push(model.Product(sku: sku, price: cents, category: c, name: name))),
                ["ok product " + sku])
        }
    }
}

pub fn set_price(s: model.State, sku: Str, price: Str) -> model.Outcome {
    match lookup.product(s, sku) {
        None => model.Refused("unknown product " + sku),
        Some(i) => match money.parse(price) {
            None => model.Refused("bad price " + price),
            Some(cents) => {
                let p = s.products[i]
                let changed = model.Product(sku: p.sku, price: cents, category: p.category, name: p.name)
                model.Done(model.with_products(s, s.products.set(i, changed)), ["ok price " + sku + " " + money.show_money(cents)])
            }
        }
    }
}

pub fn add_location(s: model.State, name: Str) -> model.Outcome {
    if s.locations.contains(name) { return model.Refused("duplicate location " + name) }
    model.Done(model.with_locations(s, s.locations.push(name)), ["ok location " + name])
}

pub fn receive(s: model.State, sku: Str, location: Str, qty: Str) -> model.Outcome {
    if is_none(lookup.product(s, sku)) { return model.Refused("unknown product " + sku) }
    if !s.locations.contains(location) { return model.Refused("unknown location " + location) }
    match money.parse_quantity(qty) {
        None => model.Refused("bad quantity " + qty),
        Some(n) => {
            let bins = stock.adjust(s.bins, sku: sku, location: location, hand: n, held: 0)
            let now = bins.filter(|b| b.sku == sku && b.location == location).map(|b| b.on_hand).sum()
            model.Done(model.with_bins(s, bins), ["ok stock " + sku + " " + location + " " + show(now)])
        }
    }
}

pub fn add_customer(s: model.State, id: Str, tier: Str, name: Str) -> model.Outcome {
    if is_some(lookup.customer(s, id)) { return model.Refused("duplicate customer " + id) }
    match model.parse_tier(tier) {
        None => model.Refused("bad tier " + tier),
        Some(t) => model.Done(
            model.with_customers(s, s.customers.push(model.Customer(id: id, tier: t, name: name))), ["ok customer " + id])
    }
}

pub fn add_coupon(s: model.State, code: Str, percent: Str, minimum: Str) -> model.Outcome {
    if is_some(lookup.coupon(s, code)) { return model.Refused("duplicate coupon " + code) }
    match money.parse_within(percent, lo: 1, hi: 90) {
        None => model.Refused("bad percent " + percent),
        Some(p) => match money.parse(minimum) {
            None => model.Refused("bad price " + minimum),
            Some(m) => model.Done(
                model.with_coupons(s, s.coupons.push(model.Coupon(code: code, percent: p, minimum: m))), ["ok coupon " + code])
        }
    }
}
