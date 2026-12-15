module fifo_profit

type Command = Buy(q: Int, p: Int) | Sell(q: Int, p: Int)

fn parse_command(cmd: Str) -> Option<Command> {
    let parts = cmd.split(" ")
    if parts.len() != 3 {
        return None
    }
    let verb = parts[0]
    let q = parts[1].parse_int().unwrap_or(0)
    let p = parts[2].parse_int().unwrap_or(0)
    if q <= 0 || p <= 0 {
        return None
    }
    match verb {
        "buy" => Some(Buy(q: q, p: p)),
        "sell" => Some(Sell(q: q, p: p)),
        _ => None
    }
}

type Lot = { q: Int, p: Int }

fn fifo_profit(commands: List<Str>) -> List<Int> {
    var lots: List<Lot> = []
    var realized_profit: Int = 0
    var units_held: Int = 0
    var rejected_count: Int = 0

    for cmd in commands {
        match parse_command(cmd) {
            Some(Buy(q, p)) => {
                lots = lots.push({ q: q, p: p })
                units_held = units_held + q
            },
            Some(Sell(q, p)) => {
                if q > units_held {
                    rejected_count = rejected_count + 1
                } else {
                    var remaining = q
                    while remaining > 0 {
                        let lot = lots[0]
                        let sell_q = min(remaining, lot.q)
                        realized_profit = realized_profit + sell_q * (p - lot.p)
                        remaining = remaining - sell_q
                        if sell_q == lot.q {
                            lots = lots.slice(1, lots.len())
                        } else {
                            lots[0] = { q: lot.q - sell_q, p: lot.p }
                        }
                    }
                    units_held = units_held - q
                }
            },
            None => {
                rejected_count = rejected_count + 1
            }
        }
    }

    [realized_profit, units_held, rejected_count]
}

test example1: fifo_profit(["buy 10 5", "buy 5 8", "sell 12 10"]) == [54, 3, 0]
test example2: fifo_profit(["sell 1 1"]) == [0, 0, 1]
test example3: fifo_profit(["buy 3 2", "sell 3 1", "buy 0 1"]) == [-3, 0, 1]
test example4: fifo_profit([]) == [0, 0, 0]
