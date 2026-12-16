module fifo_profit

type Lot { quantity: Int, price: Int }
type ParseResult = Valid(verb: Str, quantity: Int, price: Int) | Invalid

fn parse_command(cmd: Str) -> ParseResult {
    let parts = cmd.split(" ")
    if parts.len() != 3 { return Invalid }
    
    let verb = parts[0]
    if verb != "buy" && verb != "sell" { return Invalid }
    
    match parts[1].parse_int() {
        None => Invalid,
        Some(q) => {
            if q <= 0 { 
                Invalid 
            } else {
                match parts[2].parse_int() {
                    None => Invalid,
                    Some(p) => {
                        if p <= 0 { Invalid } else { Valid(verb: verb, quantity: q, price: p) }
                    }
                }
            }
        }
    }
}

fn fifo_profit(commands: List<Str>) -> List<Int> {
    var lots: List<Lot> = []
    var realized_profit = 0
    var rejected_count = 0
    
    for cmd in commands {
        match parse_command(cmd) {
            Invalid => { rejected_count += 1 },
            Valid(verb, quantity, price) => {
                if verb == "buy" {
                    lots.push(Lot(quantity: quantity, price: price))
                } else {
                    let total_units = lots.fold(0, |acc, lot| acc + lot.quantity)
                    if total_units < quantity {
                        rejected_count += 1
                    } else {
                        var remaining = quantity
                        var new_lots: List<Lot> = []
                        var i = 0
                        while remaining > 0 && i < lots.len() {
                            let lot = lots[i]
                            if lot.quantity <= remaining {
                                realized_profit += lot.quantity * (price - lot.price)
                                remaining -= lot.quantity
                            } else {
                                realized_profit += remaining * (price - lot.price)
                                new_lots.push(Lot(quantity: lot.quantity - remaining, price: lot.price))
                                remaining = 0
                            }
                            i += 1
                        }
                        while i < lots.len() {
                            new_lots.push(lots[i])
                            i += 1
                        }
                        lots = new_lots
                    }
                }
            }
        }
    }
    
    let units_held = lots.fold(0, |acc, lot| acc + lot.quantity)
    [realized_profit, units_held, rejected_count]
}

test example1: fifo_profit(["buy 10 5", "buy 5 8", "sell 12 10"]) == [54, 3, 0]
test example2: fifo_profit(["sell 1 1"]) == [0, 0, 1]
test example3: fifo_profit(["buy 3 2", "sell 3 1", "buy 0 1"]) == [-3, 0, 1]
test example4: fifo_profit([]) == [0, 0, 0]
