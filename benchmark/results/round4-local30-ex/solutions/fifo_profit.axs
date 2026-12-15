module fifo

type Lot = { units: Int, price: Int }
type Command = Buy(quantity: Int, price: Int) | Sell(quantity: Int, price: Int)

fn parse_command(cmd: Str) -> Option<Command> {
    let parts = cmd.split(" ")
    if parts.len() != 3 { return None }
    
    match (parts[1].parse_int(), parts[2].parse_int()) {
        (Some(q), Some(p)) => 
            if q > 0 && p > 0 { 
                if cmd.starts_with("buy") { Some(Buy(quantity: q, price: p)) } 
                else if cmd.starts_with("sell") { Some(Sell(quantity: q, price: p)) } 
                else { None }
            } 
            else { None },
        _ => None
    }
}

fn fifo_profit(commands: List<Str>) -> List<Int> {
    var inventory: List<Lot> = []
    var realized_profit = 0
    var units_held = 0
    var rejected_count = 0
    
    for cmd_str in commands {
        match parse_command(cmd_str) {
            Some(Buy(quantity: q, price: p)) => {
                inventory = inventory.push(Lot(units: q, price: p))
                units_held += q
            },
            Some(Sell(quantity: q, price: p)) => {
                if units_held < q {
                    rejected_count += 1
                } else {
                    var remaining = q
                    while remaining > 0 {
                        let lot = inventory[0]
                        let take = min(remaining, lot.units)
                        realized_profit += take * (p - lot.price)
                        remaining -= take
                        
                        if lot.units == take {
                            inventory = inventory.slice(1, inventory.len())
                        } else {
                            inventory[0] = Lot(units: lot.units - take, price: lot.price)
                        }
                    }
                    units_held -= q
                }
            },
            None => rejected_count += 1
        }
    }
    
    [realized_profit, units_held, rejected_count]
}

test example1: fifo_profit(["buy 10 5", "buy 5 8", "sell 12 10"]) == [54, 3, 0]
test example2: fifo_profit(["sell 1 1"]) == [0, 0, 1]
test example3: fifo_profit(["buy 3 2", "sell 3 1", "buy 0 1"]) == [-3, 0, 1]
test example4: fifo_profit([]) == [0, 0, 0]
