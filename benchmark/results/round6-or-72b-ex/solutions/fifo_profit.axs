module fifo_profit

type Lot { quantity: Int, price: Int }

fn parse_command(cmd: Str) -> Option<(Str, Int, Int)>
requires cmd.len() > 0
ensures match result {
    Some((verb, q, p)) => verb == "buy" || verb == "sell" && q > 0 && p > 0,
    None => true
}
{
    let parts = cmd.split(" ")
    if parts.len() != 3 { return None }
    let verb = parts[0]
    match parts[1].parse_int(), parts[2].parse_int() {
        Some(q), Some(p) => if q > 0 && p > 0 { Some((verb, q, p)) } else { None },
        _ => None
    }
}

fn fifo_profit(commands: List<Str>) -> List<Int>
ensures result.len() == 3
{
    var inventory: List<Lot> = []
    var realized_profit = 0
    var units_held = 0
    var rejected_count = 0

    for cmd in commands {
        match parse_command(cmd) {
            Some(("buy", q, p)) => {
                inventory.push(Lot { quantity: q, price: p })
                units_held += q
            },
            Some(("sell", q, p)) => {
                if units_held >= q {
                    var sold = 0
                    while sold < q {
                        if inventory.len() == 0 { break }
                        let lot = inventory[0]
                        if lot.quantity > q - sold {
                            realized_profit += (p - lot.price) * (q - sold)
                            lot.quantity -= q - sold
                            sold = q
                        } else {
                            realized_profit += (p - lot.price) * lot.quantity
                            sold += lot.quantity
                            inventory.pop()
                        }
                    }
                    units_held -= q
                } else {
                    rejected_count += 1
                }
            },
            None => rejected_count += 1
        }
    }

    [realized_profit, units_held, rejected_count]
}

test fifo_profit1: fifo_profit(["buy 10 5", "buy 5 8", "sell 12 10"]) == [54, 3, 0]
test fifo_profit2: fifo_profit(["sell 1 1"]) == [0, 0, 1]
test fifo_profit3: fifo_profit(["buy 3 2", "sell 3 1", "buy 0 1"]) == [-3, 0, 1]
test fifo_profit4: fifo_profit([]) == [0, 0, 0]
