// Verifier harness: calls each ruint version's public API the way revm-interpreter 43.0.1
// glues it (shift guard at 256, signed compare by sign then unsigned cmp). Reads vector
// lines on stdin, prints "<r18> <r19> <r20>" hex words per line.
use std::io::{BufRead, Write};
use std::cmp::Ordering;

macro_rules! evalver {
    ($name:ident, $cr:ident) => {
        fn $name(op: &str, a: &str, b: &str, c: &str) -> String {
            type U = $cr::Uint<256, 4>;
            let p = |s: &str| U::from_str_radix(s, 16).unwrap();
            let (a, b, c) = (p(a), p(b), p(c));
            let one = U::from(1u64); let zero = U::ZERO;
            let sign = |x: &U| -> i8 { if x.bit(255) { -1 } else if x == &zero { 0 } else { 1 } };
            let scmp = |x: &U, y: &U| -> Ordering { match sign(x).cmp(&sign(y)) { Ordering::Equal => x.cmp(y), o => o } };
            let sh = |x: &U| -> usize { let l = x.as_limbs(); if l[1] | l[2] | l[3] != 0 || l[0] > usize::MAX as u64 { usize::MAX } else { l[0] as usize } };
            let r: U = match op {
                "div" => if b == zero { zero } else { a.wrapping_div(b) },
                "mod" => if b == zero { zero } else { a.wrapping_rem(b) },
                "addmod" => a.add_mod(b, c),
                "mulmod" => a.mul_mod(b, c),
                "lt" => if a < b { one } else { zero },
                "gt" => if a > b { one } else { zero },
                "slt" => if scmp(&a, &b) == Ordering::Less { one } else { zero },
                "sgt" => if scmp(&a, &b) == Ordering::Greater { one } else { zero },
                "shl" => { let s = sh(&a); if s < 256 { b << s } else { zero } }
                "shr" => { let s = sh(&a); if s < 256 { b >> s } else { zero } }
                "sar" => { let s = sh(&a); if s < 256 { b.arithmetic_shr(s) } else if b.bit(255) { U::MAX } else { zero } }
                _ => panic!("op {op}"),
            };
            format!("{:x}", r)
        }
    };
}
evalver!(e18, r18);
evalver!(e19, r19);
evalver!(e20, r20);

fn main() {
    let stdin = std::io::stdin();
    let mut out = std::io::BufWriter::new(std::io::stdout());
    for line in stdin.lock().lines() {
        let line = line.unwrap();
        let f: Vec<&str> = line.split_whitespace().collect();
        let (x, y, z) = (e18(f[0], f[1], f[2], f[3]), e19(f[0], f[1], f[2], f[3]), e20(f[0], f[1], f[2], f[3]));
        writeln!(out, "{} {} {}", x, y, z).unwrap();
    }
}
