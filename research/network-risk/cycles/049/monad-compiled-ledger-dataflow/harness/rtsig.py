"""Mechanical reading of the runtime-call ABI of the Monad native compiler (commit 2690448babbf):

  methods(emitter.hpp)         Emitter method -> (runtime function, spill_avx flag), from the bodies
                               `call_runtime(remaining_base_gas, true, runtime::fn<traits>)`
  signature(runtime dir, fn)   parameter list of the runtime function declaration, with the three implicit positions
                               computed by the rules of runtime/detail.hpp:
                                   context        first parameter of type Context * / Context const *      (:50-:79)
                                   result         first pointer to non-const that is not the context        (:86-:106)
                                   remaining gas  first parameter of type int64_t                           (:113-:131)
  argtable(emitter.cpp)        argument index -> register or [rsp + k], from the switch in RuntimeImpl::mov_arg
                               (:554-:597) and the sp_offset_arg constants (:82-:87)
"""
import re, os, glob


def methods(emitter_hpp):
    t = open(emitter_hpp).read()
    out = {}
    for m in re.finditer(r"void (\w+)\(int64_t remaining_base_gas\)\s*\{(.*?)\n        \}", t, re.S):
        body = m.group(2)
        c = re.search(r"call_runtime\(\s*remaining_base_gas,\s*(true|false),\s*runtime::(\w+)", body)
        if c:
            out[m.group(1)] = dict(runtime=c.group(2), spill_avx=c.group(1) == "true",
                                   line=t.count("\n", 0, m.start()) + 1, optimized_first="_opt" in body)
    return out


def _strip(t):
    t = re.sub(r"//[^\n]*", "", t)
    return t


def signature(runtime_dir, fn):
    """first declaration/definition of `fn` among the runtime headers and sources"""
    found = []
    for path in sorted(glob.glob(os.path.join(runtime_dir, "*.hpp")) + glob.glob(os.path.join(runtime_dir, "*.cpp"))):
        t = _strip(open(path).read())
        for m in re.finditer(r"\bvoid\s+%s\(" % re.escape(fn), t):
            i = m.end()
            depth, j = 1, i
            while depth:
                if t[j] == "(":
                    depth += 1
                elif t[j] == ")":
                    depth -= 1
                j += 1
            params = [" ".join(p.split()) for p in t[i:j - 1].split(",")]
            found.append((os.path.basename(path), t.count("\n", 0, m.start()) + 1, params))
    assert found, "no declaration of runtime::%s" % fn
    plist = [f[2] for f in found]
    norm = lambda ps: [re.sub(r"\bconst\b(?=\s+\w+$)", "", re.sub(r"\*\s*const\b", "*", p)).replace("  ", " ").strip() for p in ps]
    types = lambda ps: [re.sub(r"\s*\w+$", "", p).strip() for p in norm(ps)]
    for p in plist[1:]:
        assert types(p) == types(plist[0]), "declarations of %s disagree: %r vs %r" % (fn, p, plist[0])
    src = found[0]
    params = []
    for p in norm(src[2]):
        name = re.search(r"(\w+)$", p).group(1)
        ty = p[:p.rindex(name)].strip()
        params.append((ty, name))
    ctx = res = gas = None
    for i, (ty, name) in enumerate(params):
        is_ctx = re.fullmatch(r"Context( const)? \*", ty) is not None
        is_ptr = ty.endswith("*")
        ptr_to_const = re.search(r"\bconst \*$", ty) is not None
        if is_ctx and ctx is None:
            ctx = i
        if is_ptr and not ptr_to_const and not is_ctx and res is None:
            res = i
        if ty == "int64_t" and gas is None:
            gas = i
    explicit = [(i, re.sub(r"_ptr$", "", n)) for i, (ty, n) in enumerate(params) if i not in (ctx, res, gas)]
    for i, _ in explicit:
        assert params[i][0] == "uint256_t const *", "explicit parameter %d of %s is %r" % (i, fn, params[i][0])
    return dict(name=fn, file=src[0], line=src[1], params=params, context_arg=ctx, result_arg=res, remaining_gas_arg=gas,
                explicit=explicit, declarations=[(f[0], f[1]) for f in found])


def argtable(emitter_cpp):
    raw = open(emitter_cpp).read()
    consts = {}
    for m in re.finditer(r"constexpr auto (sp_offset_\w+) = ([^;]+);", raw):
        expr = m.group(2)
        for k, v in consts.items():
            expr = re.sub(r"\b%s\b" % k, str(v), expr)
        try:
            consts[m.group(1)] = eval(expr, {"__builtins__": {}})
        except Exception:
            pass
    i = raw.index("void Emitter::RuntimeImpl::mov_arg(")
    j = raw.index("void Emitter::RuntimeImpl::mov_reg_arg(")
    body = raw[i:j]
    table = {}
    for m in re.finditer(r"case (\d+):\s*(mov_reg_arg|mov_stack_arg)\(\s*(?:x86::(\w+)|(sp_offset_\w+)),", body):
        table[int(m.group(1))] = ("reg", m.group(3)) if m.group(2) == "mov_reg_arg" else ("stack", consts[m.group(4)])
    return table, consts


if __name__ == "__main__":
    import sys, json
    root = sys.argv[1]
    ms = methods(os.path.join(root, "category/vm/compiler/ir/x86/emitter.hpp"))
    print(json.dumps(argtable(os.path.join(root, "category/vm/compiler/ir/x86/emitter.cpp")), default=str))
    for k, v in sorted(ms.items()):
        try:
            s = signature(os.path.join(root, "category/vm/runtime"), v["runtime"])
            print(k, v["runtime"], "spill_avx=%s" % v["spill_avx"], "ctx=%s res=%s gas=%s" % (s["context_arg"], s["result_arg"], s["remaining_gas_arg"]),
                  [n for _, n in s["explicit"]], s["file"], s["line"])
        except AssertionError as ex:
            print(k, v["runtime"], "!!", ex)
