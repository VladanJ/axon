module solutions

type Lot { quantity: Int, price: Int }

fn fifo_profit(commands: List<Str>) -> List<Int>
    ensures result.len() == 3
{
    var lots: List<Lot> = []
    var realized_profit = 0
    var rejected_count = 0
    for command in commands {
        let parts = command.split(" ")
        if parts.len() != 3 || (parts[0] != "buy" && parts[0] != "sell") {
            continue
        }
        let quantity = match parts[1].parse_int() {
            Some(q) => q,
            None => continue,
        }
        let price = match parts[2].parse_int() {
            Some(p) => p,
            None => continue,
        }
        if quantity <= 0 || price <= 0 {
            continue
        }
        if parts[0] == "buy" {
            lots.push(Lot(quantity: quantity, price: price))
        } else {
            var remaining_quantity = quantity
            while remaining_quantity > 0 && lots.len() > 0 {
                let lot = lots[0]
                lots = lots.slice(1, lots.len())
                if lot.quantity <= remaining_quantity {
                    realized_profit += (price - lot.price) * lot.quantity
                    remaining_quantity -= lot.quantity
                } else {
                    realized_profit += (price - lot.price) * remaining_quantity
                    lots = cons(Lot(quantity: lot.quantity - remaining_quantity, price: lot.price), lots)
                    remaining_quantity = 0
                }
            }
            if remaining_quantity > 0 {
                rejected_count += 1
            }
        }
    }
    [realized_profit, lots.fold(0, |acc, lot| acc + lot.quantity), rejected_count]
}

test fifo_profit1: fifo_profit(["buy 10 5", "buy 5 8", "sell 12 10"]) == [54, 3, 0]
test fifo_profit2: fifo_profit(["sell 1 1"]) == [0, 0, 1]
test fifo_profit3: fifo_profit(["buy 3 2", "sell 3 1", "buy 0 1"]) == [-3, 0, 1]
test fifo_profit4: fifo_profit([]) == [0, 0, 0]
