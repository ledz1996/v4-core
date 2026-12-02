"""Mechanical reading of the Monad emitter C++ text (category/vm/compiler/ir/x86/emitter.cpp at 2690448babbf).

Nothing in here is ported by hand.  It provides
  * mn(line, k)          the k-th assembler mnemonic emitted on a source line (`as_.xxx(` or `em_->as_.xxx(`), or the
                         member-pointer table name for `(as_.*GG[instr_ix++])(`;
  * macro_use(line)      the (i0, i1) / (i, v) arguments of the GENERAL_BIN_INSTR / AVX_OR_GENERAL_BIN_INSTR macro
                         invocation on a line, and table(kind, args) -> the per-index mnemonic arrays read from the
                         macro definitions and the template parameter lists;
  * function(defline)    the name and body range of the Emitter method defined at a line;
  * ast(defline)         a structural tree of that body: sequence / if-chain / loop / alternatives / return, whose
                         leaves are assembler calls and calls to *emitting* Emitter methods (methods whose body,
                         transitively, contains an assembler call);
  * match(tree, events)  whether a recorded event sequence is one path through that tree.
"""
import re, sys

INS_RE = re.compile(r"(?:em_->)?as_\.(\w+)\(|\(as_\.\*(\w+)(?:\[instr_ix\+\+\])?\)\(")


class Cpp:
    def __init__(self, path):
        self.path = path
        self.raw = open(path).read().split("\n")
        self.lines = [self._strip(l) for l in self.raw]
        self._defs()
        self._emitting()
        self._asts = {}

    @staticmethod
    def _strip(l):
        l = re.sub(r'"(?:[^"\\]|\\.)*"', '""', l)
        i = l.find("//")
        return l if i < 0 else l[:i]

    # ------------------------------------------------------------------ assembler calls on a line
    def ins_on(self, line):
        out = []
        for m in INS_RE.finditer(self.lines[line - 1]):
            name = m.group(1) or ("*" + m.group(2))
            if name in ("newLabel", "newNamedLabel", "bind", "align", "embed", "embedInt32", "embedLabelDelta", "section",
                        "addDiagnosticOptions"):
                continue
            out.append(name.rstrip("_") if not name.startswith("*") else name)
        return out

    def mn(self, line, k=0):
        ins = self.ins_on(line)
        if k >= len(ins):
            raise KeyError("no assembler call #%d on line %d of %s: %r" % (k, line, self.path, self.raw[line - 1].strip()))
        return ins[k]

    # ------------------------------------------------------------------ macros
    def macro_use(self, line):
        txt = " ".join(self.lines[line - 1:line + 1])
        m = re.search(r"\b(GENERAL_BIN_INSTR|AVX_OR_GENERAL_BIN_INSTR)\((\w+),\s*(\w+)\)", txt)
        if not m:
            raise KeyError("no bin-instr macro on line %d" % line)
        return m.group(1), (m.group(2), m.group(3))

    def table(self, macro, args):
        """mnemonic arrays {GG,GM,GI,MG,MI[,VV,VM]} of a macro invocation, from the #define text"""
        start = next(i for i, l in enumerate(self.raw) if l.startswith("#define %s(" % macro))
        params = re.match(r"#define %s\((\w+),\s*(\w+)\)" % macro, self.raw[start]).groups()
        body = []
        i = start
        while self.raw[i].rstrip().endswith("\\"):
            body.append(self.raw[i].rstrip()[:-1])
            i += 1
        body.append(self.raw[i])
        text = " ".join(body[1:] if len(body) > 1 else body)
        fn = re.match(r"\s*(\w+)<", text).group(1)
        groups = re.findall(r"\{([^{}]*)\}|&x86::Assembler::(\w+)(?=\s*[,>])", text[text.index("<"):])
        arrays = []
        for arr, single in groups:
            if arr:
                arrays.append([a.strip().replace("&x86::Assembler::", "") for a in arr.split(",")])
            elif single:
                arrays.append([single])
        sub = dict(zip(params, args))
        arrays = [[sub.get(x, x).rstrip("_") for x in a] for a in arrays]
        # template parameter names of the target function, in order
        d = next(l for l in self.defs if l[0] == fn)
        k = d[1] - 1
        while "template <" not in self.raw[k]:
            k -= 1
        tmpl = " ".join(self.lines[k:d[1]])
        names = re.findall(r">\s*(\w+)\s*[,>]", tmpl[tmpl.index("template <"):])
        names = [n for n in names if n.isupper()]
        assert len(names) == len(arrays), (names, arrays)
        return fn, dict(zip(names, arrays))

    # ------------------------------------------------------------------ method definitions
    def _defs(self):
        self.defs = []          # (name, first line of signature, body open line, body close line)
        n = len(self.lines)
        i = 0
        while i < n:
            l = self.lines[i]
            m = re.search(r"\bEmitter::(?:RuntimeImpl::)?(~?\w+)\(", l)
            if m and (l.startswith("    ") and not l.startswith("     ")) and "::Error::" not in l:
                # signature may have started on an earlier line (return type); find the body
                j = i
                while j < n and self.lines[j].rstrip() != "    {":
                    if self.lines[j].rstrip().endswith(";") and not self.lines[j].startswith("        "):
                        break
                    j += 1
                if j < n and self.lines[j].rstrip() == "    {":
                    k = j + 1
                    while self.lines[k].rstrip() != "    }":
                        k += 1
                    sig = i
                    while sig > 0 and self.lines[sig - 1].strip() and not self.lines[sig - 1].strip().endswith((";", "}", "{")) \
                            and not self.lines[sig - 1].strip().startswith("#"):
                        sig -= 1
                    self.defs.append((m.group(1), i + 1, j + 1, k + 1, sig + 1))
                    i = k
            i += 1
        self.names = {d[0] for d in self.defs}

    def function(self, defline):
        for d in self.defs:
            if d[4] <= defline <= d[2]:
                return d
        raise KeyError("no Emitter method defined at line %d" % defline)

    def body_text(self, d):
        return "\n".join(self.lines[d[2] - 1:d[3]])

    CALL_RE = None

    def _calls_in(self, text):
        out = set()
        for m in re.finditer(r"(?<![\w.>:])(\w+)(?:<[^;(){}]*?>)?\(", text):
            if m.group(1) in self.names:
                out.add(m.group(1))
        for m in re.finditer(r"(?:em_->|\brt\.)(\w+)(?:<[^;(){}]*?>)?\(", text):
            if m.group(1) in self.names:
                out.add(m.group(1))
        if "GENERAL_BIN_INSTR(" in text:
            out.add("general_bin_instr")
        if "AVX_OR_GENERAL_BIN_INSTR(" in text:
            out.add("avx_or_general_bin_instr")
        return out

    def _emitting(self):
        direct, calls = {}, {}
        for d in self.defs:
            t = self.body_text(d)
            direct[d[0]] = direct.get(d[0], False) or bool(INS_RE.search(t) and any(self.ins_on(k) for k in range(d[2], d[3] + 1)))
            calls.setdefault(d[0], set()).update(self._calls_in(t))
        emitting = {n for n, v in direct.items() if v}
        changed = True
        while changed:
            changed = False
            for n, cs in calls.items():
                if n not in emitting and cs & emitting:
                    emitting.add(n)
                    changed = True
        self.emitting = emitting

    # ------------------------------------------------------------------ structural tree of a body
    def ast(self, defline):
        d = self.function(defline)
        if d[1] not in self._asts:
            text = "\n".join(self.lines[d[2] - 1:d[3]])
            p = _Parser(self, text, d[2])
            self._asts[d[1]] = p.block_at(text.index("{"))
        return d, self._asts[d[1]]


class _Parser:
    def __init__(self, cpp, text, first_line):
        self.c, self.t, self.l0 = cpp, text, first_line

    def line(self, pos):
        return self.l0 + self.t.count("\n", 0, pos)

    def close(self, i, o="{", c="}"):
        depth = 0
        while True:
            ch = self.t[i]
            if ch == o:
                depth += 1
            elif ch == c:
                depth -= 1
                if depth == 0:
                    return i
            i += 1

    def ws(self, i):
        while i < len(self.t) and self.t[i].isspace():
            i += 1
        return i

    def events(self, a, b):
        """assembler calls and emitting-method calls in text[a:b], inner calls (arguments) first"""
        t = self.t
        found = []
        pat = re.compile(r"(?:em_->)?as_\.(\w+)\(|\(as_\.\*(\w+)(?:\[instr_ix\+\+\])?\)\(|"
                         r"\b(?P<mac>GENERAL_BIN_INSTR|AVX_OR_GENERAL_BIN_INSTR)\(\w+,\s*\w+\)\s*\(|"
                         r"(?:(?<![\w.>:])|em_->|\brt\.)(?P<fn>\w+)(?:<[^;(){}]*?>)?\(")
        for m in pat.finditer(t, a, b):
            if m.group(1) or m.group(2):
                name = m.group(1) or ("*" + m.group(2))
                if name in ("newLabel", "newNamedLabel", "bind", "align"):
                    continue
                ev = ("ins", name.rstrip("_") if not name.startswith("*") else name, self.line(m.start()))
            elif m.group("mac"):
                ev = ("call", "general_bin_instr" if m.group("mac") == "GENERAL_BIN_INSTR" else "avx_or_general_bin_instr", self.line(m.start()))
            else:
                if m.group("fn") not in self.c.emitting:
                    continue
                if t[m.start() - 2:m.start()] == "::" :
                    continue
                ev = ("call", m.group("fn"), self.line(m.start()))
            end = self.close(m.end() - 1, "(", ")")
            found.append((m.start(), end, ev))
        # order: a call is evaluated after the events inside its argument list
        found.sort(key=lambda f: (f[1], -f[0]))
        return [f[2] for f in found]

    def lambdas(self, a, b):
        """(start of '[', body open, body close) of lambda expressions in text[a:b] (top level only)"""
        out = []
        i = a
        while i < b:
            m = re.compile(r"\[[^\[\]]*\]\s*(\([^()]*(?:\([^()]*\)[^()]*)*\))?\s*(->\s*[\w:<>\(\), ]+?)?\s*\{").search(self.t, i, b)
            if not m:
                break
            o = m.end() - 1
            c = self.close(o)
            out.append((m.start(), o, c))
            i = c + 1
        return out

    def block_at(self, o):
        """o: index of '{'.  returns ('seq', [...])"""
        c = self.close(o)
        return ("seq", self.stmts(o + 1, c))

    def stmts(self, i, end):
        out = []
        t = self.t
        while True:
            i = self.ws(i)
            if i >= end:
                return out
            m = re.compile(r"(if\s+constexpr|if|for|while|switch|else|return|do)\b").match(t, i)
            kw = m.group(1) if m else None
            if kw and kw.startswith("if"):
                branches = []
                has_else = False
                first = True
                while True:
                    p = t.index("(", i)
                    pc = self.close(p, "(", ")")
                    ev = self.events(p, pc)
                    if ev:
                        assert first, "events in else-if condition at line %d" % self.line(p)
                        out.extend(ev)
                    first = False
                    o = self.ws(pc + 1)
                    assert t[o] == "{", "if without braces at line %d" % self.line(o)
                    c = self.close(o)
                    branches.append(("seq", self.stmts(o + 1, c)))
                    j = self.ws(c + 1)
                    if t.startswith("else", j) and not t[j + 4].isalnum():
                        j = self.ws(j + 4)
                        if re.compile(r"if\b").match(t, j):
                            i = j
                            continue
                        assert t[j] == "{"
                        c2 = self.close(j)
                        branches.append(("seq", self.stmts(j + 1, c2)))
                        has_else = True
                        i = c2 + 1
                    else:
                        i = c + 1
                    break
                out.append(("alt", branches, not has_else))
            elif kw in ("for", "while"):
                p = t.index("(", i)
                pc = self.close(p, "(", ")")
                hdr = self.events(p, pc)
                o = self.ws(pc + 1)
                assert t[o] == "{", "loop without braces at line %d" % self.line(o)
                c = self.close(o)
                body = self.stmts(o + 1, c)
                if hdr:
                    # events of the loop header (condition / range expression) run before the body
                    if kw == "for" and ":" in t[p:pc]:
                        out.extend(hdr)
                    else:
                        body = hdr + body
                out.append(("loop", ("seq", body)))
                i = c + 1
            elif kw == "switch":
                p = t.index("(", i)
                pc = self.close(p, "(", ")")
                o = self.ws(pc + 1)
                c = self.close(o)
                # split at case / default labels
                labels = [m2.end() for m2 in re.compile(r"\b(?:case\s+[\w:]+|default)\s*:").finditer(t, o + 1, c)
                          if self._depth(o + 1, m2.start()) == 0]
                segs = []
                for k, s in enumerate(labels):
                    e = c
                    for m2 in re.compile(r"\b(?:case\s+[\w:]+|default)\s*:").finditer(t, s, c):
                        if self._depth(o + 1, m2.start()) == 0:
                            e = m2.start()
                            break
                    segs.append(("seq", self.stmts(s, e)))
                out.append(("alt", segs, False))
                i = c + 1
            elif kw == "return":
                e = self.semi(i)
                out.extend(self.expr(i, e))
                out.append(("return",))
                i = e + 1
            elif t[i] == "{":
                c = self.close(i)
                out.append(("seq", self.stmts(i + 1, c)))
                i = c + 1
            elif t.startswith("break;", i) or t.startswith("continue;", i):
                i = t.index(";", i) + 1
            else:
                e = self.semi(i)
                out.extend(self.expr(i, e))
                i = e + 1

    def _depth(self, a, b):
        d = 0
        for ch in self.t[a:b]:
            if ch == "{":
                d += 1
            elif ch == "}":
                d -= 1
        return d

    def semi(self, i):
        depth = 0
        t = self.t
        while True:
            ch = t[i]
            if ch in "({[":
                depth += 1
            elif ch in ")}]":
                depth -= 1
            elif ch == ";" and depth == 0:
                return i
            i += 1

    def expr(self, a, b):
        """events of an expression statement.  Lambdas inside `Cases{` are alternatives run in place; any other
        lambda must be free of events."""
        lam = self.lambdas(a, b)
        if not lam:
            return self.events(a, b)
        cases = "Cases{" in self.t[a:b]
        out = []
        pos = a
        alts = []
        for s, o, c in lam:
            body = ("seq", self.stmts(o + 1, c))
            if cases:
                alts.append(body)
            else:
                assert not _has_events(body), "lambda with events outside Cases{} at line %d" % self.line(s)
        if cases:
            first, last = lam[0][0], lam[-1][2]
            out.extend(self.events(a, first))
            out.append(("alt", alts, False))
            out.extend(self.events(last + 1, b))
            return out
        # lambdas without events: remove their text ranges
        for s, o, c in lam:
            out.extend(self.events(pos, s))
            pos = c + 1
        out.extend(self.events(pos, b))
        return out


def _has_events(node):
    if node[0] in ("ins", "call"):
        return True
    if node[0] == "seq":
        return any(_has_events(n) for n in node[1])
    if node[0] == "alt":
        return any(_has_events(n) for n in node[1])
    if node[0] == "loop":
        return _has_events(node[1])
    return False


def match(node, ev):
    """ev: list of ('ins', mnemonic, line) / ('call', name).  True when ev is exactly one path through node."""
    n = len(ev)

    def m(node, i):
        """set of (position, returned)"""
        k = node[0]
        if k == "ins":
            if i < n and ev[i][0] == "ins" and ev[i][1] == node[1] and ev[i][2] == node[2]:
                return {(i + 1, False)}
            return set()
        if k == "call":
            if i < n and ev[i][0] == "call" and ev[i][1] == node[1]:
                return {(i + 1, False)}
            return set()
        if k == "return":
            return {(i, True)}
        if k == "seq":
            cur = {(i, False)}
            for ch in node[1]:
                nxt = set()
                for p, r in cur:
                    if r:
                        nxt.add((p, True))
                    else:
                        nxt |= m(ch, p)
                cur = nxt
                if not cur:
                    break
            return cur
        if k == "alt":
            res = set()
            for br in node[1]:
                res |= m(br, i)
            if node[2]:
                res.add((i, False))
            return res
        if k == "loop":
            res = {(i, False)}
            frontier = {i}
            while frontier:
                nf = set()
                for p in frontier:
                    for q, r in m(node[1], p):
                        if (q, r) not in res:
                            res.add((q, r))
                            if not r and q != p:
                                nf.add(q)
                frontier = nf
            return res
        raise AssertionError(k)

    return any(p == n for p, _ in m(node, 0))


def dump(node, ind=0):
    pad = "  " * ind
    if node[0] == "ins":
        return "%s%s @%d\n" % (pad, node[1], node[2])
    if node[0] == "call":
        return "%s-> %s @%d\n" % (pad, node[1], node[2])
    if node[0] == "return":
        return pad + "return\n"
    if node[0] == "seq":
        return "".join(dump(c, ind) for c in node[1])
    if node[0] == "alt":
        s = ""
        for k, b in enumerate(node[1]):
            s += "%salt %d%s:\n" % (pad, k, " (optional)" if node[2] else "") + dump(b, ind + 1)
        return s
    if node[0] == "loop":
        return pad + "loop:\n" + dump(node[1], ind + 1)


if __name__ == "__main__":
    c = Cpp(sys.argv[1])
    if len(sys.argv) > 2:
        d, a = c.ast(int(sys.argv[2]))
        print(d)
        print(dump(a))
    else:
        print(len(c.defs), "definitions;", len(c.emitting), "emitting methods")
        print(sorted(c.emitting))
