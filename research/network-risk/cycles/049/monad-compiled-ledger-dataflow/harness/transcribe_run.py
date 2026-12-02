"""Transcription report and its negative controls.

  python3 -I transcribe_run.py report
      merges the instruction sites and ported methods reached by the full runs (results/z3_arith.json,
      results/z3_rtcall.json, results/z3_mem.json), and lists every assembler call site inside a ported method that
      no layout reached (each must be explained in RESULT.md).

  python3 -I transcribe_run.py mutate [--seed 49]
      for each mutation makes a private copy of emitter.cpp (results/mut/emitter_<name>.cpp) and reruns the three
      proof drivers on a sample with --cpp <copy>.  A mutation is caught when a driver reports a structural
      mismatch (failed line lookup or call tree not a path through the mutated C++) or a SAT.
      Mutations: one assembler statement deleted (line numbers preserved) at fixed and at randomly chosen reached
      sites; `adc` replaced by `add` and `sbb` by `sub` for limb 2 inside the GENERAL_BIN_INSTR macro text.
"""
import sys, os, re, json, random, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cpptext import Cpp
from emport import default_cpp

RES = os.path.join(HERE, "..", "results")


def merged():
    hit, fns = set(), {}
    for f in ("z3_arith.json", "z3_rtcall.json", "z3_mem.json"):
        j = json.load(open(os.path.join(RES, f)))
        hit |= {(int(a), b) for a, b in j["instruction_sites_hit"]}
        fns.update({int(a): b for a, b in j["ported_methods_reached"]})
    return hit, fns


def report():
    cpp = Cpp(default_cpp())
    hit, fns = merged()
    miss = []
    total = 0
    for d in cpp.defs:
        if d[1] not in fns:
            continue
        for line in range(d[2], d[3] + 1):
            for mn in cpp.ins_on(line):
                total += 1
                if (line, mn) not in hit:
                    miss.append(dict(method=d[0], defined_at=d[1], line=line, mnemonic=mn, text=cpp.raw[line - 1].strip()))
    out = dict(ported_methods_reached=sorted(fns.items()), assembler_call_sites_in_those_methods=total,
               reached=total - len(miss), not_reached=miss)
    json.dump(out, open(os.path.join(RES, "transcription_report.json"), "w"), indent=1)
    print(len(fns), "ported methods reached;", total, "assembler call sites in them;", total - len(miss), "reached;", len(miss), "not reached")
    for m in miss:
        print("  %-42s :%d %-8s %s" % (m["method"], m["line"], m["mnemonic"], m["text"][:80]))


def delete_statement(lines, line):
    """blank the first assembler statement that starts on `line` (1-based), keeping every newline"""
    text = "\n".join(lines)
    starts = [0]
    for l in lines:
        starts.append(starts[-1] + len(l) + 1)
    a, b = starts[line - 1], starts[line]
    m = re.compile(r"(?:em_->)?as_\.\w+\(|\(as_\.\*\w+(?:\[instr_ix\+\+\])?\)\(").search(text, a, b)
    assert m, "no assembler statement on line %d" % line
    end = text.index(";", m.start())
    blank = "".join(ch if ch == "\n" else " " for ch in text[m.start():end + 1])
    return (text[:m.start()] + blank + text[end + 1:]).split("\n"), text[m.start():end + 1].replace("\n", " ")


def run_driver(cmd):
    p = subprocess.run([sys.executable, "-I"] + cmd, capture_output=True, text=True, cwd=os.path.join(HERE, ".."))
    out = p.stdout + p.stderr
    sat = sum(int(x) for x in re.findall(r"'sat': (\d+)", out))
    structural = sum(int(x) for x in re.findall(r"'structural': (\d+)", out)) + sum(int(x) for x in re.findall(r"'port_assert': (\d+)", out))
    mism = sum(int(x) for x in re.findall(r"'mismatches': (\d+)", out))
    crashed = p.returncode != 0
    return dict(sat=sat, structural=structural, transcription_mismatches=mism, crashed=crashed,
                tail=out.strip().split("\n")[-1][:200])


def mutate():
    seed = int(sys.argv[sys.argv.index("--seed") + 1]) if "--seed" in sys.argv else 49
    src = open(default_cpp()).read().split("\n")
    hit, fns = merged()
    os.makedirs(os.path.join(RES, "mut"), exist_ok=True)
    fixed = [5799, 5816, 6226, 2310, 2369, 1091, 606, 3086, 531, 2337, 1945, 6305, 3916, 1973]
    rnd = random.Random(seed)
    pool = sorted({l for l, _ in hit} - set(fixed))
    muts = [("delete_%d" % l, l) for l in fixed] + [("delete_%d" % l, l) for l in rnd.sample(pool, 10)]
    results = []
    drivers = [["harness/z3_arith.py", "--quick", "--quick-n", "250", "--jobs", "1", "--out", "mut/_arith.json"],
               ["harness/z3_rtcall.py", "--quick", "--ops", "CALL,TSTORE,TLOAD,KECCAK256", "--out", "mut/_rtcall.json"],
               ["harness/z3_mem.py", "--quick", "--out", "mut/_mem.json"]]
    for name, line in muts:
        lines, removed = delete_statement(list(src), line)
        path = os.path.join(RES, "mut", "emitter_%s.cpp" % name)
        open(path, "w").write("\n".join(lines))
        r = dict(mutation=name, line=line, removed=removed)
        caught = False
        for d in drivers:
            rr = run_driver(d + ["--cpp", path])
            r[os.path.basename(d[0])] = rr
            caught = caught or rr["sat"] > 0 or rr["structural"] > 0 or rr["transcription_mismatches"] > 0 or rr["crashed"]
        r["caught"] = caught
        results.append(r)
        os.remove(path)
        print(name, "caught" if caught else "MISSED", removed[:70], {k: (v["sat"], v["structural"]) for k, v in r.items() if isinstance(v, dict)}, flush=True)
    # mnemonic replaced inside the macro text: limb 2 of every general table uses i0 instead of i1
    text = "\n".join(src)
    a = text.index("#define GENERAL_BIN_INSTR(i0, i1)")
    b = text.index("// For reducing noise", a)
    body = text[a:b]
    groups = list(re.finditer(r"\{&x86::Assembler::i0,(\s*\\\n\s*)&x86::Assembler::i1,(\s*\\\n\s*)&x86::Assembler::i1,", body))
    assert len(groups) == 5
    nb = re.sub(r"(\{&x86::Assembler::i0,\s*\\\n\s*&x86::Assembler::i1,\s*\\\n\s*&x86::Assembler::)i1,", r"\g<1>i0,", body)
    path = os.path.join(RES, "mut", "emitter_macro_limb2.cpp")
    open(path, "w").write(text[:a] + nb + text[b:])
    rr = run_driver(["harness/z3_arith.py", "--quick", "--quick-n", "250", "--jobs", "1", "--ops", "ADD,SUB", "--out", "mut/_arith.json", "--cpp", path])
    os.remove(path)
    results.append(dict(mutation="macro GENERAL_BIN_INSTR: limb 2 uses i0 (add / sub) instead of i1 (adc / sbb)", **{"z3_arith.py": rr},
                        caught=rr["sat"] > 0))
    print("macro_limb2", "caught" if rr["sat"] > 0 else "MISSED", rr)
    for f in ("_arith.json", "_rtcall.json", "_mem.json"):
        try:
            os.remove(os.path.join(RES, "mut", f))
        except OSError:
            pass
    json.dump(dict(seed=seed, mutations=results, caught=sum(1 for r in results if r["caught"]), total=len(results)),
              open(os.path.join(RES, "transcription_mutations.json"), "w"), indent=1)
    print(sum(1 for r in results if r["caught"]), "of", len(results), "mutations caught")


if __name__ == "__main__":
    {"report": report, "mutate": mutate}[sys.argv[1]]()
