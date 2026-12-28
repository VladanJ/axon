// Models (v0.112): every order in which things can happen, for a small number of things.
// A customer pays over a network that can lose any message, and sends the request again if no answer comes.
// `handle` is the function that the server really runs: the model calls it, it is not a copy.
module models

type Server { seen: List<Int>, charged: Int }
  invariant 0 <= charged

/// Charges a payment once, however often its request arrives.
fn handle(s: Server, id: Int, amount: Int) -> Server
  requires 0 < amount && amount <= 1000 && s.charged <= 1000000
  ensures !s.seen.contains(id) || result == s
  ensures s.seen.contains(id) || result.charged == s.charged + amount
{
  if s.seen.contains(id) { return s }
  Server(seen: s.seen.push(id), charged: s.charged + amount)
}

type World {
  server: Server,
  tries: Int,        // requests sent so far
  request: Bool,     // a request is on its way
  answer: Bool,      // an answer is on its way
  paid: Bool,        // the customer has seen an answer
}

fn start() -> World {
  World(server: Server(seen: [], charged: 0), tries: 0, request: false, answer: false, paid: false)
}

fn send(w: World) -> List<World> {
  if w.paid || w.request || w.tries >= 3 { return [] }
  [World(server: w.server, tries: w.tries + 1, request: true, answer: w.answer, paid: false)]
}

fn arrive(w: World) -> List<World>
  requires w.server.charged <= 1000000
{
  if !w.request { return [] }
  [World(server: handle(w.server, 7, 50), tries: w.tries, request: false, answer: true, paid: w.paid)]
}

fn confirm(w: World) -> List<World> {
  if !w.answer { return [] }
  [World(server: w.server, tries: w.tries, request: w.request, answer: false, paid: true)]
}

/// The network loses the request or the answer.
fn lose(w: World) -> List<World> {
  var out: List<World> = []
  if w.request { out.push(World(server: w.server, tries: w.tries, request: false, answer: w.answer, paid: w.paid)) }
  if w.answer { out.push(World(server: w.server, tries: w.tries, request: w.request, answer: false, paid: w.paid)) }
  out
}

fn charged_once(w: World) -> Bool { w.server.charged <= 50 }
fn paid_means_charged(w: World) -> Bool { !w.paid || w.server.charged == 50 }

model payment {
  init [start()]
  next send
  next arrive
  next confirm
  next lose
  always charged_once
  always paid_means_charged
  reaches |w| w.paid && w.tries == 3
  ends |w| w.paid || w.tries == 3
}

test second_request_is_free: handle(handle(Server(seen: [], charged: 0), 7, 50), 7, 50).charged == 50
