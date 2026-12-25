// Finding things by their key.
module lookup

import model

pub fn product(s: model.State, sku: Str) -> Option<Int> { s.products.position(|p| p.sku == sku) }
pub fn customer(s: model.State, id: Str) -> Option<Int> { s.customers.position(|c| c.id == id) }
pub fn coupon(s: model.State, code: Str) -> Option<Int> { s.coupons.position(|c| c.code == code) }
pub fn order(s: model.State, id: Str) -> Option<Int> { s.orders.position(|o| o.id == id) }

pub fn tier_of(s: model.State, id: Str) -> model.Tier {
    match customer(s, id) { Some(i) => s.customers[i].tier, None => model.Basic }
}

test nothing: product(model.empty(), "A") == None
