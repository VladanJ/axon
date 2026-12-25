// The command line of the warehouse: one command per line, `run` gives everything that is printed.
module app

import model
import catalog
import orders
import reports

fn words(line: Str) -> List<Str> { line.split(" ").filter(|w| w != "") }

fn usage(text: Str) -> model.Outcome { model.Refused("usage: " + text) }

// All words from `from` on, as one text.
fn rest(ws: List<Str>, from: Int) -> Str
requires from >= 0 && from <= ws.len()
{ ws.slice(from, ws.len()).join(" ") }

pub fn execute(s: model.State, line: Str) -> model.Outcome {
    let w = words(line)
    if w.len() == 0 { return model.Refused("empty command") }
    let cmd = w[0]
    let n = w.len() - 1
    if cmd == "product" { if n < 4 { usage("product SKU PRICE CATEGORY NAME") } else { catalog.add_product(s, sku: w[1], price: w[2], category: w[3], name: rest(w, 4)) } }
    else if cmd == "price" { if n != 2 { usage("price SKU PRICE") } else { catalog.set_price(s, sku: w[1], price: w[2]) } }
    else if cmd == "location" { if n != 1 { usage("location NAME") } else { catalog.add_location(s, w[1]) } }
    else if cmd == "receive" { if n != 3 { usage("receive SKU LOCATION QTY") } else { catalog.receive(s, sku: w[1], location: w[2], qty: w[3]) } }
    else if cmd == "customer" { if n < 3 { usage("customer ID TIER NAME") } else { catalog.add_customer(s, id: w[1], tier: w[2], name: rest(w, 3)) } }
    else if cmd == "coupon" { if n != 3 { usage("coupon CODE PERCENT MINIMUM") } else { catalog.add_coupon(s, code: w[1], percent: w[2], minimum: w[3]) } }
    else if cmd == "order" { if n != 2 { usage("order ID CUSTOMER") } else { orders.create(s, id: w[1], customer: w[2]) } }
    else if cmd == "add" { if n != 3 { usage("add ORDER SKU QTY") } else { orders.add_line(s, id: w[1], sku: w[2], qty: w[3]) } }
    else if cmd == "use" { if n != 2 { usage("use ORDER COUPON") } else { orders.use_coupon(s, id: w[1], code: w[2]) } }
    else if cmd == "place" { if n != 1 { usage("place ORDER") } else { orders.place(s, w[1]) } }
    else if cmd == "ship" { if n != 1 { usage("ship ORDER") } else { orders.ship(s, w[1]) } }
    else if cmd == "cancel" { if n != 1 { usage("cancel ORDER") } else { orders.cancel(s, w[1]) } }
    else if cmd == "return" { if n != 3 { usage("return ORDER SKU QTY") } else { orders.take_back(s, id: w[1], sku: w[2], qty: w[3]) } }
    else if cmd == "show" { if n != 1 { usage("show ORDER") } else { reports.show_order(s, w[1]) } }
    else if cmd == "stock" { if n != 1 { usage("stock SKU") } else { reports.show_stock(s, w[1]) } }
    else if cmd == "report" { if n != 1 { usage("report KIND") } else { reports.report(s, w[1]) } }
    else { model.Refused("unknown command " + cmd) }
}

// A refused command prints why and changes nothing.
pub fn run(lines: List<Str>) -> List<Str> {
    var s = model.empty()
    var out: List<Str> = []
    for line in lines {
        match execute(s, line) {
            model.Done(next, printed) => { s = next; out = out + printed },
            model.Refused(why) => { out.push("error: " + why) }
        }
    }
    out
}

fn shop() -> List<Str> {
    ["product mug 12.50 standard Red mug", "product tea 3.99 reduced Tea", "location north", "location south",
     "receive mug north 5", "receive mug south 20", "customer ann gold Ann", "coupon TEN 10 20.00", "order o1 ann"]
}

test place_and_ship: run(shop() + ["add o1 mug 12", "use o1 TEN", "place o1", "ship o1"]).slice(11, 13) == ["ok placed o1 138.51", "ok shipped o1"]
test refused_changes_nothing: run(shop() + ["add o1 mug 26", "place o1", "stock mug"]).slice(10, 12) ==
    ["error: not enough mug: need 26, have 25", "mug on hand 25 reserved 0 available 25"]
test cancel_releases: run(shop() + ["add o1 mug 6", "place o1", "cancel o1", "stock mug"])[12] == "mug on hand 25 reserved 0 available 25"
test unknown: run(["fly", "", "show"]) == ["error: unknown command fly", "error: empty command", "error: usage: show ORDER"]
