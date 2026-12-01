"""I/O helpers: write ABI rows, run the forge runner, read results. No spec logic here."""
import os, subprocess, glob

WD = os.path.dirname(os.path.abspath(__file__))
TREE = os.environ.get("MD_TREE", os.path.join(WD, "..", "tree"))
M256 = (1 << 256) - 1


def enc(v):
    """encode python int (signed allowed) as a 32-byte two's complement word"""
    return (v & M256).to_bytes(32, "big")


def s256(w):
    return w - (1 << 256) if w >> 255 else w


def write_rows(name, rows, chunk=50000):
    d = os.path.join(TREE, "md", "in")
    for f in glob.glob(os.path.join(d, name + ".*.bin")):
        os.remove(f)
    k = 0
    for i in range(0, len(rows), chunk):
        with open(os.path.join(d, f"{name}.{k}.bin"), "wb") as fh:
            fh.write(b"".join(b"".join(enc(int(x)) for x in r) for r in rows[i:i + chunk]))
        k += 1
    return k


def run(name, sig, rows, out_words, chunk=50000):
    """Returns list of (reverted: bool, words: list[int], raw: bytes) per row."""
    in_words = len(rows[0])
    k = write_rows(name, rows, chunk)
    od = os.path.join(TREE, "md", "out")
    for f in glob.glob(os.path.join(od, name + ".*.bin")):
        os.remove(f)
    env = dict(os.environ, MD_NAME=name, MD_CHUNKS=str(k), MD_SIG=sig, MD_IN=str(in_words), MD_OUT=str(out_words))
    r = subprocess.run(["forge", "test", "--match-test", "test_run", "-q"], cwd=TREE, env=env,
                       capture_output=True, text=True)
    if "[PASS]" not in r.stdout and r.returncode != 0:
        raise RuntimeError(r.stdout[-3000:] + r.stderr[-3000:])
    res = []
    row = 32 * (out_words + 1)
    for j in range(k):
        b = open(os.path.join(od, f"{name}.{j}.bin"), "rb").read()
        for i in range(0, len(b), row):
            rr = b[i:i + row]
            st = int.from_bytes(rr[:32], "big")
            words = [int.from_bytes(rr[32 + 32 * q:64 + 32 * q], "big") for q in range(out_words)]
            res.append((st == 1, words, rr[32:]))
    assert len(res) == len(rows), (len(res), len(rows))
    return res


def sel(raw):
    return raw[:4].hex()


PANIC = "4e487b71"


def panic_code(raw):
    return int.from_bytes(raw[4:36], "big") if raw[:4].hex() == PANIC else None


class Report:
    def __init__(self, name):
        self.name = name
        self.fails = []
        self.n = 0
        self.notes = []

    def check(self, cond, msg):
        self.n += 1
        if not cond:
            self.fails.append(msg)
            if len(self.fails) <= 10:
                print("  FAIL", self.name, msg)

    def note(self, m):
        self.notes.append(m)
        print("  NOTE", self.name, m)

    def summary(self):
        s = f"{self.name}: {self.n} checks, {len(self.fails)} failures"
        print(s)
        return {"name": self.name, "checks": self.n, "failures": len(self.fails), "first_failures": self.fails[:10],
                "notes": self.notes}
