//! Finding things by their key.

use crate::model::{Coupon, Customer, Order, Product, State, Status, Tier};

impl State {
    pub fn product(&self, sku: &str) -> Option<&Product> {
        self.products.iter().find(|p| p.sku == sku)
    }

    pub fn customer(&self, id: &str) -> Option<&Customer> {
        self.customers.iter().find(|c| c.id == id)
    }

    pub fn coupon(&self, code: &str) -> Option<&Coupon> {
        self.coupons.iter().find(|c| c.code == code)
    }

    pub fn order(&self, id: &str) -> Option<&Order> {
        self.orders.iter().find(|o| o.id == id)
    }

    /// The position of an order that is in one of `states`, or why there is none.
    pub fn order_in(&self, id: &str, states: &[Status]) -> Result<usize, String> {
        let i = self.orders.iter().position(|o| o.id == id).ok_or(format!("unknown order {id}"))?;
        let status = self.orders[i].status;
        if states.contains(&status) {
            Ok(i)
        } else {
            Err(format!("order {id} is {}", status.name()))
        }
    }

    pub fn tier_of(&self, id: &str) -> Tier {
        self.customer(id).map_or(Tier::Basic, |c| c.tier)
    }
}
