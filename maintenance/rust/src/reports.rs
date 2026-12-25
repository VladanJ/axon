//! Commands that only print.

use crate::model::{Outcome, State, Status};
use crate::{money, pricing, stock};

pub fn show_order(s: &State, id: &str) -> Outcome {
    let o = s.order(id).ok_or(format!("unknown order {id}"))?;
    let t = pricing::totals(s, o);
    let tier = s.tier_of(&o.customer).name();
    let mut out = vec![format!("order {id} {} customer {} {tier}", o.status.name(), o.customer)];
    for l in pricing::price_order(s, o) {
        out.push(format!("  {} x{} @ {} = {}", l.sku, l.qty, money::show(l.price), money::show(l.gross)));
    }
    if let Some(c) = &o.coupon {
        out.push(format!("  coupon {c}"));
    }
    out.push(format!("  subtotal {}", money::show(t.subtotal)));
    out.push(format!("  discount {}", money::show(t.discount)));
    out.push(format!("  tax {}", money::show(t.tax)));
    out.push(format!("  total {}", money::show(t.total)));
    Ok(out)
}

pub fn show_stock(s: &State, sku: &str) -> Outcome {
    if s.product(sku).is_none() {
        return Err(format!("unknown product {sku}"));
    }
    let mut out = vec![format!(
        "{sku} on hand {} reserved {} available {}",
        stock::on_hand(&s.bins, sku),
        stock::reserved(&s.bins, sku),
        stock::available(&s.bins, sku)
    )];
    for l in &s.locations {
        if let Some(b) = stock::find_bin(&s.bins, sku, l) {
            if b.on_hand > 0 {
                out.push(format!("  {l} {} reserved {}", b.on_hand, b.reserved));
            }
        }
    }
    Ok(out)
}

fn or_none(lines: Vec<String>) -> Vec<String> {
    if lines.is_empty() {
        vec!["none".into()]
    } else {
        lines
    }
}

fn stock_report(s: &State) -> Vec<String> {
    or_none(
        s.products
            .iter()
            .map(|p| {
                let n = stock::available(&s.bins, &p.sku);
                format!("{} available {n} value {}", p.sku, money::show(n * p.price))
            })
            .collect(),
    )
}

/// Per product: the units shipped, and what was charged for them before tax.
fn sales_report(s: &State) -> Vec<String> {
    let shipped = s.orders.iter().filter(|o| o.status == Status::Shipped);
    let sold: Vec<_> = shipped.flat_map(|o| pricing::price_order(s, o)).collect();
    let mut skus: Vec<&str> = sold.iter().map(|l| l.sku.as_str()).collect();
    skus.sort();
    skus.dedup();
    let mut out = Vec::new();
    for sku in skus {
        let mine = || sold.iter().filter(|l| l.sku == sku);
        let (units, revenue): (i64, i64) = (mine().map(|l| l.qty).sum(), mine().map(|l| l.net).sum());
        out.push(format!("{sku} units {units} revenue {}", money::show(revenue)));
    }
    let (units, revenue): (i64, i64) = (sold.iter().map(|l| l.qty).sum(), sold.iter().map(|l| l.net).sum());
    out.push(format!("total units {units} revenue {}", money::show(revenue)));
    out
}

pub fn report(s: &State, kind: &str) -> Outcome {
    match kind {
        "stock" => Ok(stock_report(s)),
        "sales" => Ok(sales_report(s)),
        _ => Err(format!("unknown report {kind}")),
    }
}
