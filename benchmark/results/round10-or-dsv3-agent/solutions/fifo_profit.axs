module fifo_profit

type Lot { quantity: Int, price: Int }

fn fifo_profit(commands: List<Str>) -> List<Int> {
    var lots: List<Lot> = []
    var realized_profit = 0
    var rejected_count = 0

    for cmd in commands {
        let parts = cmd.split(" ")
        if parts.len() == 3 {
            match (parts[0], parts[1].parse_int(), parts[2].parse_int()) {
                ("buy", Some(q), Some(p)) if q > 0 && p > 0 => {
                    lots.push(Lot(quantity: q, price: p))
                },
                ("sell", Some(q), Some(p)) if q > 0 && p > 0 => {
                    var remaining = q
                    var new_lots: List<Lot> = []
                    var profit = 0
                    var enough = true

                    for lot in lots {
                        if remaining <= 0 {
                            new_lots.push(lot)
                        } else if lot.quantity <= remaining {
                            profit += lot.quantity * (p - lot.price)
                            remaining -= lot.quantity
                        } else {
                            profit += remaining * (p - lot.price)
                            new_lots.push(Lot(quantity: lot.quantity - remaining, price: lot.price))
                            remaining = 0
                        }
                    }

                    if remaining > 0 {
                        rejected_count += 1
                        enough = false
                    }

                    if enough {
                        lots = new_lots
                        realized_profit += profit
                    }
                },
                _ => rejected_count += 1
            }
        } else {
            rejected_count += 1
        }
    }

    [realized_profit, lots.fold(0, |acc, lot| acc + lot.quantity), rejected_count]
}

test example1: fifo_profit(["buy 10 5", "buy 5 8", "sell 12 10"]) == [54, 3, 0]
test example2: fifo_profit(["sell 1 1"]) == [0, 0, 1]
test example3: fifo_profit(["buy 3 2", "sell 3 1", "buy 0 1"]) == [-3, 0, 1]
test example4: fifo_profit([]) == [0, 0, 0]
