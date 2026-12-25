//! The life of an order: draft -> placed -> shipped, or cancelled before it ships.

use crate::model::{Line, Order, Outcome, Return, State, Status};
use crate::{money, pricing, stock};

pub fn create(s: &mut State, id: &str, customer: &str) -> Outcome {
    if s.order(id).is_some() {
        return Err(format!("duplicate order {id}"));
    }
    if s.customer(customer).is_none() {
        return Err(format!("unknown customer {customer}"));
    }
    s.orders.push(Order {
        id: id.into(),
        customer: customer.into(),
        status: Status::Draft,
        lines: vec![],
        coupon: None,
        picks: vec![],
        returns: vec![],
    });
    Ok(vec![format!("ok order {id}")])
}

pub fn add_line(s: &mut State, id: &str, sku: &str, qty: &str) -> Outcome {
    let i = s.order_in(id, &[Status::Draft])?;
    let price = s.product(sku).ok_or(format!("unknown product {sku}"))?.price;
    let n = money::parse_quantity(qty).ok_or(format!("bad quantity {qty}"))?;
    s.orders[i].lines.push(Line { sku: sku.into(), qty: n, price });
    Ok(vec![format!("ok add {id} {sku} {n}")])
}

pub fn use_coupon(s: &mut State, id: &str, code: &str) -> Outcome {
    let i = s.order_in(id, &[Status::Draft])?;
    if s.coupon(code).is_none() {
        return Err(format!("unknown coupon {code}"));
    }
    s.orders[i].coupon = Some(code.into());
    Ok(vec![format!("ok use {id} {code}")])
}

/// Whether a draft can be placed, and if not, why.
fn placeable(s: &State, o: &Order) -> Result<(), String> {
    if o.lines.is_empty() {
        return Err(format!("order {} is empty", o.id));
    }
    if let Some(c) = o.coupon.as_ref().and_then(|c| s.coupon(c)) {
        if pricing::totals(s, o).subtotal < c.minimum {
            return Err(format!("coupon {} needs {}", c.code, money::show(c.minimum)));
        }
    }
    for l in &o.lines {
        let need = units_ordered(o, &l.sku);
        let have = stock::available(&s.bins, &l.sku);
        if need > have {
            return Err(format!("not enough {}: need {need}, have {have}", l.sku));
        }
    }
    Ok(())
}

pub fn place(s: &mut State, id: &str) -> Outcome {
    let i = s.order_in(id, &[Status::Draft])?;
    placeable(s, &s.orders[i])?;
    let total = pricing::totals(s, &s.orders[i]).total;
    let mut placed = s.orders[i].clone();
    for l in &mut placed.lines {
        l.price = pricing::unit_price(s, &s.orders[i], l);
    }
    for l in &placed.lines {
        let part = stock::allocate(&s.bins, &s.locations, &l.sku, l.qty);
        stock::reserve(&mut s.bins, &part);
        placed.picks.extend(part);
    }
    placed.status = Status::Placed;
    s.orders[i] = placed;
    Ok(vec![format!("ok placed {id} {}", money::show(total))])
}

pub fn ship(s: &mut State, id: &str) -> Outcome {
    let i = s.order_in(id, &[Status::Placed])?;
    stock::dispatch(&mut s.bins, &s.orders[i].picks);
    s.orders[i].status = Status::Shipped;
    Ok(vec![format!("ok shipped {id}")])
}

pub fn cancel(s: &mut State, id: &str) -> Outcome {
    let i = s.order_in(id, &[Status::Draft, Status::Placed])?;
    stock::release(&mut s.bins, &s.orders[i].picks);
    s.orders[i].picks.clear();
    s.orders[i].status = Status::Cancelled;
    Ok(vec![format!("ok cancelled {id}")])
}

pub fn units_ordered(o: &Order, sku: &str) -> i64 {
    o.lines.iter().filter(|l| l.sku == sku).map(|l| l.qty).sum()
}

pub fn units_returned(o: &Order, sku: &str) -> i64 {
    o.returns.iter().filter(|r| r.sku == sku).map(|r| r.qty).sum()
}

/// Returned units go back on hand at the first location.
pub fn take_back(s: &mut State, id: &str, sku: &str, qty: &str) -> Outcome {
    let i = s.order_in(id, &[Status::Shipped])?;
    if s.product(sku).is_none() {
        return Err(format!("unknown product {sku}"));
    }
    let n = money::parse_quantity(qty).ok_or(format!("bad quantity {qty}"))?;
    let left = units_ordered(&s.orders[i], sku) - units_returned(&s.orders[i], sku);
    if n > left {
        return Err(format!("cannot return {n} {sku}: {left} left"));
    }
    s.orders[i].returns.push(Return { sku: sku.into(), qty: n });
    let first = s.locations[0].clone();
    stock::adjust(&mut s.bins, sku, &first, n, 0);
    Ok(vec![format!("ok returned {id} {sku} {n}")])
}
