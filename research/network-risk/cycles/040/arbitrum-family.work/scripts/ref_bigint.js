// Second reference for the vector file: the same EVM definitions written again with V8 BigInt. Shares no code with vectors.py.
// usage: node ref_bigint.js <records.bin> <expected.bin>  -> prints how many arithmetic records agree with expected.bin
const fs = require('fs'); const [recp, expp] = process.argv.slice(2);
const rec = fs.readFileSync(recp), exp = fs.readFileSync(expp);
const M = 1n << 256n, MASK = M - 1n;
const rd = (b, o) => BigInt('0x' + b.subarray(o, o + 32).toString('hex'));
const sg = x => (x >> 255n) ? x - M : x, u = x => ((x % M) + M) % M, abs = x => x < 0n ? -x : x;
function powmod(a, e) { let r = 1n; a %= M; while (e > 0n) { if (e & 1n) r = r * a % M; a = a * a % M; e >>= 1n; } return r; }
function ref(op, a, b, c) {
  switch (op) {
    case 0x01: return u(a + b); case 0x02: return u(a * b); case 0x03: return u(a - b);
    case 0x04: return b === 0n ? 0n : a / b;
    case 0x05: { if (b === 0n) return 0n; const q = abs(sg(a)) / abs(sg(b)); return u((sg(a) < 0n) !== (sg(b) < 0n) ? -q : q); }
    case 0x06: return b === 0n ? 0n : a % b;
    case 0x07: { if (b === 0n) return 0n; const r = abs(sg(a)) % abs(sg(b)); return u(sg(a) < 0n ? -r : r); }
    case 0x08: return c === 0n ? 0n : (a + b) % c; case 0x09: return c === 0n ? 0n : (a * b) % c;
    case 0x0a: return powmod(a, b);
    case 0x0b: { if (a >= 31n) return b; const bit = 8n * a + 7n, m = (1n << bit) - 1n; return ((b >> bit) & 1n) ? (b | (MASK ^ m)) : (b & m); }
    case 0x10: return a < b ? 1n : 0n; case 0x11: return a > b ? 1n : 0n; case 0x12: return sg(a) < sg(b) ? 1n : 0n; case 0x13: return sg(a) > sg(b) ? 1n : 0n;
    case 0x14: return a === b ? 1n : 0n; case 0x15: return a === 0n ? 1n : 0n; case 0x16: return a & b; case 0x17: return a | b; case 0x18: return a ^ b; case 0x19: return a ^ MASK;
    case 0x1a: return a >= 32n ? 0n : (b >> (8n * (31n - a))) & 0xffn;
    case 0x1b: return a >= 256n ? 0n : u(b << a); case 0x1c: return a >= 256n ? 0n : b >> a;
    case 0x1d: return a >= 256n ? ((b >> 255n) ? MASK : 0n) : u(sg(b) >> a);
  }
  throw new Error('op ' + op);
}
let i = 0, o = 0, n = 0, bad = 0;
while (i < rec.length) {
  const op = rec[i];
  if (op === 0xff) { const len = Number(rd(rec, i + 1)); i += 97 + len; o += Math.floor(len / 8) + 5; continue; }
  const r = ref(op, rd(rec, i + 1), rd(rec, i + 33), rd(rec, i + 65));
  if (r !== rd(exp, o)) bad++;
  n++; i += 97; o += 32;
}
console.log(JSON.stringify({ arithmeticRecords: n, disagreeWithExpected: bad }));
