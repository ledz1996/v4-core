"""Draw pool parameters with a seed and write every operand tuple the source would execute on them (shapes.py).
Line format: OP a b c # src-line   (hex words without prefix; a is the top of the stack).
usage: gen_candidates.py <seed> <draws> <out.txt>"""
import sys, os, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shapes
seed, draws, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
rnd = random.Random(seed); n = 0
with open(out, 'w') as f:
    for _ in range(draws):
        for op, a, b, c, src in shapes.sample(rnd):
            f.write(f'{op} {a:x} {b:x} {c:x} # {src}\n'); n += 1
print(n, 'tuples from', draws, 'draws, seed', seed)
