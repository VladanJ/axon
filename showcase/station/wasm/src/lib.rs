//! The program of examples/station.axs for the page: Axon writes the crate `station`, and this only passes numbers in and out.
//! It is built with contracts and type invariants on, so a station that breaks a rule cannot even exist in the browser.
use station::*;
use std::cell::RefCell;

thread_local!(static NOW: RefCell<Station> = RefCell::new(quiet()));

fn side(n: u32) -> Side { if n == 0 { Side::West } else { Side::East } }
fn track(n: u32) -> Track { if n == 0 { Track::North } else { Track::South } }
/// 0: call a train in, 1 and 2: to the north or south platform, 3 and 4: depart from there
fn wish(n: u32) -> Wish { match n { 0 => Wish::CallIn, 1 | 2 => Wish::ToPlatform(track(n - 1).into()), _ => Wish::Depart(track(n - 3).into()) } }
fn now() -> Station { NOW.with(|s| s.borrow().clone()) }
fn set(s: Station) -> u32 { NOW.with(|x| *x.borrow_mut() = s); state() }

/// For each end 6 bits: route, green, points, line; then 2 bits for each platform.
#[no_mangle]
pub extern "C" fn state() -> u32 {
    let s = now();
    let end = |x: Side| { let End::End(route, green, points, line) = end_of(s.clone(), x);
        let r = match *route { Route::Idle => 0, Route::Enter => 1, Route::In => 2, Route::Out => 3 };
        let l = match *line { Line::Clear => 0, Line::Inbound => 1, Line::Outbound => 2 };
        r | (green as u32) << 2 | (matches!(*points, Track::South) as u32) << 3 | l << 4 };
    let platform = |t: Track| match at(s.clone(), t) { Platform::Empty => 0, Platform::Heading(to) => if matches!(*to, Side::West) { 1 } else { 2 } };
    end(Side::West) | end(Side::East) << 6 | platform(Track::North) << 12 | platform(Track::South) << 14
}
#[no_mangle]
pub extern "C" fn reset() -> u32 { set(quiet()) }
#[no_mangle]
pub extern "C" fn may(s: u32, w: u32) -> u32 { allowed(now(), side(s), wish(w)) as u32 }
#[no_mangle]
pub extern "C" fn request(s: u32, w: u32) -> u32 { set(ask(now(), side(s), wish(w))) }
#[no_mangle]
pub extern "C" fn take_back(s: u32) -> u32 { set(cancel(now(), side(s))) }
#[no_mangle]
pub extern "C" fn train_passed(s: u32) -> u32 { set(passed(now(), side(s))) }
#[no_mangle]
pub extern "C" fn train_arrived(s: u32) -> u32 { set(arrived(now(), side(s))) }
#[no_mangle]
pub extern "C" fn train_left(s: u32) -> u32 { set(left(now(), side(s))) }
