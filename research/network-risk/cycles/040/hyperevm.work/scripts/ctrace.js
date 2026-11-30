{
 o: [], d: -1, p: 0, pd: 0, pm: false, a: '',
 PM: '0x12d4fd9c5dedd00ab8a0bce2cf0167bbf94b6b1f',
 h: function(x) { return x.toString(16); },
 step: function(log, db) {
  var op = log.op.toNumber(), dep = log.getDepth(), st = log.stack, o = this.o;
  if (this.p) { if (dep == this.pd) o.push('=' + st.peek(0).toString(16)); this.p = 0; }
  if (dep != this.d) { this.a = toHex(log.contract.getAddress()); this.pm = (this.a == this.PM); o.push('@' + dep + ':' + this.a); this.d = dep; }
  var s = op.toString(16);
  if (op >= 0x50 && op <= 0x5e) {
   if (op == 0x51 || op == 0x52 || op == 0x53) s += '(' + st.peek(0).toString(16) + ')';
   else if (op == 0x54 || op == 0x5c) { s += '(' + log.getPC() + ',' + st.peek(0).toString(16) + ')'; this.p = 1; this.pd = dep; }
   else if (op == 0x55 || op == 0x5d) s += '(' + log.getPC() + ',' + st.peek(0).toString(16) + ',' + st.peek(1).toString(16) + ')';
   else if (op == 0x5e) s += '(' + st.peek(0).toString(16) + ',' + st.peek(1).toString(16) + ',' + st.peek(2).toString(16) + ')';
  } else if (op == 0x20) {
   var off = st.peek(0), len = st.peek(1);
   s += '(' + off.toString(16) + ',' + len.toString(16);
   if (this.pm && len.valueOf() <= 192) s += ',' + toHex(log.memory.slice(parseInt(off.toString(10)), parseInt(off.toString(10)) + parseInt(len.toString(10))));
   s += ')';
  } else if (op == 0x35) s += '(' + st.peek(0).toString(16) + ')';
  else if (op == 0x37 || op == 0x39 || op == 0x3e) s += '(' + st.peek(0).toString(16) + ',' + st.peek(1).toString(16) + ',' + st.peek(2).toString(16) + ')';
  else if (op == 0x3c) s += '(' + st.peek(1).toString(16) + ',' + st.peek(2).toString(16) + ',' + st.peek(3).toString(16) + ')';
  else if (op >= 0xa0 && op <= 0xa4) { s += '(' + log.getPC() + ',' + st.peek(0).toString(16) + ',' + st.peek(1).toString(16); if (op > 0xa0) s += ',' + st.peek(2).toString(16); s += ')'; }
  else if (op == 0xf1 || op == 0xf2) s += '(' + st.peek(1).toString(16) + ',' + st.peek(3).toString(16) + ',' + st.peek(4).toString(16) + ',' + st.peek(5).toString(16) + ',' + st.peek(6).toString(16) + ',' + st.peek(2).toString(16) + ')';
  else if (op == 0xf4 || op == 0xfa) s += '(' + st.peek(1).toString(16) + ',' + st.peek(2).toString(16) + ',' + st.peek(3).toString(16) + ',' + st.peek(4).toString(16) + ',' + st.peek(5).toString(16) + ')';
  else if (op == 0xf3 || op == 0xfd) s += '(' + st.peek(0).toString(16) + ',' + st.peek(1).toString(16) + ')';
  else if (op == 0xf0) s += '(' + st.peek(1).toString(16) + ',' + st.peek(2).toString(16) + ')';
  else if (op == 0xf5) s += '(' + st.peek(1).toString(16) + ',' + st.peek(2).toString(16) + ')';
  else if (op == 0x57) s += '(' + log.getPC() + ',' + (st.peek(1).toString(16) == '0' ? 0 : 1) + ')';
  o.push(s);
 },
 enter: function(f) { this.o.push('>' + f.getType() + ':' + toHex(f.getTo()) + ':' + f.getInput().length); },
 exit: function(r) { var e = r.getError(); this.o.push('<' + r.getOutput().length + ':' + (e ? 1 : 0)); this.d = -1; },
 fault: function(log, db) { this.o.push('!'); },
 result: function(ctx, db) { return this.o.join(' '); }
}
