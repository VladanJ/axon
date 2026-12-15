module fifo_profit

type Lot { quantity: Int, price: Int }

fn fifo_profit(commands: List<Str>) -> List<Int> {
    var inventory: List<Lot> = []
    var realized_profit = 0
    var units_held = 0
    var rejected_count = 0

    for cmd in commands {
        let parts = cmd.split(" ")
        if parts.len() != 3 {
            rejected_count += 1
            continue
        }
        let verb = parts[0]
        let quantity = parts[1].parse_int().unwrap_or(0)
        let price = parts[2].parse_int().unwrap_or(0)

        if quantity <= 0 || price <= 0 {
            rejected_count += 1
            continue
        }

        if verb == "buy" {
            inventory = inventory.push(Lot(quantity: quantity, price: price))
            units_held += quantity
        } else if verb == "sell" {
            if units_held < quantity {
                rejected_count += 1
                continue
            }
            var remaining = quantity
            var i = 0
            while remaining > 0 {
                let lot = inventory[i]
                let sell_quantity = min(lot.quantity, remaining)
                realized_profit += sell_quantity * (price - lot.price)
                if lot.quantity > sell_quantity {
                    inventory[i] = Lot(quantity: lot.quantity - sell_quantity, price: lot.price)
                } else {
                    inventory = inventory.slice(0, i).cat(inventory.slice(i + 1, inventory.len()))
                }
                remaining -= sell_quantity
                units_held -= sell_quantity
            }
        }
    }

    [realized_profit, units_held, rejected_count]
}

test fifo_profit1: fifo_profit(["buy 10 5", "buy 5 8", "sell 12 10"]) == [54, 3, 0]
test fifo_profit2: fifo_profit(["sell 1 1"]) == [0, 0, 1]
test fifo_profit3: fifo_profit(["buy 3 2", "sell 3 1", "buy 0 1"]) == [-3, 0, 1]
test fifo_profit4: fifo_profit([]) == [0, 0, 0]
