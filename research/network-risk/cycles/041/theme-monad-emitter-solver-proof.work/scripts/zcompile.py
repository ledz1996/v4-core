"""Cycle 41. Turn z3 bit vector / boolean terms into one Python function, so that the terms the translator built can be
evaluated on 100,000 operand sets. Common subterms are computed once. Unknown operators raise. The result is checked
against z3's own evaluation (substitute and simplify) on a subset by nat41.py, so this file is not the only evaluator.
Arrays: an array variable is a Python callable in the environment; Store makes a new callable."""
import z3

K = z3


def compile_terms(terms):
    """terms: list of z3 expressions. Returns f(env) -> list of ints / bools, and the set of variable names used."""
    lines = []; names = {}; seen = {}; varnames = set()

    def w(e):
        key = e.get_id()
        if key in seen: return seen[key][0]
        code = gen(e)
        nm = 't%d' % len(seen)
        lines.append('    %s = %s' % (nm, code)); seen[key] = (nm, e)      # the reference keeps the id from being reused
        return nm

    def mask(e): return (1 << e.size()) - 1

    def signed(x, n): return '(%s - %d if %s >> %d else %s)' % (x, 1 << n, x, n - 1, x)

    def gen(e):
        if z3.is_bv_value(e): return str(e.as_long())
        if z3.is_true(e): return 'True'
        if z3.is_false(e): return 'False'
        d = e.decl(); k = d.kind(); ch = e.children()
        if k == K.Z3_OP_UNINTERPRETED:
            if not ch:
                varnames.add(d.name()); return 'env[%r]' % d.name()
            a = [w(c) for c in ch]
            if d.name() == 'MULF': return '((%s * %s) & %d)' % (a[0], a[1], (1 << 256) - 1)
            if d.name() == 'MULMODF': return '((%s * %s) %% %s if %s else 0)' % (a[0], a[1], a[2], a[2])
            if d.name() == 'DIVF': return '(%s // %s if %s else 0)' % (a[0], a[1], a[1])
            raise NotImplementedError('function ' + d.name())
        a = [w(c) for c in ch]
        if k == K.Z3_OP_BADD: return '((%s) & %d)' % (' + '.join(a), mask(e))
        if k == K.Z3_OP_BMUL: return '((%s) & %d)' % (' * '.join(a), mask(e))
        if k == K.Z3_OP_BSUB: return '((%s) & %d)' % (' - '.join(a), mask(e))
        if k == K.Z3_OP_BNEG: return '((-%s) & %d)' % (a[0], mask(e))
        if k == K.Z3_OP_BAND: return '(%s)' % ' & '.join(a)
        if k == K.Z3_OP_BOR: return '(%s)' % ' | '.join(a)
        if k == K.Z3_OP_BXOR: return '(%s)' % ' ^ '.join(a)
        if k == K.Z3_OP_BNOT: return '(%s ^ %d)' % (a[0], mask(e))
        if k == K.Z3_OP_CONCAT:
            out = a[0]
            for c, x in zip(ch[1:], a[1:]): out = '((%s << %d) | %s)' % (out, c.size(), x)
            return out
        if k == K.Z3_OP_EXTRACT:
            hi, lo = e.params(); return '((%s >> %d) & %d)' % (a[0], lo, (1 << (hi - lo + 1)) - 1)
        if k == K.Z3_OP_ZERO_EXT: return a[0]
        if k == K.Z3_OP_SIGN_EXT:
            n = ch[0].size(); return '(%s & %d)' % (signed(a[0], n), mask(e))
        if k == K.Z3_OP_BSHL: return '((%s << %s) & %d if %s < %d else 0)' % (a[0], a[1], mask(e), a[1], e.size())
        if k == K.Z3_OP_BLSHR: return '(%s >> %s if %s < %d else 0)' % (a[0], a[1], a[1], e.size())
        if k == K.Z3_OP_BASHR:
            n = e.size(); return '((%s >> min(%s, %d)) & %d)' % (signed(a[0], n), a[1], n, mask(e))
        if k in (K.Z3_OP_BUDIV, K.Z3_OP_BUDIV_I): return '(%s // %s if %s else %d)' % (a[0], a[1], a[1], mask(e))
        if k in (K.Z3_OP_BUREM, K.Z3_OP_BUREM_I): return '(%s %% %s if %s else %s)' % (a[0], a[1], a[1], a[0])
        if k == K.Z3_OP_ULT: return '(%s < %s)' % (a[0], a[1])
        if k == K.Z3_OP_ULEQ: return '(%s <= %s)' % (a[0], a[1])
        if k == K.Z3_OP_UGT: return '(%s > %s)' % (a[0], a[1])
        if k == K.Z3_OP_UGEQ: return '(%s >= %s)' % (a[0], a[1])
        if k in (K.Z3_OP_SLT, K.Z3_OP_SLEQ, K.Z3_OP_SGT, K.Z3_OP_SGEQ):
            n = ch[0].size(); op = {K.Z3_OP_SLT: '<', K.Z3_OP_SLEQ: '<=', K.Z3_OP_SGT: '>', K.Z3_OP_SGEQ: '>='}[k]
            return '(%s %s %s)' % (signed(a[0], n), op, signed(a[1], n))
        if k == K.Z3_OP_EQ: return '(%s == %s)' % (a[0], a[1])
        if k == K.Z3_OP_DISTINCT:
            assert len(a) == 2; return '(%s != %s)' % (a[0], a[1])
        if k == K.Z3_OP_ITE: return '(%s if %s else %s)' % (a[1], a[0], a[2])
        if k == K.Z3_OP_AND: return '(%s)' % ' and '.join(a) if a else 'True'
        if k == K.Z3_OP_OR: return '(%s)' % ' or '.join(a) if a else 'False'
        if k == K.Z3_OP_NOT: return '(not %s)' % a[0]
        if k == K.Z3_OP_XOR: return '(%s != %s)' % (a[0], a[1])
        if k == K.Z3_OP_IMPLIES: return '((not %s) or %s)' % (a[0], a[1])
        if k == K.Z3_OP_SELECT: return '%s(%s)' % (a[0], a[1])
        if k == K.Z3_OP_STORE: return '(lambda k, _a=%s, _k=%s, _v=%s: _v if k == _k else _a(k))' % (a[0], a[1], a[2])
        if k == K.Z3_OP_BCOMP: return '(1 if %s == %s else 0)' % (a[0], a[1])
        raise NotImplementedError('operator %s (%d)' % (d.name(), k))

    keep = [z3.simplify(t) for t in terms]
    outs = [w(t) for t in keep]
    src = 'def f(env):\n' + '\n'.join(lines) + '\n    return [%s]\n' % ', '.join(outs)
    g = {}
    exec(src, g)
    return g['f'], varnames
