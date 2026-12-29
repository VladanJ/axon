type Concert { seats: Int, free: Int }
  invariant 0 <= free && free <= seats

fn book(c: Concert, n: Int) -> Concert
  requires 0 < n
{
  if n > c.free { return c }
  Concert(seats: c.seats, free: c.free - n)
}

fn give_back(c: Concert, n: Int) -> Concert
  requires 0 < n
{
  if n > c.seats - c.free { return c }
  Concert(seats: c.seats, free: c.free + n)
}

test book_and_give_back: give_back(book(Concert(seats: 100, free: 40), 2), 2).free == 40
