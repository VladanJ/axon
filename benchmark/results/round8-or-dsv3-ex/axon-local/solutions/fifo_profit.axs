module fifo_profit

type Lot { quantity: Int, price: Int }

fn fifo_profit(commands: List<Str>) -> List<Int> {
    var inventory: List<Lot> = []
    var realized_profit = 0
    var rejected_count = 0

    for cmd in commands {
        let parts = cmd.split(" ")
        if parts.len() == 3 {
            match parts[0] {
                "buy" => {
                    match (parts[1].parse_int(), parts[2].parse_int()) {
                        (Some(q), Some(p)) => {
                            if q > 0 && p > 0 {
                                inventory.push(Lot(quantity: q, price: p))
                            } else {
                                rejected_count += 1
                            }
                        }
                        _ => rejected_count += 1
                    }
                }
                "sell" => {
                    match (parts[1].parse_int(), parts[2].parse_int()) {
                        (Some(q), Some(p)) => {
                            if q > 0 && p > 0 {
                                var remaining = q
                                var new_inventory: List<Lot> = []
                                var profit = 0
                                for lot in inventory {
                                    if remaining > 0 {
                                        let sell_qty = min(lot.quantity, remaining)
                                        profit += sell_qty * (p - lot.price)
                                        remaining -= sell_qty
                                        if lot.quantity > sell_qty {
                                            new_inventory.push(Lot(quantity: lot.quantity - sell_qty, price: lot.price))
                                        }
                                    } else {
                                        new_inventory.push(lot)
                                    }
                                }
                                if remaining == 0 {
                                    realized_profit += profit
                                    inventory = new_inventory
                                } else {
                                    rejected_count += 1
                                }
                            } else {
                                rejected_count += 1
                            }
                        }
                        _ => rejected_count += 1
                    }
                }
                _ => rejected_count += 1
            }
        } else {
            rejected_count += 1
        }
    }

    [realized_profit, inventory.fold(0, |acc, lot| acc + lot.quantity), rejected_count]
}

test example1: fifo_profit(["buy 10 5", "buy 5 8", "sell 12 10"]) == [54, 3, 0]
test example2: fifo_profit(["sell 1 1"]) == [0, 0, 1]
test example3: fifo_profit(["buy 3 2", "sell 3 1", "buy 0 1"]) == [-3, 0, 1]
test example4: fifo_profit([]) == [0, 0, 0]
