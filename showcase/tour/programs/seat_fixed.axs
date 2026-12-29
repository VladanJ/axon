/// One seat is left. Ann and Ben both want it.
type Buyer = Looking | SawFreeSeat | HasTicket | WentAway

type Shop { free: Bool, ann: Buyer, ben: Buyer }

/// A buyer looks first, and buys in a second step.
fn step(free: Bool, b: Buyer) -> (Bool, Buyer) {
  match b {
    Looking => if free { (free, SawFreeSeat) } else { (free, WentAway) },
    SawFreeSeat => if free { (false, HasTicket) } else { (free, WentAway) },
    HasTicket | WentAway => (free, b),
  }
}

fn ann(s: Shop) -> List<Shop> {
  let (free, b) = step(s.free, s.ann)
  [Shop(free: free, ann: b, ben: s.ben)]
}

fn ben(s: Shop) -> List<Shop> {
  let (free, b) = step(s.free, s.ben)
  [Shop(free: free, ann: s.ann, ben: b)]
}

model last_seat {
  init [Shop(free: true, ann: Looking, ben: Looking)]
  next ann
  next ben
  always |s| !(s.ann == HasTicket && s.ben == HasTicket)
}

test ann_buys: step(true, SawFreeSeat) == (false, HasTicket)
