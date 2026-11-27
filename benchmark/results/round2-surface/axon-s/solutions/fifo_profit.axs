fn parse_pos(s: Str) -> Int {
    if !s.is_digit() { return 0 }
    var i = 0
    while i < s.len() && s[i] == "0" { i += 1 }
    if i == s.len() { return 0 }
    s.slice(i, s.len()).parse_int().unwrap_or(0)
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
    for c in commands {
        let parts = c.split(" ")
        var ok = parts.len() == 3
        var q = 0
        var p = 0
        if ok {
            q = parse_pos(parts[1])
            p = parse_pos(parts[2])
            ok = q > 0 && p > 0 && (parts[0] == "buy" || parts[0] == "sell")
        }
        if !ok {
            rejected += 1
        } else if parts[0] == "buy" {
            qty.push(q)
            price.push(p)
            held += q
        } else if q > held {
            rejected += 1
        } else {
            var remaining = q
            while remaining > 0 && head < qty.len() {
                let used = min(remaining, qty[head])
                profit += used * (p - price[head])
                remaining -= used
                qty[head] = qty[head] - used
                if qty[head] == 0 { head += 1 }
            }
            held -= q
        }
    }
    [profit, held, rejected]
}

test t1: fifo_profit(["buy 10 5", "buy 5 8", "sell 12 10"]) == [54, 3, 0]
test t2: fifo_profit(["sell 1 1"]) == [0, 0, 1]
test t3: fifo_profit(["buy 3 2", "sell 3 1", "buy 0 1"]) == [-3, 0, 1]
test t4: fifo_profit([]) == [0, 0, 0]
test t5: fifo_profit(["buy 007 02", "buy  1 1", "buy 1 1 ", "Buy 1 1", "buy -1 1", "buy 1", "sell 8 1", "sell 7 3"]) == [7, 0, 6]
test t6: fifo_profit(["buy 2 1", "buy 2 3", "sell 1 5", "sell 2 5", "sell 1 5", "buy 1 +1", "buy 1 1a"]) == [12, 0, 2]
