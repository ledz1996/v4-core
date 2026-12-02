"""Write copies of block_state.cpp / state.cpp with one branch deleted (transcription negative
control).  usage: python3 -I make_cpp_mutants.py SRC_DIR OUT_DIR"""
import os, sys
src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
bs = open(os.path.join(src, "state2/block_state.cpp")).read()
st = open(os.path.join(src, "state3/state.cpp")).read()
d1 = """            else {
                if (value) {
                    return false;
                }
            }
"""
assert bs.count(d1) == 1
open(os.path.join(out, "block_state.del_BS185.cpp"), "w").write(bs.replace(d1, ""))
d2 = """    if (original_state.validate_exact_balance()) {
        return false;
    }
"""
assert st.count(d2) == 1
open(os.path.join(out, "state.del_ST678.cpp"), "w").write(st.replace(d2, ""))
print("ok")
