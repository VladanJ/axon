// The first version of examples/station.axs, kept because it is wrong: it passes its tests and all its proofs, and `no_crash` still finds a collision.
// `passed` frees the platform when the front of a train has passed the signal; its end is still there.
// A small railway station, and why no two trains can meet in it.
//
//               /-- north platform --\
//   west line --                      -- east line
//               \-- south platform --/
//
// Both lines are single track and used in both directions. `ask`, `cancel`, `passed`, `arrived` and `left` are the program
// that sets signals and points. It never sees a train: it only hears from the sensors in the track.
// Everything below "The world" is there to check it: trains that obey the signals and nothing else.
module station

type Side = West | East
type Track = North | South

/// What the way between a line and the platforms is reserved for. `Enter`: a train may come onto the line from outside.
type Route = Idle | Enter | In | Out
type Line = Clear | Inbound | Outbound
/// Whom a platform belongs to: nobody, or a train that will leave to this side.
type Platform = Empty | Heading(to: Side)

/// One end of the station. `green`: the signal of the route is open, and no train has passed it yet.
type End { route: Route, green: Bool, points: Track, line: Line }
  invariant !green || route != Idle
  invariant route != Enter || line == Inbound
  invariant route != Out || line == Outbound
  invariant route != In || line == (if green { Inbound } else { Clear })

type Station { west: End, east: End, north: Platform, south: Platform }
  // a train that is let in has its platform for itself, until it stands there
  invariant west.route != In || (if west.points == North { north } else { south }) == Heading(East)
  invariant east.route != In || (if east.points == North { north } else { south }) == Heading(West)
  // a train that is let out stands at the platform to which the points lead, and has arrived there
  invariant west.route != Out || !west.green || (if west.points == North { north } else { south }) == Heading(West)
  invariant east.route != Out || !east.green || (if east.points == North { north } else { south }) == Heading(East)
  invariant west.route != In || east.route != Out || !east.green || west.points != east.points
  invariant east.route != In || west.route != Out || !west.green || west.points != east.points
  // never more trains than platforms, or they could block each other forever
  invariant claims(west, east, north, south) <= 2

type Wish = CallIn | ToPlatform(track: Track) | Depart(track: Track)

fn other(side: Side) -> Side { match side { West => East, East => West } }

/// Trains that have a platform, or will need one.
fn claims(west: End, east: End, north: Platform, south: Platform) -> Int {
  (if north == Empty { 0 } else { 1 }) + (if south == Empty { 0 } else { 1 }) + coming(west) + coming(east)
}
fn coming(e: End) -> Int { if e.line == Inbound && e.route != In { 1 } else { 0 } }

fn end_of(s: Station, side: Side) -> End { match side { West => s.west, East => s.east } }
fn at(s: Station, t: Track) -> Platform { match t { North => s.north, South => s.south } }
fn is_west(side: Side) -> Bool { match side { West => true, East => false } }
fn is_north(t: Track) -> Bool { match t { North => true, South => false } }

// ---- The program

/// Whether a wish can be granted now.
pub fn allowed(s: Station, side: Side, wish: Wish) -> Bool {
  let e = end_of(s, side)
  if e.route != Idle { false } else {
    match wish {
      CallIn => e.line == Clear && claims(s.west, s.east, s.north, s.south) < 2,
      ToPlatform(t) => e.line == Inbound && at(s, t) == Empty,
      Depart(t) => e.line == Clear && at(s, t) == Heading(side) && !(end_of(s, other(side)).route == In && end_of(s, other(side)).points == t),
    }
  }
}

/// Somebody asks for a route. It is reserved, the points are set and the signal opens; or nothing happens.
pub fn ask(s: Station, side: Side, wish: Wish) -> Station
  ensures allowed(s, side, wish) || result == s
  ensures !allowed(s, side, wish) || end_of(result, side).green
  ensures end_of(result, other(side)) == end_of(s, other(side))
{
  if !allowed(s, side, wish) { return s }
  let old = end_of(s, side)
  let e = match wish {
    CallIn => End(route: Enter, green: true, points: old.points, line: Inbound),
    ToPlatform(t) => End(route: In, green: true, points: t, line: Inbound),
    Depart(t) => End(route: Out, green: true, points: t, line: Outbound),
  }
  Station(
    west: if is_west(side) { e } else { s.west },
    east: if is_west(side) { s.east } else { e },
    north: if wish == ToPlatform(North) { Heading(other(side)) } else { s.north },
    south: if wish == ToPlatform(South) { Heading(other(side)) } else { s.south })
}

/// Takes a route back, if no train has passed its signal.
pub fn cancel(s: Station, side: Side) -> Station
  ensures !end_of(result, side).green
  ensures end_of(s, side).green || result == s
  ensures end_of(result, other(side)) == end_of(s, other(side))
{
  let old = end_of(s, side)
  if !old.green { return s }
  let e = End(route: Idle, green: false, points: old.points, line: if old.route == In { Inbound } else { Clear })
  Station(
    west: if is_west(side) { e } else { s.west },
    east: if is_west(side) { s.east } else { e },
    north: if old.route == In && is_north(old.points) { Empty } else { s.north },
    south: if old.route == In && !is_north(old.points) { Empty } else { s.south })
}

/// Sensor: a train has passed the open signal. The signal closes behind it, and the route stays reserved.
pub fn passed(s: Station, side: Side) -> Station
  requires end_of(s, side).green
  ensures !end_of(result, side).green && end_of(result, side).route == end_of(s, side).route
  ensures end_of(result, side).points == end_of(s, side).points
{
  let old = end_of(s, side)
  let e = End(route: old.route, green: false, points: old.points, line: if old.route == In { Clear } else { old.line })
  Station(
    west: if is_west(side) { e } else { s.west },
    east: if is_west(side) { s.east } else { e },
    north: if old.route == Out && is_north(old.points) { Empty } else { s.north },
    south: if old.route == Out && !is_north(old.points) { Empty } else { s.south })
}

/// Sensor: the train has cleared the route. Only now can the points move again.
pub fn arrived(s: Station, side: Side) -> Station
  requires end_of(s, side).route != Idle && !end_of(s, side).green
  ensures end_of(result, side).route == Idle
  ensures end_of(result, side).points == end_of(s, side).points
{
  let old = end_of(s, side)
  let e = End(route: Idle, green: false, points: old.points, line: old.line)
  Station(west: if is_west(side) { e } else { s.west }, east: if is_west(side) { s.east } else { e }, north: s.north, south: s.south)
}

/// Sensor: a train has left the line to the outside.
pub fn left(s: Station, side: Side) -> Station
  requires end_of(s, side).route == Idle && end_of(s, side).line == Outbound
  ensures end_of(result, side).line == Clear
{
  let e = End(route: Idle, green: false, points: end_of(s, side).points, line: Clear)
  Station(west: if is_west(side) { e } else { s.west }, east: if is_west(side) { s.east } else { e }, north: s.north, south: s.south)
}

pub fn quiet() -> Station {
  let e = End(route: Idle, green: false, points: North, line: Clear)
  Station(west: e, east: e, north: Empty, south: Empty)
}

// ---- The world: trains that obey the signals and nothing else

type Place = OnLine(side: Side) | OnPoints(side: Side) | AtPlatform(track: Track)
type Train { from: Side, place: Place }

/// `west`, `east`: trains that are still on their way to the station from that side. A train that has left is gone.
type World { station: Station, trains: List<Train>, west: Int, east: Int, derailed: Bool, steps: Int }
  invariant 0 <= west && 0 <= east && 0 <= steps && steps <= 1000

fn every_place() -> List<Place> { [OnLine(West), OnPoints(West), AtPlatform(North), AtPlatform(South), OnPoints(East), OnLine(East)] }

/// Whether the program believes that a train from this side is in this place.
fn believed(s: Station, t: Train) -> Bool {
  let e = end_of(s, t.from)
  match t.place {
    OnLine(side) => if side == t.from { e.line == Inbound && e.route != Enter } else { end_of(s, side).line == Outbound && end_of(s, side).route == Idle },
    OnPoints(side) => !end_of(s, side).green && end_of(s, side).route == (if side == t.from { In } else { Out }),
    AtPlatform(track) => at(s, track) == Heading(other(t.from)) && !(e.route == In && e.points == track),
  }
}

/// The program sees no trains. Still it is right about every place: a train is there exactly if it believes so.
fn knows(w: World) -> Bool {
  every_place().all(|p| [West, East].all(|from| w.trains.count(|t| t == Train(from: from, place: p)) == (if believed(w.station, Train(from: from, place: p)) { 1 } else { 0 })))
}

/// A train is long. While it rolls over the points, its end is still where it came from.
fn covers(s: Station, t: Train, p: Place) -> Bool {
  t.place == p || (match t.place {
    OnPoints(side) => p == (if side == t.from { OnLine(side) } else { AtPlatform(end_of(s, side).points) }),
    OnLine(_) | AtPlatform(_) => false,
  })
}

/// No two trains are in the same place, not even with their ends, and none has derailed.
fn safe(w: World) -> Bool { !w.derailed && every_place().all(|p| w.trains.count(|t| covers(w.station, t, p)) <= 1) }

/// Where a train goes next, if its signal lets it, and what the sensors tell the program. `None` for the place: it leaves.
fn drive(s: Station, t: Train) -> Option<(Station, Option<Place>)>
  requires believed(s, t)
{
  let ahead = other(t.from)
  match t.place {
    OnLine(side) => if side != t.from { Some((left(s, side), None)) }
      else if end_of(s, side).route == In && end_of(s, side).green { Some((passed(s, side), Some(OnPoints(side)))) }
      else { None },
    // the points decide where a train goes, not its driver
    OnPoints(side) => Some((arrived(s, side), Some(if side == t.from { AtPlatform(end_of(s, side).points) } else { OnLine(side) }))),
    AtPlatform(track) => if end_of(s, ahead).route == Out && end_of(s, ahead).green && end_of(s, ahead).points == track { Some((passed(s, ahead), Some(OnPoints(ahead)))) } else { None },
  }
}

/// The order of the trains means nothing, so there should be only one.
fn world(s: Station, trains: List<Train>, west: Int, east: Int, derailed: Bool, steps: Int) -> World
  requires 0 <= west && 0 <= east && 0 <= steps
{
  var sorted: List<Train> = []
  for p in every_place() { sorted = sorted + trains.filter(|t| t.place == p) }
  World(station: s, trains: sorted, west: west, east: east, derailed: derailed, steps: min(steps, 1000))
}

/// A train comes in from outside, if it may.
fn enter(w: World, side: Side) -> List<World> {
  let e = end_of(w.station, side)
  if e.route != Enter || !e.green || (if side == West { w.west } else { w.east }) == 0 { return [] }
  let s = arrived(passed(w.station, side), side)
  let trains = w.trains + [Train(from: side, place: OnLine(side))]
  [world(s, trains, if side == West { w.west - 1 } else { w.west }, if side == East { w.east - 1 } else { w.east }, w.derailed, w.steps + 1)]
}

fn a_train_moves(w: World) -> List<World> {
  var out: List<World> = enter(w, West) + enter(w, East)
  for t in w.trains {
    // a train that the program does not know of is a mistake by itself: `knows`
    if believed(w.station, t) {
      if let Some((s, to)) = drive(w.station, t) {
        let there = match to { Some(p) => [Train(from: t.from, place: p)], None => [] }
        out.push(world(s, w.trains.filter(|x| x != t) + there, w.west, w.east, w.derailed, w.steps + 1))
      }
    }
  }
  out
}

fn on_points(w: World, side: Side) -> Bool { w.trains.any(|t| t.place == OnPoints(side)) }

/// The world after the program has done something. Points that move under a train derail it.
fn after(w: World, s: Station) -> List<World> {
  if s == w.station { return [] }
  let moved = on_points(w, West) && s.west.points != w.station.west.points || on_points(w, East) && s.east.points != w.station.east.points
  [world(s, w.trains, w.west, w.east, w.derailed || moved, w.steps + 1)]
}

fn wishes() -> List<Wish> { [CallIn, ToPlatform(North), ToPlatform(South), Depart(North), Depart(South)] }

/// Anybody asks for anything, at any time.
fn somebody_asks(w: World) -> List<World>
{
  var out: List<World> = []
  for side in [West, East] { for wish in wishes() { out = out + after(w, ask(w.station, side, wish)) } }
  out
}

fn somebody_cancels(w: World) -> List<World>
{ after(w, cancel(w.station, West)) + after(w, cancel(w.station, East)) }

/// A dispatcher who only calls trains that exist, and never takes a route back.
fn dispatcher(w: World) -> List<World>
{
  var out: List<World> = []
  for side in [West, East] {
    for wish in wishes() { if wish != CallIn || (if side == West { w.west } else { w.east }) > 0 { out = out + after(w, ask(w.station, side, wish)) } }
  }
  out
}

/// There is always another train on its way, and nobody counts the steps: so this world has an end, however long it runs.
fn endless(ws: List<World>) -> List<World> { ws.map(|w| World(station: w.station, trains: w.trains, west: 1, east: 1, derailed: w.derailed, steps: 0)) }

fn begin(west: Int, east: Int) -> World
  requires 0 <= west && 0 <= east
{ World(station: quiet(), trains: [], west: west, east: east, derailed: false, steps: 0) }

/// Any number of trains, for any length of time; anybody asks for anything and takes it back, in every order.
model no_crash {
  init [begin(1, 1)]
  next |w| endless(a_train_moves(w))
  next |w| endless(somebody_asks(w))
  next |w| endless(somebody_cancels(w))
  always safe
  always knows
  reaches |w| w.trains.len() == 3
}

/// Six trains, and whatever the dispatcher does first, all get through: each needs nine steps, and after 54 nothing is left to do.
model no_jam {
  init [begin(3, 3)]
  next a_train_moves
  next dispatcher
  always safe
  always |w| w.steps <= 54
  ends |w| w.steps == 54 && w.trains.len() == 0
}

// ---- What a programmer would test

fn go(s: Station, side: Side, wish: Wish) -> Station
  requires allowed(s, side, wish)
{ arrived(passed(ask(s, side, wish), side), side) }

test a_train_passes_through: left(go(go(go(quiet(), West, CallIn), West, ToPlatform(North)), East, Depart(North)), East) == Station(west: quiet().west, east: quiet().east, north: Empty, south: Empty)
test two_trains_pass_each_other: go(go(go(go(quiet(), West, CallIn), East, CallIn), West, ToPlatform(North)), East, ToPlatform(South)).south == Heading(West)
test a_taken_platform_is_refused: !allowed(go(go(go(quiet(), West, CallIn), West, ToPlatform(North)), West, CallIn), West, ToPlatform(North))
test a_route_can_be_taken_back: cancel(ask(quiet(), West, CallIn), West) == quiet()
test a_departure_does_not_wait_for_the_other_platform: allowed(ask(go(go(go(quiet(), East, CallIn), East, ToPlatform(South)), East, CallIn), East, ToPlatform(North)), West, Depart(South))
