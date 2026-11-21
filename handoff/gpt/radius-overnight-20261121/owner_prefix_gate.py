"""Single-batch original-order CPU trace gate; no device, no hidden-input reconstruction.

CSV rows = actual owner, active query id, tile id, valid lanes, and
whether remaining K was filled by the original valid prefix of the configured width after self-removal.
Only visited baseline query-tiles, including tails. Owner assignment must come from
the implementation under study, not a uniform repartition here.
"""
import argparse
import csv
from collections import defaultdict
from fractions import Fraction

TARGET = Fraction("203.301") / Fraction("1572.428")

def counts(rows, prefix=128, align=64):
    if prefix <= 0 or align <= 0 or prefix % align:
        raise ValueError("prefix must be positive and aligned")
    owner = defaultdict(lambda: [0, 0, 0])
    seen = set()
    for b, i, t, w, early in rows:
        if min(b, i, t) < 0 or w <= 0 or early not in (0, 1):
            raise ValueError("invalid trace row")
        key = b, i, t
        if key in seen:
            raise ValueError("duplicate owner/query/tile")
        seen.add(key)
        full = (w + align - 1) // align * align
        owner[b][0] += full
        owner[b][1] += min(prefix, full) if early else full
        owner[b][2] += int(early and full > prefix)
    if not owner:
        raise ValueError("empty trace")
    return dict(owner)

def ratios(c):
    return (Fraction(sum(x[1] for x in c.values()), sum(x[0] for x in c.values())),
            Fraction(max(x[1] for x in c.values()), max(x[0] for x in c.values())))

def selftest():
    def fixture(misses):
        return [(b, i, 0, 2048, int(i >= misses if b == 39 else True))
                for b in range(40) for i in range(128)]
    assert ratios(counts(fixture(128))) == (Fraction(11,128), Fraction(1))
    assert ratios(counts(fixture(9)))[1] <= TARGET < ratios(counts(fixture(10)))[1]
    c = counts([(0, 0, 0, 2048, 1),(1, 1, 0, 129, 0),(1, 2, 0, 1, 1)])
    assert c == {0:[2048,128,1], 1:[256,256,0]}
    assert ratios(c)[1] == Fraction(1, 8)  # critical owner changed from 0 to 1
    for invalid in ([], [(0,0,0,0,0)], [(0,0,0,128,2)], [(0,0,0,128,1)]*2):
        try:
            counts(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid input accepted")
    print("PASS owner imbalance, 9/10 misses, critical owner change, alignment, invalid input")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("trace", nargs="?")
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--prefix", type=int, default=128,
                   help="fill flags in CSV must correspond to this cutoff")
    p.add_argument("--align", type=int, default=64)
    p.add_argument("--base-us", type=Fraction, default=Fraction("1572.428"))
    p.add_argument("--target-us", type=Fraction, default=Fraction("203.301"))
    p.add_argument("--shared-fixed-us", type=Fraction, default=Fraction(0),
                   help="unchanged common time outside critical-owner scan, not per-owner fixed time")
    a = p.parse_args()
    if a.self_test:
        selftest()
    if a.trace:
        target = (a.target_us-a.shared_fixed_us)/(a.base_us-a.shared_fixed_us) if 0 <= a.shared_fixed_us < a.base_us else None
        if target is None or not (0 <= target <= 1):
            p.error("require 0 <= shared-fixed-us <= target-us <= base-us, fixed < base")
        fields = ("owner", "query", "tile", "valid", "fills_prefix")
        with open(a.trace, newline="", encoding="utf-8") as f:
            c = counts((tuple(int(r[key]) for key in fields) for r in csv.DictReader(f)), prefix=a.prefix, align=a.align)
        print("owner,padded_baseline,padded_after,successful_full_width_reductions")
        for b, x in sorted(c.items()):
            print(b, *x, sep=",")
        total, critical = ratios(c)
        print(f"aggregate={float(total):.6f} critical_owner={float(critical):.6f} "
              f"target={float(target):.6f} optimism_only={'PASS' if critical <= target else 'FAIL'}")
    if not (a.trace or a.self_test):
        p.error("provide a trace or --self-test")

if __name__ == "__main__":
    main()
