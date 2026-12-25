//! Commands that set things up: products, prices, locations, deliveries, customers, coupons.

use crate::model::{Category, Coupon, Customer, Outcome, Product, State, Tier};
use crate::{money, stock};

pub fn add_product(s: &mut State, sku: &str, price: &str, category: &str, name: &str) -> Outcome {
    if s.product(sku).is_some() {
        return Err(format!("duplicate product {sku}"));
    }
    let price = money::parse(price).ok_or(format!("bad price {price}"))?;
    let category = Category::parse(category).ok_or(format!("bad category {category}"))?;
    s.products.push(Product { sku: sku.into(), price, category, name: name.into() });
    Ok(vec![format!("ok product {sku}")])
}

pub fn set_price(s: &mut State, sku: &str, price: &str) -> Outcome {
    let p = s.products.iter_mut().find(|p| p.sku == sku).ok_or(format!("unknown product {sku}"))?;
    p.price = money::parse(price).ok_or(format!("bad price {price}"))?;
    Ok(vec![format!("ok price {sku} {}", money::show(p.price))])
}

pub fn add_location(s: &mut State, name: &str) -> Outcome {
    if s.locations.iter().any(|l| l == name) {
        return Err(format!("duplicate location {name}"));
    }
    s.locations.push(name.into());
    Ok(vec![format!("ok location {name}")])
}

pub fn receive(s: &mut State, sku: &str, location: &str, qty: &str) -> Outcome {
    if s.product(sku).is_none() {
        return Err(format!("unknown product {sku}"));
    }
    if !s.locations.iter().any(|l| l == location) {
        return Err(format!("unknown location {location}"));
    }
    let n = money::parse_quantity(qty).ok_or(format!("bad quantity {qty}"))?;
    stock::adjust(&mut s.bins, sku, location, n, 0);
    let now = stock::find_bin(&s.bins, sku, location).map_or(0, |b| b.on_hand);
    Ok(vec![format!("ok stock {sku} {location} {now}")])
}

pub fn add_customer(s: &mut State, id: &str, tier: &str, name: &str) -> Outcome {
    if s.customer(id).is_some() {
        return Err(format!("duplicate customer {id}"));
    }
    let tier = Tier::parse(tier).ok_or(format!("bad tier {tier}"))?;
    s.customers.push(Customer { id: id.into(), tier, name: name.into() });
    Ok(vec![format!("ok customer {id}")])
}

pub fn add_coupon(s: &mut State, code: &str, percent: &str, minimum: &str) -> Outcome {
    if s.coupon(code).is_some() {
        return Err(format!("duplicate coupon {code}"));
    }
    let percent = money::parse_within(percent, 1, 90).ok_or(format!("bad percent {percent}"))?;
    let minimum = money::parse(minimum).ok_or(format!("bad price {minimum}"))?;
    s.coupons.push(Coupon { code: code.into(), percent, minimum });
    Ok(vec![format!("ok coupon {code}")])
}
