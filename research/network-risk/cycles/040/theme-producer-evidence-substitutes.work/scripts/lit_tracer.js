{
  // Literal-provenance tracer (cycle 40). Read-only. For every MULMOD it reports whether each operand (a = top, b = second,
  // N = third) was produced by a PUSH (or folded from PUSH values) and whether that happened in the current basic block.
  // A shadow stack per call frame mirrors the EVM stack. Tags: [value, pushPc or -1, strictEpoch, extEpoch].
  // FAULTPUSH13 (replaced by the driver with true or false; the name is historical) plants a fault: PUSH32 is tagged as an unknown stack operand.
  fr: [], m: {}, ad: {}, n: 0, resync: 0, mism: 0, chk: 0,
  T: 1n << 256n, MASK: (1n << 256n) - 1n, plant: FAULTPUSH13, pend: null,
  pp: function (op) {
    if (op == 0x08 || op == 0x09) return 31;
    if ((op >= 0x01 && op <= 0x07) || op == 0x0a || op == 0x0b || (op >= 0x10 && op <= 0x14) || (op >= 0x16 && op <= 0x18) || (op >= 0x1a && op <= 0x1d) || op == 0x20) return 21;
    if (op == 0x15 || op == 0x19 || op == 0x1e || op == 0x31 || op == 0x35 || op == 0x3b || op == 0x3f || op == 0x40 || op == 0x49 || op == 0x51 || op == 0x54 || op == 0x5c) return 11;
    if (op == 0x30 || (op >= 0x32 && op <= 0x34) || op == 0x36 || op == 0x38 || op == 0x3a || op == 0x3d || (op >= 0x41 && op <= 0x48) || op == 0x4a || op == 0x58 || op == 0x59 || op == 0x5a) return 1;
    if (op == 0x00 || op == 0x5b || op == 0xfe) return 0;
    if (op == 0x37 || op == 0x39 || op == 0x3e || op == 0x5e) return 30;
    if (op == 0x3c) return 40;
    if (op == 0x50 || op == 0x56 || op == 0xff) return 10;
    if (op == 0x52 || op == 0x53 || op == 0x55 || op == 0x57 || op == 0x5d || op == 0xf3 || op == 0xfd) return 20;
    if (op >= 0xa0 && op <= 0xa4) return (op - 0xa0 + 2) * 10;
    if (op == 0xf0) return 31;
    if (op == 0xf1 || op == 0xf2) return 71;
    if (op == 0xf4 || op == 0xfa) return 61;
    if (op == 0xf5) return 41;
    return -1;
  },
  fold: function (op, x, y) {
    var M = this.MASK;
    switch (op) {
      case 0x01: return (x + y) & M;
      case 0x02: return (x * y) & M;
      case 0x03: return (x - y) & M;
      case 0x04: return y == 0n ? 0n : x / y;
      case 0x06: return y == 0n ? 0n : x % y;
      case 0x0a: var r = 1n, b = x, e = y; while (e > 0n) { if (e & 1n) r = (r * b) & M; b = (b * b) & M; e >>= 1n; } return r;
      case 0x10: return x < y ? 1n : 0n;
      case 0x11: return x > y ? 1n : 0n;
      case 0x14: return x == y ? 1n : 0n;
      case 0x15: return x == 0n ? 1n : 0n;
      case 0x16: return x & y;
      case 0x17: return x | y;
      case 0x18: return x ^ y;
      case 0x19: return M ^ x;
      case 0x1b: return x < 256n ? (y << x) & M : 0n;
      case 0x1c: return x < 256n ? y >> x : 0n;
    }
    return null;
  },
  step: function (log, db) {
    var d = log.getDepth();
    var fr = this.fr;
    while (fr.length > d) fr.pop();
    var f = fr[d - 1];
    if (!f) {
      while (fr.length < d - 1) fr.push({ s: [], es: 0, ee: 0, a: '' });
      f = { s: [], es: 0, ee: 0, a: (d > 1 && this.pend) ? this.pend : toHex(log.contract.getAddress()) };
      this.pend = null;
      fr.push(f);
      this.ad[f.a] = (this.ad[f.a] || 0) + 1;
    }
    var s = f.s, op = log.op.toNumber(), L = log.stack.length();
    this.n++;
    if (s.length != L) { this.resync++; s.length = 0; for (var i = 0; i < L; i++) s.push(null); }
    if (L > 0 && s[L - 1] !== null) {
      var tp = s[L - 1];
      if (tp[0] === 'P') { s[L - 1] = (this.plant && tp[4] == 0x7f) ? null : [log.stack.peek(0), tp[1], tp[2], tp[3]]; }
      else { this.chk++; if (log.stack.peek(0) != tp[0]) { this.mism++; s[L - 1] = null; } }
    }
    if (op == 0x5b) { f.es++; f.ee++; return; }
    if (op == 0x5f) { s.push([0n, log.getPC(), f.es, f.ee]); return; }
    if (op >= 0x60 && op <= 0x7f) {
      // the pushed value is not on the stack yet; the tag is completed at the next step of this frame, where it is on top
      s.push(['P', log.getPC(), f.es, f.ee, op]); return;
    }
    if (op >= 0x80 && op <= 0x8f) { var k = op - 0x7f; var t = s[L - k]; s.push(t === undefined ? null : t); return; }
    if (op >= 0x90 && op <= 0x9f) { var k2 = op - 0x8f; var x = s[L - 1]; s[L - 1] = s[L - 1 - k2]; s[L - 1 - k2] = x; return; }
    var pq = this.pp(op);
    if (pq < 0) { return; }
    var p = (pq - pq % 10) / 10, q = pq % 10;
    if (op == 0x09) {
      var a = log.stack.peek(0), b = log.stack.peek(1), N = log.stack.peek(2);
      var wide = a * b >= this.T ? 1 : 0;
      var cls = '';
      for (var j = 0; j < 3; j++) {
        var tg = s[L - 1 - j];
        // 0 = stack operand, 1 = PUSH elsewhere in the frame, 2 = extended block literal, 3 = strict block literal; +4 when folded, not a single PUSH
        var c = 0;
        if (tg !== null) { c = tg[2] == f.es ? 3 : (tg[3] == f.ee ? 2 : 1); if (tg[1] < 0) c += 4; }
        cls += c;
      }
      var key = f.a + ':' + log.getPC() + ':' + wide + ':' + cls;
      var v = this.m[key];
      if (v) v[0]++; else this.m[key] = [1, a.toString(16), b.toString(16), N.toString(16)];
    }
    var res = null;
    if (q == 1 && (p == 1 || p == 2) && (op <= 0x1c) && op != 0x05 && op != 0x07 && op != 0x0b && op != 0x12 && op != 0x13 && op != 0x1a) {
      var t0 = s[L - 1], t1 = p == 2 ? s[L - 2] : 0;
      if (t0 !== null && t1 !== null) {
        var fv = this.fold(op, t0[0], p == 2 ? t1[0] : 0n);
        if (fv !== null) {
          var inS = t0[2] == f.es && (p == 1 || t1[2] == f.es), inE = t0[3] == f.ee && (p == 1 || t1[3] == f.ee);
          res = [fv, -1, inS ? f.es : -2, inE ? f.ee : -2];
        }
      }
    }
    for (var z = 0; z < p; z++) s.pop();
    if (q) s.push(res);
    if (op == 0x56 || op == 0x57) { f.es++; if (op == 0x56) f.ee++; }
  },
  enter: function (frame) { this.pend = toHex(frame.getTo()); },
  exit: function (res) {},
  fault: function (log, db) {},
  result: function (ctx, db) { return { n: this.n, resync: this.resync, mism: this.mism, chk: this.chk, m: this.m, ad: this.ad }; }
}
