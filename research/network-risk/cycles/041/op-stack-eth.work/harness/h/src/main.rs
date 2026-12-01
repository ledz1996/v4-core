// Runs the ruint calls of the revm-interpreter handlers (instructions/arithmetic.rs, bitwise.rs, i256.rs, identical in
// revm-interpreter 42.0.0, 43.0.1 and 43.0.2) on operands read from stdin. One line per case: OP a b c (hex). Prints the result word.
use ruint::aliases::U256;
use std::io::{self, BufRead, Write};
#[allow(dead_code, unused_imports, clippy::all)]
mod i256 { mod primitives { pub use ruint::aliases::U256; } include!(concat!(env!("I256_RS"))); }
use i256::{i256_cmp, i256_div, i256_mod};
use core::cmp::Ordering;
fn p(s: &str) -> U256 { U256::from_str_radix(s.trim_start_matches("0x"), 16).unwrap() }
fn main() {
    let stdin = io::stdin(); let out = io::stdout(); let mut out = io::BufWriter::new(out.lock());
    for line in stdin.lock().lines() {
        let line = line.unwrap(); let f: Vec<&str> = line.split_whitespace().collect();
        if f.is_empty() { continue; }
        let a = p(f[1]); let b = if f.len() > 2 { p(f[2]) } else { U256::ZERO }; let c = if f.len() > 3 { p(f[3]) } else { U256::ZERO };
        let r: U256 = match f[0] {
            "ADD" => a.wrapping_add(b), "MUL" => a.wrapping_mul(b), "SUB" => a.wrapping_sub(b),
            "DIV" => if !b.is_zero() { a.wrapping_div(b) } else { b },
            "MOD" => if !b.is_zero() { a.wrapping_rem(b) } else { b },
            "SDIV" => i256_div(a, b), "SMOD" => i256_mod(a, b),
            "ADDMOD" => a.add_mod(b, c), "MULMOD" => a.mul_mod(b, c), "EXP" => a.pow(b),
            "SIGNEXTEND" => { let ext = a; let mut x = b; if ext < U256::from(31) { let ext = ext.as_limbs()[0]; let bit_index = (8 * ext + 7) as usize; let bit = x.bit(bit_index);
                let mask = (U256::from(1) << bit_index) - U256::from(1); x = if bit { x | !mask } else { x & mask }; } x }
            "LT" => U256::from(a < b), "GT" => U256::from(a > b), "EQ" => U256::from(a == b), "ISZERO" => U256::from(a.is_zero()),
            "SLT" => U256::from(i256_cmp(&a, &b) == Ordering::Less), "SGT" => U256::from(i256_cmp(&a, &b) == Ordering::Greater),
            "BYTE" => { let o1 = usize::try_from(a).unwrap_or(usize::MAX); if o1 < 32 { U256::from(b.byte(31 - o1)) } else { U256::ZERO } }
            "SHL" => { let s = usize::try_from(a).unwrap_or(usize::MAX); if s < 256 { b << s } else { U256::ZERO } }
            "SHR" => { let s = usize::try_from(a).unwrap_or(usize::MAX); if s < 256 { b >> s } else { U256::ZERO } }
            "SAR" => { let s = usize::try_from(a).unwrap_or(usize::MAX); if s < 256 { b.arithmetic_shr(s) } else if b.bit(255) { U256::MAX } else { U256::ZERO } }
            _ => panic!("op"),
        };
        writeln!(out, "{:064x}", r).unwrap();
    }
}
