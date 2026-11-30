// Static literal-operand analysis of MULMOD sites (method 2, JavaScript, written separately from litsites.py).
// Backward definition search: for each MULMOD and each operand position, walk back through the block following the
// stack slot until the instruction that produced it. Prints the same JSON shape as litsites.py --json.
// Usage: node litsites2.js <hexfile|build json>   or   node litsites2.js --dir <dir of hex files> <out.jsonl>
const fs = require('fs');
const MASK = (1n << 256n) - 1n;
function arity(op) {
  // [pops, pushes]; null for an undefined byte
  const two1 = [0x01,0x02,0x03,0x04,0x05,0x06,0x07,0x0a,0x0b,0x10,0x11,0x12,0x13,0x14,0x16,0x17,0x18,0x1a,0x1b,0x1c,0x1d,0x20];
  if (two1.includes(op)) return [2, 1];
  if (op === 0x08 || op === 0x09) return [3, 1];
  if ([0x15,0x19,0x1e,0x31,0x35,0x3b,0x3f,0x40,0x49,0x51,0x54,0x5c].includes(op)) return [1, 1];
  if ([0x30,0x32,0x33,0x34,0x36,0x38,0x3a,0x3d,0x41,0x42,0x43,0x44,0x45,0x46,0x47,0x48,0x4a,0x58,0x59,0x5a].includes(op)) return [0, 1];
  if (op === 0x00 || op === 0x5b || op === 0xfe) return [0, 0];
  if (op === 0x37 || op === 0x39 || op === 0x3e || op === 0x5e) return [3, 0];
  if (op === 0x3c) return [4, 0];
  if (op === 0x50 || op === 0x56 || op === 0xff) return [1, 0];
  if ([0x52,0x53,0x55,0x57,0x5d,0xf3,0xfd].includes(op)) return [2, 0];
  if (op >= 0xa0 && op <= 0xa4) return [op - 0xa0 + 2, 0];
  if (op === 0xf0) return [3, 1];
  if (op === 0xf1 || op === 0xf2) return [7, 1];
  if (op === 0xf4 || op === 0xfa) return [6, 1];
  if (op === 0xf5) return [4, 1];
  return null;
}
function parse(code) {
  const I = []; let pc = 0;
  while (pc < code.length) {
    const op = code[pc];
    if (op >= 0x60 && op <= 0x7f) {
      const k = op - 0x5f; let v = 0n;
      for (let i = 0; i < k; i++) v = (v << 8n) | BigInt(pc + 1 + i < code.length ? code[pc + 1 + i] : 0);
      I.push({ pc, op, v }); pc += 1 + k;
    } else { I.push({ pc, op, v: null }); pc += 1; }
  }
  return I;
}
function foldOp(op, x) {
  switch (op) {
    case 0x01: return (x[0] + x[1]) & MASK;
    case 0x02: return (x[0] * x[1]) & MASK;
    case 0x03: return (x[0] - x[1]) & MASK;
    case 0x04: return x[1] === 0n ? 0n : x[0] / x[1];
    case 0x06: return x[1] === 0n ? 0n : x[0] % x[1];
    case 0x0a: { let r = 1n, b = x[0], e = x[1]; while (e > 0n) { if (e & 1n) r = (r * b) & MASK; b = (b * b) & MASK; e >>= 1n; } return r; }
    case 0x10: return x[0] < x[1] ? 1n : 0n;
    case 0x11: return x[0] > x[1] ? 1n : 0n;
    case 0x14: return x[0] === x[1] ? 1n : 0n;
    case 0x15: return x[0] === 0n ? 1n : 0n;
    case 0x16: return x[0] & x[1];
    case 0x17: return x[0] | x[1];
    case 0x18: return x[0] ^ x[1];
    case 0x19: return MASK ^ x[0];
    case 0x1b: return x[0] < 256n ? (x[1] << x[0]) & MASK : 0n;
    case 0x1c: return x[0] < 256n ? x[1] >> x[0] : 0n;
  }
  return null;
}
const ENDS = new Set([0x00, 0xf3, 0xfd, 0xfe, 0xff, 0x56]);
// value of the stack item at depth d (0 = top) just before instruction index i; null when not a block constant
function resolve(I, i, d, extended) {
  let j = i - 1;
  if (I[i].op === 0x5b) return null;         // nothing above a JUMPDEST is known
  for (; j >= 0; j--) {
    const { op, pc, v } = I[j];
    if (ENDS.has(op)) return null;
    if (op === 0x57 && !extended) return null;
    if (op === 0x5f) { if (d === 0) return { v: 0n, push: pc }; d -= 1; }
    else if (op >= 0x60 && op <= 0x7f) { if (d === 0) return { v, push: pc }; d -= 1; }
    else if (op >= 0x80 && op <= 0x8f) { const k = op - 0x7f; if (d === 0) d = k - 1; else d -= 1; }
    else if (op >= 0x90 && op <= 0x9f) { const k = op - 0x8f; if (d === 0) d = k; else if (d === k) d = 0; }
    else {
      const ar = arity(op);
      if (ar === null) return null;
      const [p, q] = ar;
      if (d < q) {
        const xs = [];
        for (let t = 0; t < p; t++) { const r = resolve(I, j, t, extended); if (r === null) return null; xs.push(r.v); }
        if (p === 0) return null;
        const f = foldOp(op, xs);
        return f === null ? null : { v: f, push: null };
      }
      d = d - q + p;
    }
    if (op === 0x5b) return null;
  }
  return null;
}
function analyse(code) {
  const I = parse(code); const out = { strict: {}, extended: {} };
  for (const [name, ext] of [['strict', false], ['extended', true]]) {
    for (let i = 0; i < I.length; i++) if (I[i].op === 0x09) {
      const f = (r) => r === null ? null : { v: r.v.toString(), push: r.push };
      out[name][String(I[i].pc)] = { a: f(resolve(I, i, 0, ext)), b: f(resolve(I, i, 1, ext)), N: f(resolve(I, i, 2, ext)) };
    }
  }
  return out;
}
function load(p) {
  let t = fs.readFileSync(p, 'utf8').trim();
  if (t.startsWith('{')) t = JSON.parse(t).runtime;
  if (t.startsWith('0x')) t = t.slice(2);
  return Buffer.from(t, 'hex');
}
if (process.argv[2] === '--dir') {
  const d = process.argv[3]; const w = fs.createWriteStream(process.argv[4]);
  for (const f of fs.readdirSync(d).sort()) w.write(JSON.stringify({ file: f, r: analyse(load(d + '/' + f)) }) + '\n');
  w.end();
} else {
  console.log(JSON.stringify(analyse(load(process.argv[2]))));
}
