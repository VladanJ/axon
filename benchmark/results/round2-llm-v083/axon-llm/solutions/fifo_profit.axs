module fifo_profit

// Parses one or more ASCII digits; returns -1 when malformed or the value is too large.
fn parse_num(s: Str) -> Int
ensures result >= -1
{
    if s.len() == 0 {
        return -1
    }
    var v = 0
    for c in s.chars() {
        if !is_digit(c) {
            return -1
        }
        v = v * 10 + (c.code() - "0".code())
        if v > 100000000000000000 {
            return -1
        }
    }
    v
}

fn fifo_profit(commands: List<Str>) -> List<Int>
ensures result.len() == 3 && result[1] >= 0 && result[2] >= 0 && result[2] <= commands.len()
{
    var qtys: List<Int> = []
    var prices: List<Int> = []
    var head = 0
    var held = 0
    var profit = 0
    var rejected = 0
    for cmd in commands {
        let parts = cmd.split(" ")
        var ok = parts.len() == 3
        var q = 0
        var p = 0
        if ok {
            q = parse_num(parts[1])
            p = parse_num(parts[2])
            ok = q > 0 && p > 0 && (parts[0] == "buy" || parts[0] == "sell")
        }
        if !ok {
            rejected = rejected + 1
        } else if parts[0] == "buy" {
            qtys = qtys.push(q)
            prices = prices.push(p)
            held = held + q
        } else if q > held {
            rejected = rejected + 1
        } else {
            var need = q
            while need > 0 && head < qtys.len() decreases need {
                let take = min(need, qtys[head])
                profit = profit + take * (p - prices[head])
                need = need - take
                held = held - take
                if take == qtys[head] {
                    qtys[head] = 0
                    head = head + 1
                } else {
                    qtys[head] = qtys[head] - take
                }
            }
        }
    }
    [profit, held, rejected]
}

test ex1: fifo_profit(["buy 10 5", "buy 5 8", "sell 12 10"]) == [54, 3, 0]
test ex2: fifo_profit(["sell 1 1"]) == [0, 0, 1]
test ex3: fifo_profit(["buy 3 2", "sell 3 1", "buy 0 1"]) == [-3, 0, 1]
test ex4: fifo_profit([]) == [0, 0, 0]
test ex5: fifo_profit(["buy 007 02", "sell 7 3", "Buy 1 1", "buy 1 1 ", "buy  1 1", "buy 1", "sell 1 0"]) == [7, 0, 5]
test ex6: fifo_profit(["buy 2 5", "sell 1 6", "sell 1 7", "sell 1 8"]) == [3, 0, 1]
