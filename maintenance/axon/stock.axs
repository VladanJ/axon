// Stock levels: one bin per product and location, with units on hand and units reserved for placed orders.
module stock

import model

// What holds between any two commands: nothing is reserved that is not there.
pub fn sane(bins: List<model.Bin>) -> Bool {
    bins.all(|b| b.reserved >= 0 && b.reserved <= b.on_hand && b.on_hand <= 1000000000000)
}

fn sane_picks(picks: List<model.Pick>) -> Bool { picks.all(|p| p.qty > 0 && p.qty <= 1000000000) }

pub fn on_hand(bins: List<model.Bin>, sku: Str) -> Int {
    bins.filter(|b| b.sku == sku).map(|b| b.on_hand).sum()
}

pub fn reserved(bins: List<model.Bin>, sku: Str) -> Int {
    bins.filter(|b| b.sku == sku).map(|b| b.reserved).sum()
}

pub fn available(bins: List<model.Bin>, sku: Str) -> Int
requires sane(bins)
ensures result >= 0
{ on_hand(bins, sku) - reserved(bins, sku) }

pub fn find_bin(bins: List<model.Bin>, sku: Str, location: Str) -> Option<Int> {
    bins.position(|b| b.sku == sku && b.location == location)
}

// Change a bin's numbers; the bin is created when it does not exist.
pub fn adjust(bins: List<model.Bin>, sku: Str, location: Str, hand: Int, held: Int) -> List<model.Bin> {
    match find_bin(bins, sku: sku, location: location) {
        Some(i) => {
            let b = bins[i]
            bins.set(i, model.Bin(sku: sku, location: location, on_hand: b.on_hand + hand, reserved: b.reserved + held))
        },
        None => bins + [model.Bin(sku: sku, location: location, on_hand: hand, reserved: held)]
    }
}

// Units that can still be reserved at one location.
pub fn free_at(bins: List<model.Bin>, sku: Str, location: Str) -> Int
requires sane(bins)
ensures result >= 0
{
    match find_bin(bins, sku: sku, location: location) {
        Some(i) => bins[i].on_hand - bins[i].reserved,
        None => 0
    }
}

// Where `qty` units come from: the locations in the order in which they were created.
pub fn allocate(bins: List<model.Bin>, locations: List<Str>, sku: Str, qty: Int) -> List<model.Pick>
requires sane(bins) && qty > 0
ensures sane_picks(result) || qty > 1000000000
ensures result.map(|p| p.qty).sum() <= qty
{
    var picks: List<model.Pick> = []
    var missing = qty
    for l in locations {
        let take = min(free_at(bins, sku: sku, location: l), missing)
        if take > 0 {
            picks.push(model.Pick(sku: sku, location: l, qty: take))
            missing = missing - take
        }
    }
    picks
}

pub fn reserve(bins: List<model.Bin>, picks: List<model.Pick>) -> List<model.Bin>
requires sane(bins) && sane_picks(picks)
{
    var all = bins
    for p in picks { all = adjust(all, sku: p.sku, location: p.location, hand: 0, held: p.qty) }
    all
}

pub fn release(bins: List<model.Bin>, picks: List<model.Pick>) -> List<model.Bin>
requires sane(bins) && sane_picks(picks)
{
    var all = bins
    for p in picks { all = adjust(all, sku: p.sku, location: p.location, hand: 0, held: 0 - p.qty) }
    all
}

// The picked units leave the building.
pub fn dispatch(bins: List<model.Bin>, picks: List<model.Pick>) -> List<model.Bin>
requires sane(bins) && sane_picks(picks)
{
    var all = bins
    for p in picks { all = adjust(all, sku: p.sku, location: p.location, hand: 0 - p.qty, held: 0 - p.qty) }
    all
}

fn two_bins() -> List<model.Bin> {
    [model.Bin(sku: "A", location: "n", on_hand: 5, reserved: 2), model.Bin(sku: "A", location: "s", on_hand: 9, reserved: 0)]
}

test available_a: available(two_bins(), "A") == 12
test allocate_splits: allocate(two_bins(), locations: ["n", "s"], sku: "A", qty: 7).map(|p| p.qty) == [3, 4]
test reserve_release: release(reserve(two_bins(), allocate(two_bins(), ["n", "s"], "A", 7)), allocate(two_bins(), ["n", "s"], "A", 7)) == two_bins()
test dispatch_leaves: on_hand(dispatch(two_bins(), [model.Pick(sku: "A", location: "n", qty: 2)]), "A") == 12
