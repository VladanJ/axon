/// The price after a discount.
fn reduced(price: Int, percent: Int) -> Int
  requires 0 <= price && price <= 1000000
  requires 0 <= percent && percent <= 100
  ensures 0 <= result && result <= price
{
  price - price * percent / 100
}

test half_price: reduced(price: 80, percent: 50) == 40
test ten_percent_off: reduced(price: 200, percent: 10) == 180
