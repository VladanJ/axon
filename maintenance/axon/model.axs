// The data of the warehouse. Values are immutable: a command returns a new State.
// Money is an Int number of cents everywhere; `money` converts at the edges.
module model

type Category = Standard | Reduced | Exempt
type Tier = Basic | Silver | Gold
type Status = Draft | Placed | Shipped | Cancelled

type Product { sku: Str, price: Int, category: Category, name: Str }
type Bin { sku: Str, location: Str, on_hand: Int, reserved: Int }
type Customer { id: Str, tier: Tier, name: Str }
type Coupon { code: Str, percent: Int, minimum: Int }

// `price` is the unit price that holds once the order is placed; a draft follows the catalogue.
type Line { sku: Str, qty: Int, price: Int }
type Pick { sku: Str, location: Str, qty: Int }
type Return { sku: Str, qty: Int }
type Order {
    id: Str, customer: Str, status: Status, lines: List<Line>, coupon: Option<Str>,
    picks: List<Pick>, returns: List<Return>
}

type State {
    products: List<Product>, locations: List<Str>, bins: List<Bin>, customers: List<Customer>,
    coupons: List<Coupon>, orders: List<Order>
}

// The result of a command: the next state with the lines to print, or a refusal that changes nothing.
type Outcome = Done(state: State, out: List<Str>) | Refused(why: Str)

pub fn empty() -> State {
    State(products: [], locations: [], bins: [], customers: [], coupons: [], orders: [])
}

pub fn with_products(s: State, products: List<Product>) -> State {
    State(products: products, locations: s.locations, bins: s.bins, customers: s.customers, coupons: s.coupons, orders: s.orders)
}

pub fn with_locations(s: State, locations: List<Str>) -> State {
    State(products: s.products, locations: locations, bins: s.bins, customers: s.customers, coupons: s.coupons, orders: s.orders)
}

pub fn with_bins(s: State, bins: List<Bin>) -> State {
    State(products: s.products, locations: s.locations, bins: bins, customers: s.customers, coupons: s.coupons, orders: s.orders)
}

pub fn with_customers(s: State, customers: List<Customer>) -> State {
    State(products: s.products, locations: s.locations, bins: s.bins, customers: customers, coupons: s.coupons, orders: s.orders)
}

pub fn with_coupons(s: State, coupons: List<Coupon>) -> State {
    State(products: s.products, locations: s.locations, bins: s.bins, customers: s.customers, coupons: coupons, orders: s.orders)
}

pub fn with_orders(s: State, orders: List<Order>) -> State {
    State(products: s.products, locations: s.locations, bins: s.bins, customers: s.customers, coupons: s.coupons, orders: orders)
}

pub fn status_name(s: Status) -> Str {
    match s { Draft => "draft", Placed => "placed", Shipped => "shipped", Cancelled => "cancelled" }
}

pub fn tier_name(t: Tier) -> Str {
    match t { Basic => "basic", Silver => "silver", Gold => "gold" }
}

pub fn parse_tier(s: Str) -> Option<Tier> {
    if s == "basic" { Some(Basic) } else if s == "silver" { Some(Silver) } else if s == "gold" { Some(Gold) } else { None }
}

pub fn parse_category(s: Str) -> Option<Category> {
    if s == "standard" { Some(Standard) } else if s == "reduced" { Some(Reduced) } else if s == "exempt" { Some(Exempt) } else { None }
}

test tier_names: [Basic, Silver, Gold].all(|t| parse_tier(tier_name(t)) == Some(t))
test no_such_category: parse_category("Standard") == None
