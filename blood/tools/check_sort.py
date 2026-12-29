#!/usr/bin/env python3
"""Compares kit.sorted_by with CPython 3.12's sorted on shapes that exercise every branch of powersort.
  tools/py.sh python tools/check_sort.py [dist/kitcheck]
Blood sorts the indices 0..n-1 by the keys (`sorted_idx` in tools/kitcheck) and Python sorts the same indices
with `key=keys.__getitem__`, so equal keys (0, False, 0.0) are told apart by their original index and the
comparison order shows in the TypeError of mixed types. Shapes: every n from 0 to 2000 all distinct and reversed,
two or more sorted runs of 32..79 keys with equal keys across and inside them, and incomparable types at every
position. Prints one line per kind and exits 1 on any difference."""
import json, pathlib, random, subprocess, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from py_iso import ensure; ensure()

ROOT = pathlib.Path(__file__).resolve().parent.parent
KITCHECK = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist/kitcheck"
R = random.Random(20261228)
Q = []
def add(kind, ks): Q.append((kind, ks))

# 1. Every length 0..2000, all keys distinct: a lost, duplicated or trapped element shows at once.
for n in range(0, 2001):
    ks = list(range(n)); R.shuffle(ks); add("distinct", ks)

# 2. Every length 0..2000, strictly descending: each run is reversed by count_run.
for n in range(0, 2001):
    add("reversed", list(range(n - 1, -1, -1)))

# 3. Two sorted runs of 32..79 keys each, ints then floats with the same values: equal keys across the runs, the
#    merge_lo/gallop path (the reviewer's probe of 3000 cases).
for n1 in range(32, 80):
    for n2 in range(32, 80):
        add("two sorted runs", list(range(n1)) + [float(i) for i in range(n2)])
        add("two reversed runs", list(range(n1 - 1, -1, -1)) + [float(i) for i in range(n2 - 1, -1, -1)])

# 4. Equal keys that can be told apart (0, False, 0.0, 1, True, 1.0, -0.0) inside and across sorted runs.
EQ = [0, False, 0.0, 1, True, 1.0, -0.0, 2, 2.0]
for n1 in (8, 32, 33, 40, 48, 63, 64, 65, 79):
    for n2 in (8, 32, 33, 40, 48, 63, 64, 65, 79):
        r1 = sorted(R.choice(EQ) for _ in range(n1)); r2 = sorted(R.choice(EQ) for _ in range(n2))
        add("equal runs", r1 + r2)
        add("equal runs 3", r1 + sorted([0] * (n1 // 2) + [0.0] * (n1 - n1 // 2)) + r2)
for n in list(range(0, 100)) + [128, 257, 512, 1000, 2000]:
    ks = [R.choice(EQ) for _ in range(n)]; add("equals mixed", ks)
    add("equals sorted", sorted(ks))
# A merge_lo gallop with equal keys across the runs: twice as many keys in the second run, all < the last of the first.
add("merge_lo equals", [1] * 8 + [2] * 10 + [3] * 14 + [0.0] + [1.0] * 10 + [2.0] * 40 + [3.0] * 45)

# 5. Types that don't compare, at every position, and mixed arrays where the comparison order picks the pair named.
for n in range(2, 33):
    base = list(range(n))
    for pos in range(n):
        for bad in ("x", None, [1], {"a": 1}):
            ks = base[:]; ks[pos] = bad; add("incomparable position", ks)
MIX = [0, 1, 2, 3, 4, "a", "b", None, [1], {"k": 1}, 0.0, 1.5, True, False, float("nan"), float("inf")]
for _ in range(400):
    n = R.randrange(2, 41)
    add("mixed types", [R.choice(MIX) for _ in range(n)])
    ks = [R.choice(MIX) for _ in range(n)]; ks.sort(key=lambda x: (type(x).__name__, repr(x))); add("mixed sorted runs", ks)

def py_want(ks):
    try: return ["ok", repr(sorted(range(len(ks)), key=ks.__getitem__))]
    except Exception as e: return ["err", f"{type(e).__name__}: {e}"]

lines = [json.dumps({"op": "py", "do": "sorted_idx", "ks": ks}) for _, ks in Q]
p = subprocess.run([str(KITCHECK)], input=("\n".join(lines) + "\n").encode(), capture_output=True)
out = p.stdout.decode().split("\n")[:-1]
if len(out) != len(Q):
    sys.exit(f"answers {len(out)} of {len(Q)}: {p.stderr.decode()[-400:]}")
by_kind = {}; bad = {}
for (kind, ks), got in zip(Q, out):
    by_kind.setdefault(kind, 0); by_kind[kind] += 1
    g = json.loads(got); w = py_want(ks)
    if g != w: bad.setdefault(kind, []).append((ks, w, g))
for kind, l in bad.items():
    print(f"✖ {kind}: {len(l)} differences")
    for ks, w, g in l[:2]:
        print(f"    keys n={len(ks)} {repr(ks[:40])}{'...' if len(ks) > 40 else ''}\n    py   {repr(w)[:300]}\n    blood {repr(g)[:300]}")
if bad: sys.exit(1)
print("shapes: " + ", ".join(f"{k} {v}" for k, v in by_kind.items()))
print(f"{len(Q)}/{len(Q)} identical")
