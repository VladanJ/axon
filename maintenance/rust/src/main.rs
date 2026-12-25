//! Reads commands from standard input and prints the answers. A line with only `---` starts a new, empty warehouse.

use std::io::Read;

fn main() {
    let mut text = String::new();
    std::io::stdin().read_to_string(&mut text).expect("read standard input");
    let lines: Vec<&str> = text.lines().collect();
    for (i, script) in lines.split(|l| *l == "---").enumerate() {
        if i > 0 {
            println!("---");
        }
        for line in warehouse::run(script.iter().copied()) {
            println!("{line}");
        }
    }
}
