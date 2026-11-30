// Calls functions of the shipped module in place. Every import throws. _start is never called.
// usage: node r1_run.js <module.wasm> <map.json> <vectors.txt> <out.txt>
const fs = require('fs');
const [,, modPath, mapPath, vecPath, outPath] = process.argv;
const map = JSON.parse(fs.readFileSync(mapPath));
const mod = new WebAssembly.Module(fs.readFileSync(modPath));
const imports = {};
for (const imp of WebAssembly.Module.imports(mod)) {
  if (imp.kind !== 'function') throw new Error('unexpected import kind ' + imp.kind);
  (imports[imp.module] ||= {})[imp.name] = () => { throw new Error('import called: ' + imp.module + '.' + imp.name); };
}
const inst = new WebAssembly.Instance(mod, imports);
const ex = inst.exports;
const oldPages = ex.memory.grow(48);
const B = oldPages * 65536;
const SP0 = B + 0x200000;          // stack grows down from here
const O = B + 0x280000;            // operand area
let dv = new DataView(ex.memory.buffer);
const U = 'github.com/holiman/uint256.(*Int).';
const V = 'github.com/ethereum/go-ethereum/core/vm.';
const fn = n => { const e = map.names[n]; if (!e) throw new Error('no function ' + n); return ex[e]; };
const M64 = (1n << 64n) - 1n;
function wr(p, v) { for (let i = 0; i < 4; i++) dv.setBigUint64(p + 8 * i, (v >> BigInt(64 * i)) & M64, true); }
function rd(p) { let v = 0n; for (let i = 3; i >= 0; i--) v = (v << 64n) | dv.getBigUint64(p + 8 * i, true); return v; }
function callz(f, args) { call(f, args); if (dv.getBigUint64(SP0 + 8 * (args.length + 1), true) !== BigInt(args[0])) throw new Error('method did not return its receiver'); }
function call(f, args) {
  dv.setBigUint64(SP0, 0n, true);
  for (let i = 0; i < args.length; i++) dv.setBigUint64(SP0 + 8 * (i + 1), BigInt(args[i]), true);
  // poison the result area so a function that writes nothing is noticed
  for (let i = args.length; i < args.length + 6; i++) dv.setBigUint64(SP0 + 8 * (i + 1), 0xdeadbeefdeadbeefn, true);
  ex.g0.value = SP0;
  const r = f(0);
  if (r !== 0) throw new Error('function returned unwinding flag ' + r);
  if (ex.g0.value !== SP0 + 8) throw new Error('stack pointer after call is ' + ex.g0.value);
}
const Z = O, X = O + 32, Y = O + 64, Mm = O + 96;
// library calls with the same aliasing as the opcode handlers use (destination is the last operand)
const lib = {
  ADD: (a, b) => { wr(X, a); wr(Y, b); callz(fn(U + 'Add'), [Y, X, Y]); return rd(Y); },
  SUB: (a, b) => { wr(X, a); wr(Y, b); callz(fn(U + 'Sub'), [Y, X, Y]); return rd(Y); },
  MUL: (a, b) => { wr(X, a); wr(Y, b); callz(fn(U + 'Mul'), [Y, X, Y]); return rd(Y); },
  DIV: (a, b) => { wr(X, a); wr(Y, b); callz(fn(U + 'Div'), [Y, X, Y]); return rd(Y); },
  SDIV: (a, b) => { wr(X, a); wr(Y, b); callz(fn(U + 'SDiv'), [Y, X, Y]); return rd(Y); },
  MOD: (a, b) => { wr(X, a); wr(Y, b); callz(fn(U + 'Mod'), [Y, X, Y]); return rd(Y); },
  SMOD: (a, b) => { wr(X, a); wr(Y, b); callz(fn(U + 'SMod'), [Y, X, Y]); return rd(Y); },
  EXP: (a, b) => { wr(X, a); wr(Y, b); callz(fn(U + 'Exp'), [Y, X, Y]); return rd(Y); },
  SIGNEXTEND: (a, b) => { wr(X, a); wr(Y, b); callz(fn(U + 'ExtendSign'), [Y, Y, X]); return rd(Y); },
  BYTE: (a, b) => { wr(X, a); wr(Y, b); callz(fn(U + 'Byte'), [Y, X]); return rd(Y); },
  ADDMOD: (a, b, c) => { wr(X, a); wr(Y, b); wr(Z, c); callz(fn(U + 'AddMod'), [Z, X, Y, Z]); return rd(Z); },
  MULMOD: (a, b, c) => { wr(X, a); wr(Y, b); wr(Z, c); callz(fn(U + 'MulMod'), [Z, X, Y, Z]); return rd(Z); },
  // separate destination, to see that aliasing is not what makes the result right
  MULMODD: (a, b, c) => { wr(X, a); wr(Y, b); wr(Mm, c); wr(Z, 0x1234n); callz(fn(U + 'MulMod'), [Z, X, Y, Mm]); return rd(Z); },
  AND: (a, b) => { wr(X, a); wr(Y, b); callz(fn(U + 'And'), [Y, X, Y]); return rd(Y); },
  OR: (a, b) => { wr(X, a); wr(Y, b); callz(fn(U + 'Or'), [Y, X, Y]); return rd(Y); },
  XOR: (a, b) => { wr(X, a); wr(Y, b); callz(fn(U + 'Xor'), [Y, X, Y]); return rd(Y); },
  LT: (a, b) => { wr(X, a); wr(Y, b); call(fn(U + 'Lt'), [X, Y]); return BigInt(dv.getUint8(SP0 + 24)); },
  GT: (a, b) => { wr(X, a); wr(Y, b); call(fn(U + 'Gt'), [X, Y]); return BigInt(dv.getUint8(SP0 + 24)); },
  SLT: (a, b) => { wr(X, a); wr(Y, b); call(fn(U + 'Slt'), [X, Y]); return BigInt(dv.getUint8(SP0 + 24)); },
  SGT: (a, b) => { wr(X, a); wr(Y, b); call(fn(U + 'Sgt'), [X, Y]); return BigInt(dv.getUint8(SP0 + 24)); },
  EQ: (a, b) => { wr(X, a); wr(Y, b); call(fn(U + 'Eq'), [X, Y]); return BigInt(dv.getUint8(SP0 + 24)); },
  ISZERO: (a) => { wr(X, a); call(fn(U + 'IsZero'), [X]); return BigInt(dv.getUint8(SP0 + 16)); },
  NOT: (a) => { wr(X, a); callz(fn(U + 'Not'), [X, X]); return rd(X); },
  SHL: (a, b) => { if (a >= 256n) return null; wr(Y, b); callz(fn(U + 'Lsh'), [Y, Y, a]); return rd(Y); },
  SHR: (a, b) => { if (a >= 256n) return null; wr(Y, b); callz(fn(U + 'Rsh'), [Y, Y, a]); return rd(Y); },
  SAR: (a, b) => { if (a > 256n) return null; wr(Y, b); callz(fn(U + 'SRsh'), [Y, Y, a]); return rd(Y); },
};
// opcode handlers on a hand-built stack: Stack{data ptr,len,cap}, ScopeContext{Memory,Stack,Contract}
const ST = O + 256, SC = O + 384, PC = O + 448, DATA = O + 512;
const opname = { ADD: 'opAdd', SUB: 'opSub', MUL: 'opMul', DIV: 'opDiv', SDIV: 'opSdiv', MOD: 'opMod', SMOD: 'opSmod', EXP: 'opExp',
  SIGNEXTEND: 'opSignExtend', BYTE: 'opByte', ADDMOD: 'opAddmod', MULMOD: 'opMulmod', LT: 'opLt', GT: 'opGt', SLT: 'opSlt', SGT: 'opSgt',
  EQ: 'opEq', ISZERO: 'opIszero', NOT: 'opNot', SHL: 'opSHL', SHR: 'opSHR', SAR: 'opSAR', AND: 'opAnd', OR: 'opOr', XOR: 'opXor' };
function op(name, ops) {
  const n = ops.length;
  // first operand is the top of the stack, so it is the last element of the data slice
  for (let i = 0; i < n; i++) wr(DATA + 32 * (n - 1 - i), ops[i]);
  dv.setBigUint64(ST, BigInt(DATA), true); dv.setBigUint64(ST + 8, BigInt(n), true); dv.setBigUint64(ST + 16, 1024n, true);
  dv.setBigUint64(SC, 0n, true); dv.setBigUint64(SC + 8, BigInt(ST), true); dv.setBigUint64(SC + 16, 0n, true);
  dv.setBigUint64(PC, 0n, true);
  call(fn(V + opname[name]), [PC, 0, SC]);
  for (let o = 32; o < 72; o += 8) if (dv.getBigUint64(SP0 + o, true) !== 0n) throw new Error(name + ': handler returned data or an error, word at ' + o);
  const len = dv.getBigUint64(ST + 8, true);
  if (len !== 1n) throw new Error(name + ': stack length after handler is ' + len);
  if (dv.getBigUint64(ST, true) !== BigInt(DATA)) throw new Error('stack data pointer moved');
  return rd(DATA);
}
const lines = fs.readFileSync(vecPath, 'utf8').split('\n');
const out = [];
let traps = 0;
for (const line of lines) {
  if (!line) continue;
  const p = line.split(' ');
  const mode = p[0], name = p[1], ops = p.slice(2).map(h => BigInt('0x' + h));
  let r;
  try {
    if (mode === 'L') r = lib[name](...ops); else r = op(name, ops);
  } catch (e) { traps++; out.push('TRAP ' + String(e.message).slice(0, 80)); dv = new DataView(ex.memory.buffer); continue; }
  out.push(r === null ? 'NA' : r.toString(16));
}
fs.writeFileSync(outPath, out.join('\n') + '\n');
console.log(JSON.stringify({ vectors: out.length, traps, memoryPagesBefore: oldPages }));
