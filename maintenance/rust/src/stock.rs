//! Stock levels: one bin per product and location, with units on hand and units reserved for placed orders.

use crate::model::{Bin, Pick};

pub fn on_hand(bins: &[Bin], sku: &str) -> i64 {
    bins.iter().filter(|b| b.sku == sku).map(|b| b.on_hand).sum()
}

pub fn reserved(bins: &[Bin], sku: &str) -> i64 {
    bins.iter().filter(|b| b.sku == sku).map(|b| b.reserved).sum()
}

pub fn available(bins: &[Bin], sku: &str) -> i64 {
    on_hand(bins, sku) - reserved(bins, sku)
}

pub fn find_bin<'a>(bins: &'a [Bin], sku: &str, location: &str) -> Option<&'a Bin> {
    bins.iter().find(|b| b.sku == sku && b.location == location)
}

/// Change a bin's numbers; the bin is created when it does not exist.
pub fn adjust(bins: &mut Vec<Bin>, sku: &str, location: &str, hand: i64, held: i64) {
    match bins.iter_mut().find(|b| b.sku == sku && b.location == location) {
        Some(b) => {
            b.on_hand += hand;
            b.reserved += held;
            debug_assert!(0 <= b.reserved && b.reserved <= b.on_hand);
        }
        None => bins.push(Bin { sku: sku.into(), location: location.into(), on_hand: hand, reserved: held }),
    }
}

/// Units that can still be reserved at one location.
pub fn free_at(bins: &[Bin], sku: &str, location: &str) -> i64 {
    find_bin(bins, sku, location).map_or(0, |b| b.on_hand - b.reserved)
}

/// Where `qty` units come from: the locations in the order in which they were created.
pub fn allocate(bins: &[Bin], locations: &[String], sku: &str, qty: i64) -> Vec<Pick> {
    let mut picks = Vec::new();
    let mut missing = qty;
    for location in locations {
        let take = free_at(bins, sku, location).min(missing);
        if take > 0 {
            picks.push(Pick { sku: sku.into(), location: location.clone(), qty: take });
            missing -= take;
        }
    }
    picks
}

pub fn reserve(bins: &mut Vec<Bin>, picks: &[Pick]) {
    for p in picks {
        adjust(bins, &p.sku, &p.location, 0, p.qty);
    }
}

pub fn release(bins: &mut Vec<Bin>, picks: &[Pick]) {
    for p in picks {
        adjust(bins, &p.sku, &p.location, 0, -p.qty);
    }
}

/// The picked units leave the building.
pub fn dispatch(bins: &mut Vec<Bin>, picks: &[Pick]) {
    for p in picks {
        adjust(bins, &p.sku, &p.location, -p.qty, -p.qty);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn two_bins() -> Vec<Bin> {
        vec![
            Bin { sku: "A".into(), location: "n".into(), on_hand: 5, reserved: 2 },
            Bin { sku: "A".into(), location: "s".into(), on_hand: 9, reserved: 0 },
        ]
    }

    #[test]
    fn allocates_and_releases() {
        let mut bins = two_bins();
        assert_eq!(available(&bins, "A"), 12);
        let picks = allocate(&bins, &["n".into(), "s".into()], "A", 7);
        assert_eq!(picks.iter().map(|p| p.qty).collect::<Vec<_>>(), [3, 4]);
        reserve(&mut bins, &picks);
        assert_eq!(available(&bins, "A"), 5);
        release(&mut bins, &picks);
        assert_eq!(bins, two_bins());
    }

    #[test]
    fn dispatch_leaves() {
        let mut bins = two_bins();
        dispatch(&mut bins, &[Pick { sku: "A".into(), location: "n".into(), qty: 2 }]);
        assert_eq!(on_hand(&bins, "A"), 12);
    }
}
