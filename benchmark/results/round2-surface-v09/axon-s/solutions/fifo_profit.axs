fn parse_pos(s: Str) -> Int {
    if s.len() == 0 || !s.is_digit() { return 0 }
    s.parse_int().unwrap_or(0)
}

fn fifo_profit(commands: List<Str>) -> List<Int>
    ensures result.len() == 3 && result[1] >= 0 && result[2] >= 0 && result[2] <= commands.len()
{
    var qty: List<Int> = []
    var price: List<Int> = []
    var head = 0
    var held = 0
    var profit = 0
    var rejected = 0
    for cmd in commands {
        let parts = cmd.split(" ")
        var ok = parts.len() == 3
        if ok { ok = parts[0] == "buy" || parts[0] == "sell" }
        var q = 0
        var p = 0
        if ok {
            q = parse_pos(parts[1])
            p = parse_pos(parts[2])
            ok = q > 0 && p > 0
        }
        if ok && parts[0] == "sell" && q > held { ok = false }
        if !ok {
            rejected += 1
        } else if parts[0] == "buy" {
            qty.push(q)
            price.push(p)
            held += q
        } else {
            var need = q
            while need > 0 && head < qty.len() {
                let take = min(need, qty[head])
                profit += take * (p - price[head])
                qty[head] = qty[head] - take
                need -= take
                if qty[head] == 0 { head += 1 }
            }
            held -= q
        }
    }
    [profit, held, rejected]
}

test e1: fifo_profit(["buy 10 5", "buy 5 8", "sell 12 10"]) == [54, 3, 0]
test e2: fifo_profit(["sell 1 1"]) == [0, 0, 1]
test e3: fifo_profit(["buy 3 2", "sell 3 1", "buy 0 1"]) == [-3, 0, 1]
test e4: fifo_profit([]) == [0, 0, 0]
test e5: fifo_profit(["buy  3 2", "buy 3 2 ", "Buy 3 2", "buy 3", "buy -3 2", "buy +3 2", "buy 3 0", "buy 003 02"]) == [0, 3, 7]
test e6: fifo_profit(["buy 2 5", "buy 2 7", "sell 3 6", "sell 2 1", "sell 1 10"]) == [4, 0, 1]
