module fifo_profit

type Lot { quantity: Int, price: Int }

fn fifo_profit(commands: List<Str>) -> List<Int> {
    var lots: List<Lot> = []
    var realized_profit = 0
    var rejected_count = 0
    
    for cmd in commands {
        let parts = cmd.split(" ")
        if parts.len() == 3 {
            let verb = parts[0]
            let qty_str = parts[1]
            let price_str = parts[2]
            match (qty_str.parse_int(), price_str.parse_int()) {
                (Some(qty), Some(price)) if qty > 0 && price > 0 => {
                    if verb == "buy" {
                        lots.push(Lot(quantity: qty, price: price))
                    } else if verb == "sell" {
                        if lots.fold(0, |acc, lot| acc + lot.quantity) >= qty {
                            var remaining = qty
                            while remaining > 0 {
                                let oldest = lots[0]
                                if oldest.quantity <= remaining {
                                    realized_profit += oldest.quantity * (price - oldest.price)
                                    remaining -= oldest.quantity
                                    lots.pop()
                                } else {
                                    realized_profit += remaining * (price - oldest.price)
                                    lots[0] = Lot(quantity: oldest.quantity - remaining, price: oldest.price)
                                    remaining = 0
                                }
                            }
                        } else {
                            rejected_count += 1
                        }
                    } else {
                        rejected_count += 1
                    }
                },
                _ => rejected_count += 1,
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
