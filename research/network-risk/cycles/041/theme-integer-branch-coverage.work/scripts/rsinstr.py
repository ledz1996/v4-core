"""Rewrite a copy of a ruint source tree so that conditions and carry flags of the arithmetic files report to counters.
Counters are placed by this script, not by the compiler: rustc's own coverage profile cannot be read here (the system
llvm-profdata is LLVM 18, rustc 1.97 writes the LLVM 22 format). Rules, applied outside #[cfg(test)] modules:
  R1  if COND {  /  } else if COND {  /  while COND {     ->  cov!(COND)      (if let and if const are left alone)
  R2  let (x, c) = ...overflowing_add|overflowing_sub|carrying_add|borrowing_sub|overflowing_mul(...);  -> covo!(...)
  R3  u64::from(BOOL) / u128::from(BOOL) / (BOOL) as u64 with a comparison inside  -> cov!(BOOL)
  R4  const fn -> fn in the rewritten files (a counter cannot run in a const context)
Every site is keyed by file, line and column of the rewritten file; sites.json maps them back to the original line.
A statement the rules cannot rewrite (a match, a closure, a condition inside a macro call) is listed in skipped.json.
usage: rsinstr.py <src crate dir> <dst crate dir>"""
import sys, os, re, json, shutil
src, dst = sys.argv[1], sys.argv[2]
if os.path.exists(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)
FILES = ['src/modular.rs', 'src/div.rs', 'src/mul.rs', 'src/add.rs', 'src/cmp.rs', 'src/algorithms/mod.rs', 'src/algorithms/add.rs', 'src/algorithms/mul.rs',
         'src/algorithms/div/mod.rs', 'src/algorithms/div/knuth.rs', 'src/algorithms/div/small.rs', 'src/algorithms/div/reciprocal.rs']
CMP = re.compile(r'(?<![<>=!\-])(<=|>=|==|!=|<|>)(?![<>=])')
CARRY = re.compile(r'\b(overflowing_add|overflowing_sub|carrying_add|borrowing_sub|overflowing_mul|overflowing_neg)\(')
sites = []; skipped = []
def strip_comment(l):
    i = l.find('//'); return l if i < 0 else l[:i]
for rel in FILES:
    p = os.path.join(dst, rel)
    if not os.path.exists(p): continue
    lines = open(p).read().split('\n'); out = []; i = 0; in_test = False; cur_fn = '?'
    while i < len(lines):
        l = lines[i]; orig_line = i + 1
        if re.match(r'\s*#\[cfg\(test\)\]', l) or re.match(r'\s*mod tests\b', l) or 'mod proptests' in l or re.match(r'\s*#\[cfg\(all\(test', l): in_test = True
        if in_test or l.lstrip().startswith('//') or l.lstrip().startswith('#['): out.append(l); i += 1; continue
        m = re.search(r'\bfn (\w+)', l)
        if m: cur_fn = m.group(1)
        l = re.sub(r'\bconst (unsafe )?fn\b', lambda m: (m.group(1) or '') + 'fn', l)
        code = strip_comment(l)
        # join a multi-line if / while condition
        if re.search(r'(^|\s|\})(if|while) (?!let\b)[^{;]*$', code) and '{' not in code and not code.rstrip().endswith(';') and re.search(r'\b(if|while)\b', code):
            j = i + 1; buf = code.rstrip()
            while j < len(lines) and '{' not in strip_comment(lines[j]) and j < i + 12: buf += ' ' + strip_comment(lines[j]).strip(); j += 1
            if j < len(lines) and j < i + 12:
                buf += ' ' + strip_comment(lines[j]).strip(); l = buf; code = buf; i = j
        # join a multi-line let (a, b) = ... carry statement
        if re.match(r'\s*(let )?\(', code) and '=' in code and not code.rstrip().endswith(';') and not code.rstrip().endswith('{') and i + 1 < len(lines) and CARRY.search(code + lines[i + 1]):
            j = i + 1; buf = code.rstrip()
            while j < len(lines) and not strip_comment(lines[j]).rstrip().endswith(';') and j < i + 6: buf += ' ' + strip_comment(lines[j]).strip(); j += 1
            if j < len(lines): buf += ' ' + strip_comment(lines[j]).strip(); l = buf; code = buf; i = j
        new = l
        def site(kind, text):
            ctx = 'i' if re.search(r'\[i\]', strip_comment(text)) else '0'
            sites.append({'id': len(sites), 'kind': kind, 'file': rel, 'origLine': orig_line, 'func': cur_fn, 'ctx': ctx, 'text': text.strip()[:160]}); return f'{len(sites) - 1}, {ctx}'
        # R1
        def r1(m):
            cond = m.group(3).strip()
            if cond == 'const' or cond.startswith('let ') or ' let ' in cond or 'cfg!' in cond: return m.group(0)
            return f"{m.group(1)}{m.group(2)} cov!({site('if', l)}, {cond}) {{"
        if '=>' in strip_comment(new) and re.search(r'\bif\b', strip_comment(new)):
            new = re.sub(r'\bif ([^={}]+(?:==[^={}]+)?) =>', lambda m: f"if cov!({site('guard', l)}, {m.group(1).strip()}) =>", new)
        else:
            new = re.sub(r'(^|[\s}=(,])(if|while) (?!let\b)([^{};]+?) \{', r1, new)
        # R2
        m = re.match(r'^(\s*)(let )?\(([^()]*?),\s*([^(),]+?)\)(\s*:\s*\([^)]*\))? = (.*);\s*$', strip_comment(new))
        if m and CARRY.search(m.group(6)) and m.group(4).strip() != '_' and 'cov!' not in m.group(6):
            new = f"{m.group(1)}{m.group(2) or ''}({m.group(3)}, {m.group(4)}){m.group(5) or ''} = covo!({site('carry', l)}, {m.group(6)});"
        elif re.match(r'^\s*[\w:.]+(\([^()]*\))?\.(overflowing_add|overflowing_sub|carrying_add|borrowing_sub)\([^;]*\)\s*$', strip_comment(new)) and not re.search(r'\bfn\b', new):
            ind = re.match(r'^\s*', new).group(0); new = f"{ind}covo!({site('carry', l)}, {strip_comment(new).strip()})"
        elif re.search(r'u64::from\(([\w.]+\.overflowing_(add|sub)\([^()]*\)\.1)\)', strip_comment(new)):
            new = re.sub(r'u64::from\(([\w.]+\.overflowing_(add|sub)\([^()]*\)\.1)\)', lambda m: f"u64::from(cov!({site('carry', l)}, {m.group(1)}))", new)
        elif CARRY.search(strip_comment(new)) and 'covo!' not in new and not re.search(r'\bfn\b', new):
            skipped.append({'file': rel, 'origLine': orig_line, 'func': cur_fn, 'why': 'carry call not in a simple tuple assignment', 'text': l.strip()[:160]})
        # R3
        def r3(m):
            e = m.group(2)
            if not CMP.search(e) or 'cov' in e: return m.group(0)
            return f"{m.group(1)}::from(cov!({site('boolint', l)}, {e}))"
        new = re.sub(r'\b(u64|u128|usize)::from\(([^()]*(?:\([^()]*\)[^()]*)*)\)', r3, new)
        def r3b(m):
            e = m.group(1)
            if not CMP.search(e) or 'cov' in e: return m.group(0)
            return f"(cov!({site('boolint', l)}, {e})) as {m.group(2)}"
        new = re.sub(r'\(([^()]*(?:\([^()]*\)[^()]*)*)\) as (u64|u128|usize)\b', r3b, new)
        # R5: carries inside the double word helpers (a*b + c + d in u128) and the 128 bit subtractions of div_3x2
        if not re.search(r'\bfn\b|Self::', strip_comment(new)):
            def r5(m):
                kind = m.group(1); sid = site('dwcarry', l)
                if kind == 'muladd2': site('dwcarry', l + '   (second addition)')
                return f"DW::{kind}_c({sid}, "
            new = re.sub(r'\bDW::(muladd2|muladd|add)\(', r5, new)
            if 'DW::mul(DW::high(u21), v) + u21' in new:
                new = new.replace('DW::mul(DW::high(u21), v) + u21', f"crate::covrt::add128(({site('dwcarry', l)}), DW::mul(DW::high(u21), v), u21)")
            if 'DW::join(r1, u0).wrapping_sub(t).wrapping_sub(d)' in new:
                a_ = site('dwcarry', l + '   (minus t)'); b_ = site('dwcarry', l + '   (minus d)')
                new = new.replace('DW::join(r1, u0).wrapping_sub(t).wrapping_sub(d)', f"crate::covrt::sub128(({b_}), crate::covrt::sub128(({a_}), DW::join(r1, u0), t), d)")
            if cur_fn in ('div_3x2_mg10', 'div_3x2') and re.match(r'\s*r = r\.wrapping_add\(d\);', new):
                new = new.replace('r.wrapping_add(d)', f"crate::covrt::add128(({site('dwcarry', l)}), r, d)")
            if cur_fn in ('div_3x2_mg10', 'div_3x2') and re.match(r'\s*r = r\.wrapping_sub\(d\);', new):
                new = new.replace('r.wrapping_sub(d)', f"crate::covrt::sub128(({site('dwcarry', l)}), r, d)")
        if re.search(r'\bmatch\b', strip_comment(new)) and 'cov!' not in new:
            skipped.append({'file': rel, 'origLine': orig_line, 'func': cur_fn, 'why': 'match expression', 'text': l.strip()[:160]})
        if re.match(r'\s*let n = divisor\.len\(\);', strip_comment(new)): new += ' crate::covrt::setn(n);'
        if rel.startswith('src/algorithms/div/') and re.match(r'\s*for j in .*\{\s*$', strip_comment(new)): new += ' crate::covrt::setj(j);'
        out.append(new); i += 1
    open(p, 'w').write('\n'.join(out))
pm = os.path.join(dst, 'src/algorithms/mod.rs'); tm = open(pm).read()
if 'impl DW {' in tm:
    tm = tm.replace('impl DW {', '''impl DW {
    /// a * b + c + d with both carries into the high word reported (c first, then d)
    #[inline(always)]
    pub(crate) fn muladd2_c(id: usize, i: usize, a: u64, b: u64, c: u64, d: u64) -> u128 {
        let p = (a as u128) * (b as u128);
        let s1 = p.wrapping_add(c as u128); let c1 = (s1 as u64) < (p as u64); let f1 = crate::covrt::hit(id, i, c1);
        let s1 = if f1 == c1 { s1 } else if f1 { s1.wrapping_add(1u128 << 64) } else { s1.wrapping_sub(1u128 << 64) };
        let s2 = s1.wrapping_add(d as u128); let c2 = (s2 as u64) < (s1 as u64); let f2 = crate::covrt::hit(id + 1, i, c2);
        if f2 == c2 { s2 } else if f2 { s2.wrapping_add(1u128 << 64) } else { s2.wrapping_sub(1u128 << 64) }
    }
    #[inline(always)]
    pub(crate) fn muladd_c(id: usize, i: usize, a: u64, b: u64, c: u64) -> u128 {
        let p = (a as u128) * (b as u128);
        let s1 = p.wrapping_add(c as u128); let c1 = (s1 as u64) < (p as u64); let f1 = crate::covrt::hit(id, i, c1);
        if f1 == c1 { s1 } else if f1 { s1.wrapping_add(1u128 << 64) } else { s1.wrapping_sub(1u128 << 64) }
    }
    #[inline(always)]
    pub(crate) fn add_c(id: usize, i: usize, a: u64, b: u64) -> u128 {
        let s = (a as u128) + (b as u128); let c = (s >> 64) != 0; let f = crate::covrt::hit(id, i, c);
        if f == c { s } else { s ^ (1u128 << 64) }
    }
''', 1)
    open(pm, 'w').write(tm)
# runtime: macros at the top of lib.rs, counters in a std thread local
lib = os.path.join(dst, 'src/lib.rs'); t = open(lib).read()
rt = r'''
#[macro_export]
macro_rules! cov { ($id:expr, $i:expr, $e:expr) => {{ let __v: bool = $e; $crate::covrt::hit($id, $i as usize, __v) }}; }
#[macro_export]
macro_rules! covo { ($id:expr, $i:expr, $e:expr) => {{ let (__a, __c) = $e; (__a, $crate::covrt::hit($id, $i as usize, __c)) }}; }
#[doc(hidden)]
pub mod covrt {
    extern crate std;
    use core::sync::atomic::{AtomicI64, AtomicU64, AtomicUsize, Ordering::Relaxed};
    pub const NSITES: usize = %d;
    pub const NC: usize = 9;
    /// last key column: 10 * quotient digit position + limb index, for the sites that key on the divisor length
    pub const NI: usize = 90;
    /// counts per site, divisor limbs (0 outside the multi limb division), loop index, outcome
    pub static HITS: [[[[AtomicU64; 2]; NI]; NC]; NSITES] = [const { [const { [const { [AtomicU64::new(0), AtomicU64::new(0)] }; NI] }; NC] }; NSITES];
    pub static N: AtomicUsize = AtomicUsize::new(0);
    pub static J: AtomicUsize = AtomicUsize::new(0);
    /// keys whose first hit happened since the driver last drained this list
    pub static NEW: std::sync::Mutex<std::vec::Vec<(usize, usize, usize, usize)>> = std::sync::Mutex::new(std::vec::Vec::new());
    /// whether a site keys on the divisor length: only sites inside the multi limb division and the limb loops it calls
    pub static USEN: [bool; NSITES] = [%s];
    pub static FAULT: AtomicI64 = AtomicI64::new(-1);
    pub static FAULT_N: AtomicI64 = AtomicI64::new(-1);
    pub static FAULT_I: AtomicI64 = AtomicI64::new(-1);
    pub static FORCE: AtomicU64 = AtomicU64::new(0);
    #[inline(never)]
    pub fn setn(n: usize) { N.store(if n < NC { n } else { NC - 1 }, Relaxed); J.store(0, Relaxed); }
    #[inline(never)]
    pub fn setj(j: usize) { J.store(if j < 8 { j } else { 8 }, Relaxed); }
    /// x - y on 128 bits, reporting the borrow from the low half into the high half
    #[inline(always)]
    pub fn sub128(id_i: (usize, usize), x: u128, y: u128) -> u128 {
        let r = x.wrapping_sub(y); let b = (x as u64) < (y as u64); let f = hit(id_i.0, id_i.1, b);
        if f == b { r } else if f { r.wrapping_sub(1u128 << 64) } else { r.wrapping_add(1u128 << 64) }
    }
    /// x + y on 128 bits, reporting the carry from the low half into the high half
    #[inline(always)]
    pub fn add128(id_i: (usize, usize), x: u128, y: u128) -> u128 {
        let r = x.wrapping_add(y); let c = (r as u64) < (x as u64); let f = hit(id_i.0, id_i.1, c);
        if f == c { r } else if f { r.wrapping_add(1u128 << 64) } else { r.wrapping_sub(1u128 << 64) }
    }
    #[inline(never)]
    pub fn hit(id: usize, i: usize, v: bool) -> bool {
        let i = if i < 9 { i } else { 9 };
        let n = if USEN[id] { N.load(Relaxed) } else { 0 };
        let i = if USEN[id] { 10 * J.load(Relaxed) + i } else { i };
        if HITS[id][n][i][v as usize].fetch_add(1, Relaxed) == 0 { NEW.lock().unwrap().push((id, n, i, v as usize)); }
        if FAULT.load(Relaxed) == id as i64 && (FAULT_N.load(Relaxed) < 0 || FAULT_N.load(Relaxed) == n as i64) && (FAULT_I.load(Relaxed) < 0 || FAULT_I.load(Relaxed) == i as i64) { FORCE.load(Relaxed) != 0 } else { v }
    }
}
''' % (len(sites), ', '.join('true' if (x['file'].startswith('src/algorithms/div/') or x['func'] in ('carrying_add_n', 'borrowing_sub_n', 'submul_nx1', 'addmul_nx1')) else 'false' for x in sites))
# insert after the inner attributes and doc comments at the top of lib.rs
ls = t.split('\n'); k = 0; depth = 0
while k < len(ls):
    s = ls[k].strip()
    if depth == 0 and not (s.startswith('#![') or s.startswith('//') or s == '' or s.startswith('//!')): break
    depth += s.count('[') - s.count(']') if (s.startswith('#![') or depth) else 0
    k += 1
t = '\n'.join(ls[:k]) + rt + '\n'.join(ls[k:])
t = t.replace('#![no_std]', '').replace('#![cfg_attr(not(feature = "std"), no_std)]', '')
open(lib, 'w').write(t)
json.dump(sites, open(os.path.join(dst, 'sites.json'), 'w'), indent=1); json.dump(skipped, open(os.path.join(dst, 'skipped.json'), 'w'), indent=1)
print(len(sites), 'sites', len(skipped), 'skipped statements')
