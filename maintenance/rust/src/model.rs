//! The data of the warehouse. Money is an i64 number of cents everywhere; `money` converts at the edges.

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Category {
    Standard,
    Reduced,
    Exempt,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Tier {
    Basic,
    Silver,
    Gold,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Status {
    Draft,
    Placed,
    Shipped,
    Cancelled,
}

#[derive(Debug, Clone)]
pub struct Product {
    pub sku: String,
    pub price: i64,
    pub category: Category,
    pub name: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Bin {
    pub sku: String,
    pub location: String,
    pub on_hand: i64,
    pub reserved: i64,
}

#[derive(Debug, Clone)]
pub struct Customer {
    pub id: String,
    pub tier: Tier,
    pub name: String,
}

#[derive(Debug, Clone)]
pub struct Coupon {
    pub code: String,
    pub percent: i64,
    pub minimum: i64,
}

/// `price` is the unit price that holds once the order is placed; a draft follows the catalogue.
#[derive(Debug, Clone)]
pub struct Line {
    pub sku: String,
    pub qty: i64,
    pub price: i64,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Pick {
    pub sku: String,
    pub location: String,
    pub qty: i64,
}

#[derive(Debug, Clone)]
pub struct Return {
    pub sku: String,
    pub qty: i64,
}

#[derive(Debug, Clone)]
pub struct Order {
    pub id: String,
    pub customer: String,
    pub status: Status,
    pub lines: Vec<Line>,
    pub coupon: Option<String>,
    pub picks: Vec<Pick>,
    pub returns: Vec<Return>,
}

#[derive(Debug, Default)]
pub struct State {
    pub products: Vec<Product>,
    pub locations: Vec<String>,
    pub bins: Vec<Bin>,
    pub customers: Vec<Customer>,
    pub coupons: Vec<Coupon>,
    pub orders: Vec<Order>,
}

/// The lines to print, or why the command was refused. A refused command must change nothing.
pub type Outcome = Result<Vec<String>, String>;

impl Status {
    pub fn name(self) -> &'static str {
        match self {
            Status::Draft => "draft",
            Status::Placed => "placed",
            Status::Shipped => "shipped",
            Status::Cancelled => "cancelled",
        }
    }
}

impl Tier {
    pub fn name(self) -> &'static str {
        match self {
            Tier::Basic => "basic",
            Tier::Silver => "silver",
            Tier::Gold => "gold",
        }
    }

    pub fn parse(s: &str) -> Option<Tier> {
        match s {
            "basic" => Some(Tier::Basic),
            "silver" => Some(Tier::Silver),
            "gold" => Some(Tier::Gold),
            _ => None,
        }
    }
}

impl Category {
    pub fn parse(s: &str) -> Option<Category> {
        match s {
            "standard" => Some(Category::Standard),
            "reduced" => Some(Category::Reduced),
            "exempt" => Some(Category::Exempt),
            _ => None,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tier_names() {
        for t in [Tier::Basic, Tier::Silver, Tier::Gold] {
            assert_eq!(Tier::parse(t.name()), Some(t));
        }
    }

    #[test]
    fn no_such_category() {
        assert_eq!(Category::parse("Standard"), None);
    }
}
