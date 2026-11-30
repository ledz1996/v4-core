// Runs contract code from the Ethereum reference tests (legacytests, blockchain format, Cancun) with
// every arithmetic, comparison, bit and shift opcode executed by the shipped handler inside the
// module, and compares the final storage with the test's own postState.
// usage: node r1_ref.js <module.wasm> <map.json> <out.json> <test.json> ...
const fs = require('fs');
const [,, modPath, mapPath, outPath, ...tests] = process.argv;
const map = JSON.parse(fs.readFileSync(mapPath));
const mod = new WebAssembly.Module(fs.readFileSync(modPath));
const imports = {};
for (const imp of WebAssembly.Module.imports(mod)) (imports[imp.module] ||= {})[imp.name] = () => { throw new Error('import called'); };
const ex = new WebAssembly.Instance(mod, imports).exports;
const B = ex.memory.grow(48) * 65536, SP0 = B + 0x200000, O = B + 0x280000;
const dv = new DataView(ex.memory.buffer);
const V = 'github.com/ethereum/go-ethereum/core/vm.';
const M64 = (1n << 64n) - 1n, W = 1n << 256n;
function wr(p, v) { for (let i = 0; i < 4; i++) dv.setBigUint64(p + 8 * i, (v >> BigInt(64 * i)) & M64, true); }
function rd(p) { let v = 0n; for (let i = 3; i >= 0; i--) v = (v << 64n) | dv.getBigUint64(p + 8 * i, true); return v; }
const ST = O + 256, SC = O + 384, PC = O + 448, DATA = O + 512;
const H = { 0x01: ['opAdd', 2], 0x02: ['opMul', 2], 0x03: ['opSub', 2], 0x04: ['opDiv', 2], 0x05: ['opSdiv', 2], 0x06: ['opMod', 2], 0x07: ['opSmod', 2],
  0x08: ['opAddmod', 3], 0x09: ['opMulmod', 3], 0x0a: ['opExp', 2], 0x0b: ['opSignExtend', 2], 0x10: ['opLt', 2], 0x11: ['opGt', 2], 0x12: ['opSlt', 2],
  0x13: ['opSgt', 2], 0x14: ['opEq', 2], 0x15: ['opIszero', 1], 0x16: ['opAnd', 2], 0x17: ['opOr', 2], 0x18: ['opXor', 2], 0x19: ['opNot', 1],
  0x1a: ['opByte', 2], 0x1b: ['opSHL', 2], 0x1c: ['opSHR', 2], 0x1d: ['opSAR', 2] };
const used = {};
function handler(opc, ops) {
  const [name, n] = H[opc];
  used[name] = (used[name] || 0) + 1;
  for (let i = 0; i < n; i++) wr(DATA + 32 * (n - 1 - i), ops[i]);
  dv.setBigUint64(ST, BigInt(DATA), true); dv.setBigUint64(ST + 8, BigInt(n), true); dv.setBigUint64(ST + 16, 1024n, true);
  dv.setBigUint64(SC, 0n, true); dv.setBigUint64(SC + 8, BigInt(ST), true); dv.setBigUint64(SC + 16, 0n, true);
  dv.setBigUint64(PC, 0n, true); dv.setBigUint64(SP0, 0n, true);
  dv.setBigUint64(SP0 + 8, BigInt(PC), true); dv.setBigUint64(SP0 + 16, 0n, true); dv.setBigUint64(SP0 + 24, BigInt(SC), true);
  for (let o = 32; o < 72; o += 8) dv.setBigUint64(SP0 + o, 0xdeadbeefdeadbeefn, true);
  ex.g0.value = SP0;
  if (ex[map.names[V + name]](0) !== 0) throw new Error('unwind');
  for (let o = 32; o < 72; o += 8) if (dv.getBigUint64(SP0 + o, true) !== 0n) throw new Error('handler returned data or an error');
  if (dv.getBigUint64(ST + 8, true) !== 1n) throw new Error('stack length');
  return rd(DATA);
}
function run(codeHex, calldata) {
  const code = Buffer.from(codeHex.slice(2), 'hex'); const st = []; const sto = new Map(); const mem = Buffer.alloc(1 << 20);
  let pc = 0, steps = 0;
  while (pc < code.length) {
    if (++steps > 2000000) return { skip: 'step limit' };
    const o = code[pc];
    if (H[o]) { const n = H[o][1]; if (st.length < n) return { skip: 'underflow' }; const ops = []; for (let i = 0; i < n; i++) ops.push(st.pop()); st.push(handler(o, ops)); pc++; continue; }
    if (o === 0x5f) { st.push(0n); pc++; continue; }
    if (o >= 0x60 && o <= 0x7f) { const n = o - 0x5f; let v = 0n; for (let i = 1; i <= n; i++) v = (v << 8n) | BigInt(code[pc + i] || 0); st.push(v); pc += n + 1; continue; }
    if (o >= 0x80 && o <= 0x8f) { st.push(st[st.length - (o - 0x7f)]); pc++; continue; }
    if (o >= 0x90 && o <= 0x9f) { const k = o - 0x8f, t = st.length - 1; [st[t], st[t - k]] = [st[t - k], st[t]]; pc++; continue; }
    if (o === 0x50) { st.pop(); pc++; continue; }
    if (o === 0x55) { const k = st.pop(), v = st.pop(); sto.set(k, v); pc++; continue; }
    if (o === 0x54) { const k = st.pop(); st.push(sto.get(k) || 0n); pc++; continue; }
    if (o === 0x52) { const k = st.pop(), v = st.pop(); if (k > 1000000n) return { skip: 'far mstore' }; for (let i = 0; i < 32; i++) mem[Number(k) + i] = Number((v >> BigInt(8 * (31 - i))) & 0xffn); pc++; continue; }
    if (o === 0x53) { const k = st.pop(), v = st.pop(); if (k > 1000000n) return { skip: 'far mstore8' }; mem[Number(k)] = Number(v & 0xffn); pc++; continue; }
    if (o === 0x51) { const k = st.pop(); if (k > 1000000n) return { skip: 'far mload' }; let v = 0n; for (let i = 0; i < 32; i++) v = (v << 8n) | BigInt(mem[Number(k) + i]); st.push(v); pc++; continue; }
    if (o === 0x35) { const k = st.pop(); let v = 0n; for (let i = 0; i < 32; i++) v = (v << 8n) | BigInt(k < 100000n ? (calldata[Number(k) + i] || 0) : 0); st.push(v); pc++; continue; }
    if (o === 0x56) { pc = Number(st.pop()); if (code[pc] !== 0x5b) return { skip: 'bad jump' }; continue; }
    if (o === 0x57) { const d = st.pop(), c = st.pop(); if (c !== 0n) { pc = Number(d); if (code[pc] !== 0x5b) return { skip: 'bad jump' }; } else pc++; continue; }
    if (o === 0x5b) { pc++; continue; }
    if (o === 0x00) break;
    return { skip: 'opcode 0x' + o.toString(16) };
  }
  return { sto };
}
const res = { files: {}, total: 0, match: 0, mismatch: [], skipped: {}, handlerCalls: used };
for (const f of tests) {
  const d = JSON.parse(fs.readFileSync(f)); const fr = { tests: 0, match: 0, skipped: 0 };
  for (const [name, t] of Object.entries(d)) {
    if (!name.endsWith('_Cancun')) continue;
    const tx = t.blocks[0].transactions[0]; const data = Buffer.from(tx.data.slice(2), 'hex');
    let target = tx.to, cd = data;
    if (/^0x0*cccccccccccccccccccccccccccccccccccccccc$/i.test(tx.to) && data.length >= 36) {
      const a = BigInt('0x' + data.slice(4, 36).toString('hex'));
      for (const cand of [a, 0x1000n + a]) { const c = '0x' + cand.toString(16).padStart(40, '0'); if (cand >= 0x100n && t.pre[c]) { target = c; cd = data.slice(36); break; } }
    }
    const pre = t.pre[target];
    if (!pre) { fr.skipped++; res.skipped['no target'] = (res.skipped['no target'] || 0) + 1; continue; }
    const r = run(pre.code, cd);
    fr.tests++; res.total++;
    if (r.skip) { fr.skipped++; res.skipped[r.skip] = (res.skipped[r.skip] || 0) + 1; continue; }
    const want = new Map(Object.entries((t.postState[target] || { storage: {} }).storage).map(([k, v]) => [BigInt(k), BigInt(v)]));
    const got = new Map([...r.sto].filter(([k, v]) => v !== 0n));
    let ok = want.size === got.size; for (const [k, v] of want) if (got.get(k) !== v) ok = false;
    if (ok) { fr.match++; res.match++; if (want.size) fr.nonzero = (fr.nonzero || 0) + want.size; } else res.mismatch.push({ name, target, want: [...want].map(x => x.map(String)), got: [...got].map(x => x.map(String)) });
  }
  res.files[f.split('/').pop()] = fr;
}
fs.writeFileSync(outPath, JSON.stringify(res, null, 1));
console.log(JSON.stringify({ total: res.total, match: res.match, mismatch: res.mismatch.length, skipped: res.skipped, handlerCalls: used }));
for (const [k, v] of Object.entries(res.files)) console.log(k, JSON.stringify(v));
if (res.mismatch.length) console.log(JSON.stringify(res.mismatch.slice(0, 3)));
