# z3 operand generation for the first iteration of udivremKnuth at the src/ sites.
# Each query asks for operands that satisfy (1) the branch predicate on the normalised limbs and
# (2) the reachability constraint of the site ("form"). Results are appended to results/z3_knuth.jsonl.
# usage: python3 gen_knuth_z3.py <seed> <timeout_ms> <out.jsonl> [filter]
import sys, os, json, random, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from z3 import *
import z3knuth
import u256go as G

SEED = int(sys.argv[1]); TMO = int(sys.argv[2]); OUT = sys.argv[3]
FILT = sys.argv[4] if len(sys.argv) > 4 else ''
rnd = random.Random(SEED)
MIN_SQRT_PRICE = 4295128739
MAX_SQRT_PRICE = 1461446703485210103287273052203988822378723970342
B = 1 << 64


def bv(v, w):
    return BitVecVal(v, w)


def limbs_of(expr, count):
    return [Extract(64 * i + 63, 64 * i, expr) for i in range(count)]


def query(n, s, ulen, pred, form, extra=None, hints=True):
    """ulen: number of significant limbs of the numerator X (un has ulen+1 limbs).
    first iteration window = un[ulen], ..., un[ulen-n]."""
    m = z3knuth.step(n, 64)
    sol = Solver()
    sol.set('timeout', TMO)
    sol.set('random_seed', rnd.randint(1, 1 << 30))
    cons = [m['pre']]
    # predicate
    if pred == 'dec_noback':
        cons += [m['corr'], Not(m['need_back'])]
    elif pred == 'dec_back':
        cons += [m['corr'], m['need_back']]
    elif pred == 'keep_back':
        cons += [Not(m['overflow']), Not(m['corr']), m['need_back']]
    else:
        raise ValueError(pred)
    W = 64 * 9
    # divisor: dn = d << s, low s bits of dn zero
    DN = ZeroExt(256 - 64 * n, m['D'])
    if s:
        cons.append(Extract(s - 1, 0, m['d'][0]) == 0)
    dval = LShR(DN, s)
    meta = {}
    X = None
    if form == 'DIV_free':            # divRoundingUp(x, A): UnsafeMath L131 reached from SqrtPriceMath L208; A is a pool price
        x = BitVec('x', 256); X = ZeroExt(W - 256, x)
        cons += [UGE(dval, bv(MIN_SQRT_PRICE, 256)), ULE(dval, bv(MAX_SQRT_PRICE, 256))]
        meta['vars'] = {'x': x}
    elif form == 'DIV_amt96':         # (amount << 96) / liquidity: SqrtPriceMath L96 / L104 (amount <= 2^160-1, liquidity uint128)
        amt = BitVec('amt', 160); X = ZeroExt(W - 256, Concat(amt, bv(0, 96)))
        cons += [ULT(dval, bv(1 << 128, 256))]
        meta['vars'] = {'amt': amt}
    elif form == 'DIV_n1':            # divRoundingUp(L<<96, n1/P + amount): SqrtPriceMath L52
        L = BitVec('L', 128); X = ZeroExt(W - 224, Concat(L, bv(0, 96)))
        meta['vars'] = {'L': L}
    elif form == 'DIV_fee128':        # UnsafeMath.simpleMulDiv(feeAmount, Q128, liquidity): Pool L404 / L474
        fee = BitVec('fee', 128); X = ZeroExt(W - 256, Concat(fee, bv(0, 128)))
        cons += [ULT(dval, bv(1 << 128, 256))]
        meta['vars'] = {'fee': fee}
    elif form == 'MM_F5':             # mulDiv(RoundingUp)(amount, Q96, liquidity), amount > 2^160-1: SqrtPriceMath L97 / L105
        amt = BitVec('amt', 256); X = ZeroExt(W - 352, Concat(amt, bv(0, 96)))
        cons += [ULT(dval, bv(1 << 128, 256)), UGT(amt, bv((1 << 160) - 1, 256))]
        meta['vars'] = {'amt': amt}
    elif form == 'MM_F1':             # mulDiv(L<<96, B-A, B): SqrtPriceMath.getAmount0Delta L208/L209
        L = BitVec('L', 128)
        bconst = extra['b']
        X = ZeroExt(W - 384, Concat(ZeroExt(160, L) * bv(bconst, 288), bv(0, 96)))
        cons += [ULE(dval, bv(MAX_SQRT_PRICE, 256)), UGE(dval, bv(bconst + MIN_SQRT_PRICE, 256)), L != 0]
        meta['vars'] = {'L': L}; meta['b'] = bconst
    elif form == 'MM_F4':             # mulDivRoundingUp(L<<96, P, n1 + amount*P): getNextSqrtPriceFromAmount0RoundingUp L47 (add)
        L = BitVec('L', 128); amount = BitVec('amount', 256)
        P = extra['P']
        X = ZeroExt(W - 384, Concat(ZeroExt(160, L) * bv(P, 288), bv(0, 96)))
        n1 = ZeroExt(32, Concat(L, bv(0, 96)))
        prodw = ZeroExt(256, amount) * bv(P, 512)
        cons += [Extract(511, 256, prodw) == 0,                               # amount*P does not overflow (L43)
                 dval == n1 + Extract(255, 0, prodw), UGE(dval, n1),           # denominator = n1 + product, no wrap (L45)
                 amount != 0, L != 0]
        meta['vars'] = {'L': L, 'amount': amount}; meta['P'] = P
    else:
        raise ValueError(form)
    if form.startswith('MM_') and ulen >= 5:
        cons.append(ULT(Extract(511, 256, X), dval))          # FullMath L30: require(denominator > prod1)
    # numerator limbs: un = X << s over ulen+1 limbs
    # 'ulen' is the index of the window's top limb in un (= X << s). Limbs above it are zero, so earlier iterations
    # produced zero quotient digits and left the window untouched.
    UN = X << s
    un = limbs_of(UN, 9)
    cons.append(ULT(X, bv(1 << (64 * (ulen + 1) - s), W)))
    for i in range(n + 1):
        cons.append(m['u'][i] == un[ulen - n + i])
    # narrowing hints (sound: they only restrict the search; a hinted UNSAT/unknown is retried without hints)
    if hints and pred == 'dec_back':
        # qhat0 and dl near 2^64, rhat small
        cons += [Extract(63, 60, m['qhat0']) == 0xF, Extract(63, 60, m['d'][n - 2]) == 0xF, ULT(m['rhat'], bv(1 << 62, 64))]
    if hints and pred == 'keep_back':
        # exact multiple in the top two limbs, zero middle limbs: only the lowest divisor limbs make the estimate too high
        cons += [m['d'][n - 2] == 0, m['rhat'] == 0, m['u'][n - 2] == 0]
    if hints and pred == 'dec_noback':
        cons += [m['rhat'] == 0]
    # the true top limb of d must be non-zero at index n-1 and the shift must be exactly s
    sol.add(*cons)
    t = time.time()
    r = sol.check()
    dt = round(time.time() - t, 1)
    rec = {'n': n, 's': s, 'ulen': ulen, 'pred': pred, 'form': form, 'z3': str(r), 'secs': dt, 'seed': SEED, 'hints': bool(hints)}
    if r == sat:
        mod = sol.model()
        dnv = z3knuth.val(mod, DN)
        d = dnv >> s
        rec['d'] = str(d)
        for k, v in meta['vars'].items():
            rec[k] = str(z3knuth.val(mod, v))
        for k in ('b', 'P'):
            if k in meta:
                rec[k] = str(meta[k])
    return rec


def plans():
    P = []
    for pred in ('dec_noback', 'dec_back'):
        for top in (3, 4):
            for s in (0, 31):
                P.append((2, s, top, pred, 'DIV_amt96', None))
            for s in (1, 63):
                P.append((2, s, top, pred, 'DIV_fee128', None))
            for s in (5, 31):         # 2-limb prices: 2^64 <= A < 2^128
                P.append((2, s, top, pred, 'DIV_free', None))
        for top in (4, 5):
            for s in (0, 31, 63):
                P.append((2, s, top, pred, 'MM_F5', None))
            for s in (5, 31):
                P.append((2, s, top, pred, 'MM_F1', {'b': None, 'bbits': 60 + 16 * top - 60}))
    for pred in ('dec_noback', 'dec_back', 'keep_back'):
        for top in (3, 4):
            for s in (32, 40):        # 3-limb prices: top limb < 2^32 so the shift is >= 32
                P.append((3, s, top, pred, 'DIV_free', None))
        for s in (0, 7, 63):
            P.append((3, s, 3, pred, 'DIV_n1', None))
        for top in (4, 5, 6):
            for s in (32, 63):
                P.append((3, s, top, pred, 'MM_F1', {'b': None, 'bbits': {4: 100, 5: 140, 6: 158}[top]}))
        for top in (3, 4, 5):
            for s in (0, 63):
                P.append((3, s, top, pred, 'MM_F4', {'P': None}))
        for s in (32, 63):
            P.append((4, s, 4, pred, 'DIV_n1', None))
        for s in (0, 7, 63):
            P.append((4, s, 4, pred, 'MM_F4', {'P': None}))
    return P


def main():
    pl = plans()
    rnd.shuffle(pl)
    with open(OUT, 'a') as f:
        for (n, s, ulen, pred, form, extra) in pl:
            key = '%s/n%d/%s' % (form, n, pred)
            if FILT and FILT not in key:
                continue
            ex = None
            if extra is not None:
                ex = dict(extra)
                if 'b' in ex:
                    ex['b'] = rnd.getrandbits(ex['bbits']) | (1 << (ex['bbits'] - 1)) | 1
                if 'P' in ex:
                    ex['P'] = rnd.choice([1 << 96, (1 << 96) + rnd.getrandbits(60), rnd.randint(MIN_SQRT_PRICE, 1 << 64),
                                          rnd.getrandbits(128) | (1 << 127), rnd.getrandbits(159) | (1 << 158) | 1])
            try:
                rec = query(n, s, ulen, pred, form, ex)
                if rec.get('hints') and rec['z3'] != 'sat':
                    f.write(json.dumps(rec) + '\n'); f.flush()
                    rec = query(n, s, ulen, pred, form, ex, hints=False)
            except Exception as e:      # keep going; record the failure
                rec = {'n': n, 's': s, 'ulen': ulen, 'pred': pred, 'form': form, 'error': repr(e)[:200]}
            f.write(json.dumps(rec) + '\n'); f.flush()
            print(json.dumps({k: rec.get(k) for k in ('form', 'n', 's', 'ulen', 'pred', 'z3', 'secs', 'error')}), flush=True)


main()
