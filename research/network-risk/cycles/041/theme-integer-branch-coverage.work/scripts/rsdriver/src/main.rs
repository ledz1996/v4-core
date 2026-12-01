//! Driver for an instrumented copy of ruint. It calls the library the way revm's and evm2's arithmetic instructions do:
//! a.wrapping_mul(b), a.wrapping_div(b) and a.wrapping_rem(b) behind a zero check, a.add_mod(b, n), a.mul_mod(b, n), and
//! revm's i256_div and i256_mod (src/i256.rs is revm-interpreter 43.0.2's file up to its tests, with the U256 import
//! changed). Input: lines "OP a b c" (hex words, a is the top of the stack). MULDIV512 and DIVUP are the battery's
//! sequences. usage: rsdriver -in vectors.txt [-cov out.json] [-res out.txt] [-base cov.json -new out.txt] [-fault site:value[:n[:i]]]
mod i256;
use ruint::aliases::U256;
use ruint::covrt::{FAULT, FAULT_I, FAULT_N, FORCE, HITS, J, N, NC, NEW, NI, NSITES};
use std::io::{BufRead, Write};
use std::sync::atomic::Ordering::Relaxed;

fn opid(op: &str) -> usize {
    match op { "MULMOD" => 1, "ADDMOD" => 2, "DIV" => 3, "SDIV" => 4, "MOD" => 5, "SMOD" => 6, "MUL" => 7, _ => 0 }
}

struct Cov { line: usize, new: Option<std::io::BufWriter<std::fs::File>> }

impl Cov {
    fn after(&mut self, op: usize) {
        let mut nw = NEW.lock().unwrap();
        if !nw.is_empty() {
            if let Some(w) = self.new.as_mut() {
                for (s, n, i, p) in nw.iter() { writeln!(w, "{} {} {} {} {} {}", self.line, s, op, n, i, p).unwrap(); }
            }
            nw.clear();
        }
        N.store(0, Relaxed);
        J.store(0, Relaxed);
    }
}

static PROGRESS: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

fn run(cov: &mut Cov, op: &str, a: U256, b: U256, c: U256) -> U256 {
    PROGRESS.fetch_add(1, Relaxed);
    let r = match op {
        "MULMOD" => a.mul_mod(b, c),
        "ADDMOD" => a.add_mod(b, c),
        "DIV" => if b.is_zero() { U256::ZERO } else { a.wrapping_div(b) },
        "MOD" => if b.is_zero() { U256::ZERO } else { a.wrapping_rem(b) },
        "SDIV" => i256::i256_div(a, b),
        "SMOD" => i256::i256_mod(a, b),
        "MUL" => a.wrapping_mul(b),
        _ => unreachable!(),
    };
    cov.after(opid(op));
    r
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let get = |k: &str| args.iter().position(|a| a == k).map(|i| args[i + 1].clone());
    if let Some(f) = get("-fault") {
        let mut it = f.split(':');
        FAULT.store(it.next().unwrap().parse().unwrap(), Relaxed);
        FORCE.store(it.next().unwrap().parse().unwrap(), Relaxed);
        if let Some(n) = it.next() { FAULT_N.store(n.parse().unwrap(), Relaxed); }
        // watchdog: a planted fault may make one operation run without end. The limit is two seconds of processor time
        // of this process (read from /proc/self/schedstat), not wall time, so a busy machine cannot trigger it.
        fn cpu_ns() -> u64 { std::fs::read_to_string("/proc/self/schedstat").ok().and_then(|t| t.split_whitespace().next().and_then(|x| x.parse().ok())).unwrap_or(0) }
        std::thread::spawn(|| { let (mut last, mut at) = (0u64, cpu_ns()); loop { std::thread::sleep(std::time::Duration::from_millis(100)); let (p, now) = (PROGRESS.load(Relaxed), cpu_ns());
            if p != last { last = p; at = now; } else if now.saturating_sub(at) > 2_000_000_000 { eprintln!("no end: one operation used more than two seconds of processor time"); std::process::exit(3); } } });
    }
    let mut cov = Cov { line: 0, new: get("-new").map(|p| std::io::BufWriter::new(std::fs::File::create(p).unwrap())) };
    if let Some(b) = get("-base") {
        // keys of the base file count as already seen: their counters start at one
        let t = std::fs::read_to_string(b).unwrap();
        for row in t.trim().trim_start_matches("[[").trim_end_matches("]]").split("],[") {
            let v: Vec<u64> = row.split(',').map(|x| x.trim().parse().unwrap()).collect();
            if v[4] != 0 { HITS[v[0] as usize][v[2] as usize][v[3] as usize][0].store(1, Relaxed); }
            if v[5] != 0 { HITS[v[0] as usize][v[2] as usize][v[3] as usize][1].store(1, Relaxed); }
        }
    }
    let mut res = get("-res").map(|p| std::io::BufWriter::new(std::fs::File::create(p).unwrap()));
    let f = std::io::BufReader::new(std::fs::File::open(get("-in").unwrap()).unwrap());
    let h = |s: &str| U256::from_str_radix(s.trim_start_matches("0x"), 16).unwrap();
    for (n, line) in f.lines().enumerate() {
        let line = line.unwrap();
        cov.line = n;
        let p: Vec<&str> = line.split_whitespace().collect();
        if p.len() < 4 { continue; }
        let (a, b, c) = (h(p[1]), h(p[2]), h(p[3]));
        let out = match p[0] {
            "MULDIV512" => {
                let prod0 = run(&mut cov, "MUL", a, b, c);
                let mm = run(&mut cov, "MULMOD", a, b, U256::MAX);
                let r = run(&mut cov, "MULMOD", a, b, c);
                let mut prod1 = mm.wrapping_sub(prod0);
                if mm < prod0 { prod1 = prod1.wrapping_sub(U256::from(1u64)); }
                Some((prod1 ^ r).wrapping_add(prod0))
            }
            "DIVUP" => {
                let m = run(&mut cov, "MOD", a, b, c);
                let q = run(&mut cov, "DIV", a, b, c);
                Some(if m.is_zero() { q } else { q.wrapping_add(U256::from(1u64)) })
            }
            op if opid(op) != 0 => Some(run(&mut cov, op, a, b, c)),
            _ => None,
        };
        if let Some(w) = res.as_mut() {
            match out { Some(v) => writeln!(w, "{:#x}", v).unwrap(), None => writeln!(w, "-").unwrap() }
        }
    }
    if let Some(p) = get("-cov") {
        // opcode is not kept apart in this build: column two is 0
        let mut rows = Vec::new();
        for s in 0..NSITES { for n in 0..NC { for i in 0..NI {
            let (c0, c1) = (HITS[s][n][i][0].load(Relaxed), HITS[s][n][i][1].load(Relaxed));
            if c0 + c1 != 0 { rows.push(format!("[{},0,{},{},{},{}]", s, n, i, c0, c1)); }
        } } }
        std::fs::write(p, format!("[{}]", rows.join(","))).unwrap();
    }
}
