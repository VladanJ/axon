//! What an order costs. Every discount and the tax are computed per line, one after the other:
//! bulk discount, customer tier, coupon, then tax on what is left.

use crate::model::{Category, Line, Order, State, Status, Tier};
use crate::money::percent;

pub struct Priced {
    pub sku: String,
    pub qty: i64,
    pub price: i64,
    pub gross: i64,
    pub net: i64,
    pub tax: i64,
}

pub struct Totals {
    pub subtotal: i64,
    pub discount: i64,
    pub tax: i64,
    pub total: i64,
}

pub fn tier_percent(t: Tier) -> i64 {
    match t {
        Tier::Basic => 0,
        Tier::Silver => 5,
        Tier::Gold => 10,
    }
}

pub fn tax_percent(c: Category) -> i64 {
    match c {
        Category::Standard => 20,
        Category::Reduced => 10,
        Category::Exempt => 0,
    }
}

/// Large lines are 5% cheaper.
pub fn bulk_percent(qty: i64) -> i64 {
    if qty > 10 {
        5
    } else {
        0
    }
}

pub fn coupon_percent(s: &State, o: &Order) -> i64 {
    o.coupon.as_ref().and_then(|c| s.coupon(c)).map_or(0, |c| c.percent)
}

fn less(amount: i64, p: i64) -> i64 {
    amount - percent(amount, p)
}

/// The unit price: a draft follows the catalogue, a placed order keeps its price.
pub fn unit_price(s: &State, o: &Order, l: &Line) -> i64 {
    match s.product(&l.sku) {
        Some(p) if o.status == Status::Draft => p.price,
        _ => l.price,
    }
}

pub fn price_line(s: &State, o: &Order, l: &Line) -> Priced {
    let price = unit_price(s, o, l);
    let gross = price * l.qty;
    let bulk = less(gross, bulk_percent(l.qty));
    let tiered = less(bulk, tier_percent(s.tier_of(&o.customer)));
    let net = less(tiered, coupon_percent(s, o));
    let rate = s.product(&l.sku).map_or(0, |p| tax_percent(p.category));
    Priced { sku: l.sku.clone(), qty: l.qty, price, gross, net, tax: percent(net, rate) }
}

pub fn price_order(s: &State, o: &Order) -> Vec<Priced> {
    o.lines.iter().map(|l| price_line(s, o, l)).collect()
}

pub fn totals(s: &State, o: &Order) -> Totals {
    let lines = price_order(s, o);
    let subtotal: i64 = lines.iter().map(|l| l.gross).sum();
    let net: i64 = lines.iter().map(|l| l.net).sum();
    let tax: i64 = lines.iter().map(|l| l.tax).sum();
    Totals { subtotal, discount: subtotal - net, tax, total: net + tax }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bulk() {
        assert_eq!(bulk_percent(11), 5);
        assert_eq!(bulk_percent(9), 0);
        assert_eq!(less(1000, 5), 950);
    }
}
