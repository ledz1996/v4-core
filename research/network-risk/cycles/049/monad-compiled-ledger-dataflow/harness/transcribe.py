"""Transcription check: does the call/instruction tree recorded by a run of the port (emport.Emitter.root) follow
the C++ text of emitter.cpp?

For every ported method invocation (a Node: name, definition line, children) the checker
  1. looks up the method defined at that line in the C++ (cpptext.Cpp.function) and requires the same name;
  2. builds the structural tree of the C++ body mechanically (cpptext.Cpp.ast): sequences, if / else-if / else
     chains, loops, switch cases, `Cases{}` visitor alternatives, returns; leaves are assembler calls
     (mnemonic, source line) and calls to Emitter methods that emit code (transitively);
  3. requires the node's children -- instructions as (mnemonic, line), nested ported calls by name -- to be exactly
     one path through that tree (cpptext.match).
A port that drops, adds or reorders an instruction or an emitting call inside a method, or tags it with a line whose
C++ statement is a different mnemonic, fails 3.  The mnemonics themselves are never typed in the port: they are read
from the C++ line (emport.Emitter.I), and a failed lookup is reported as a mismatch too.

What it does not check: operand expressions and branch conditions (hand-ported, line-referenced), and the
virtual-stack bookkeeping.

usage (library): Checker(cpp).check(root) -> list of mismatch strings; .coverage() -> assembler call sites of the
ported methods that no run reached.
"""
from cpptext import match, dump


class Checker:
    def __init__(self, cpp):
        self.cpp = cpp
        self.seen = {}
        self.hit = set()            # (line, mnemonic)
        self.fn_hit = {}            # defline -> name
        self.mismatches = []
        self.checked_nodes = 0
        self.distinct = 0

    def sig(self, node):
        return (node.name, node.defline, tuple(c if isinstance(c, tuple) else self.sig(c) for c in node.ch))

    def check(self, root):
        out = []
        for ch in root.ch:
            if isinstance(ch, tuple):
                out.append("instruction %r outside any ported method" % (ch,))
            else:
                out += self._node(ch)
        self.mismatches += [m for m in out if m not in self.mismatches]
        return out

    def _node(self, node):
        s = self.sig(node)
        self.checked_nodes += 1
        if s in self.seen:
            return self.seen[s]
        self.distinct += 1
        out = []
        try:
            d, ast = self.cpp.ast(node.defline)
        except Exception as ex:
            out.append("%s@%d: cannot read the C++ definition: %s" % (node.name, node.defline, ex))
            self.seen[s] = out
            return out
        if d[0] != node.name:
            out.append("%s@%d: the C++ method defined there is %s" % (node.name, node.defline, d[0]))
        self.fn_hit[d[1]] = d[0]
        ev = []
        for c in node.ch:
            if isinstance(c, tuple):
                ev.append(c)
                if not (d[2] <= c[2] <= d[3]):
                    out.append("%s@%d: instruction %s tagged with line %d outside the body %d-%d" % (node.name, node.defline, c[1], c[2], d[2], d[3]))
                self.hit.add((c[2], c[1]))
            else:
                ev.append(("call", c.name))
        if not match(ast, ev):
            out.append("%s@%d: recorded sequence %s is not a path through the C++ body:\n%s" % (
                node.name, node.defline, [(e[1], e[2]) if e[0] == "ins" else "->" + e[1] for e in ev], dump(ast)))
        for c in node.ch:
            if not isinstance(c, tuple):
                out += self._node(c)
        self.seen[s] = out
        return out

    def coverage(self):
        """assembler call sites inside the ported methods that no run emitted"""
        miss = []
        for d in self.cpp.defs:
            if d[1] not in self.fn_hit:
                continue
            for line in range(d[2], d[3] + 1):
                for mn in self.cpp.ins_on(line):
                    if (line, mn) not in self.hit:
                        miss.append((d[0], line, mn, self.cpp.raw[line - 1].strip()))
        return miss

    def summary(self):
        return dict(node_checks=self.checked_nodes, distinct_node_shapes=self.distinct, ported_methods_reached=len(self.fn_hit),
                    instruction_sites_hit=len(self.hit), mismatches=len(self.mismatches))
