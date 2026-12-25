//! The command line of the warehouse: one command per line, `run` gives everything that is printed.

pub mod catalog;
pub mod lookup;
pub mod model;
pub mod money;
pub mod orders;
pub mod pricing;
pub mod reports;
pub mod stock;

use model::{Outcome, State};

fn usage(text: &str) -> Outcome {
    Err(format!("usage: {text}"))
}

pub fn execute(s: &mut State, line: &str) -> Outcome {
    let words: Vec<&str> = line.split(' ').filter(|w| !w.is_empty()).collect();
    let Some((&cmd, args)) = words.split_first() else {
        return Err("empty command".into());
    };
    match (cmd, args) {
        ("product", [sku, price, category, name @ ..]) if !name.is_empty() => {
            catalog::add_product(s, sku, price, category, &name.join(" "))
        }
        ("product", _) => usage("product SKU PRICE CATEGORY NAME"),
        ("price", [sku, price]) => catalog::set_price(s, sku, price),
        ("price", _) => usage("price SKU PRICE"),
        ("location", [name]) => catalog::add_location(s, name),
        ("location", _) => usage("location NAME"),
        ("receive", [sku, location, qty]) => catalog::receive(s, sku, location, qty),
        ("receive", _) => usage("receive SKU LOCATION QTY"),
        ("customer", [id, tier, name @ ..]) if !name.is_empty() => catalog::add_customer(s, id, tier, &name.join(" ")),
        ("customer", _) => usage("customer ID TIER NAME"),
        ("coupon", [code, percent, minimum]) => catalog::add_coupon(s, code, percent, minimum),
        ("coupon", _) => usage("coupon CODE PERCENT MINIMUM"),
        ("order", [id, customer]) => orders::create(s, id, customer),
        ("order", _) => usage("order ID CUSTOMER"),
        ("add", [id, sku, qty]) => orders::add_line(s, id, sku, qty),
        ("add", _) => usage("add ORDER SKU QTY"),
        ("use", [id, code]) => orders::use_coupon(s, id, code),
        ("use", _) => usage("use ORDER COUPON"),
        ("place", [id]) => orders::place(s, id),
        ("place", _) => usage("place ORDER"),
        ("ship", [id]) => orders::ship(s, id),
        ("ship", _) => usage("ship ORDER"),
        ("cancel", [id]) => orders::cancel(s, id),
        ("cancel", _) => usage("cancel ORDER"),
        ("return", [id, sku, qty]) => orders::take_back(s, id, sku, qty),
        ("return", _) => usage("return ORDER SKU QTY"),
        ("show", [id]) => reports::show_order(s, id),
        ("show", _) => usage("show ORDER"),
        ("stock", [sku]) => reports::show_stock(s, sku),
        ("stock", _) => usage("stock SKU"),
        ("report", [kind]) => reports::report(s, kind),
        ("report", _) => usage("report KIND"),
        _ => Err(format!("unknown command {cmd}")),
    }
}

/// A refused command prints why and changes nothing.
pub fn run<'a>(lines: impl IntoIterator<Item = &'a str>) -> Vec<String> {
    let mut s = State::default();
    let mut out = Vec::new();
    for line in lines {
        match execute(&mut s, line) {
            Ok(printed) => out.extend(printed),
            Err(why) => out.push(format!("error: {why}")),
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn after_shop(more: &[&str]) -> Vec<String> {
        let shop = [
            "product mug 12.50 standard Red mug", "product tea 3.99 reduced Tea", "location north", "location south",
            "receive mug north 5", "receive mug south 20", "customer ann gold Ann", "coupon TEN 10 20.00", "order o1 ann",
        ];
        run(shop.iter().chain(more).copied()).split_off(shop.len())
    }

    #[test]
    fn place_and_ship() {
        let out = after_shop(&["add o1 mug 12", "use o1 TEN", "place o1", "ship o1"]);
        assert_eq!(out[2..], ["ok placed o1 138.51", "ok shipped o1"]);
    }

    #[test]
    fn refused_changes_nothing() {
        let out = after_shop(&["add o1 mug 26", "place o1", "stock mug"]);
        assert_eq!(out[1..3], ["error: not enough mug: need 26, have 25", "mug on hand 25 reserved 0 available 25"]);
    }

    #[test]
    fn cancel_releases() {
        let out = after_shop(&["add o1 mug 6", "place o1", "cancel o1", "stock mug"]);
        assert_eq!(out[3], "mug on hand 25 reserved 0 available 25");
    }

    #[test]
    fn unknown() {
        let out = run(["fly", "", "show"]);
        assert_eq!(out, ["error: unknown command fly", "error: empty command", "error: usage: show ORDER"]);
    }
}
