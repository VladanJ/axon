fn fifo_profit(commands: List<Str>) -> List<Int> {
    var inventory: List<(Int, Int)> = []
    var realized_profit: Int = 0
    var rejected_count: Int = 0

    for cmd in commands {
        let parts = cmd.split(" ")
        if parts.len() != 3 {
            rejected_count = rejected_count + 1
            continue
        }

        let verb = parts[0]
        let q_str = parts[1]
        let p_str = parts[2]

        if !q_str.is_digit() || !p_str.is_digit() {
            rejected_count = rejected_count + 1
            continue
        }

        let q = q_str.parse_int().unwrap_or(0)
        let p = p_str.parse_int().unwrap_or(0)

        if q <= 0 || p <= 0 {
            rejected_count = rejected_count + 1
            continue
        }

        if verb == "buy" {
            inventory = inventory.push((q, p))
        } else if verb == "sell" {
            var remaining_q = q
            var i = 0

            while remaining_q > 0 && i < inventory.len() {
                let (lot_q, lot_p) = inventory[i]
                let sell_q = min(remaining_q, lot_q)

                realized_profit = realized_profit + sell_q * (p - lot_p)
                remaining_q = remaining_q - sell_q

                if sell_q == lot_q {
                    inventory = inventory.slice(i + 1, inventory.len())
                } else {
                    inventory[i] = (lot_q - sell_q, lot_p)
                }
            }

            if remaining_q > 0 {
                rejected_count = rejected_count + 1
            }
        } else {
            rejected_count = rejected_count + 1
        }
    }

    let units_held = inventory.fold(0, |acc, (q, _)| acc + q)
    return [realized_profit, units_held, rejected_count]
}
