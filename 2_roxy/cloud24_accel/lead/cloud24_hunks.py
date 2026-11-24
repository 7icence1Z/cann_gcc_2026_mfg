"""Compact hunk map: which functions of the kernel does a variant touch?

Prints one line per hunk: base/this line ranges + the enclosing top-level
function name (nearest preceding 'static ... (' / 'void Radius...' definition),
so we can see at a glance whether a win lives in the cells arm, the grid arm,
the scalar seg path, or the host dispatch gate.
"""
import difflib
import pathlib
import re
import sys

BASE = pathlib.Path("ops/radius/v735-qcells-ncby-n/op_kernel/radius.cpp")
ROOTS = [pathlib.Path("ops/radius"), pathlib.Path("2_roxy/cloud24_accel")]

FN = re.compile(r"^(?:template|__aicore__|inline|static|ASCENDC_|void|bool|int|uint|float|struct|class).*")


def encl(lines, ln):
    for i in range(ln - 1, -1, -1):
        s = lines[i]
        if s and s[0] not in " " and ("(" in s):
            return s.strip()[:70]
    return "?"


def main(pkg):
    base = BASE.read_text(encoding="utf-8", newline="").split("\n")
    other = None
    for root in ROOTS:
        p = root / pkg / "op_kernel" / "radius.cpp"
        if p.exists():
            other = p.read_text(encoding="utf-8", newline="").split("\n")
            break
    if other is None:
        print(f"{pkg}: not found")
        return
    sm = difflib.SequenceMatcher(None, base, other, autojunk=False)
    print(f"== {pkg}: {len(base)} -> {len(other)} lines")
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        span = max(i2 - i1, j2 - j1)
        print(f"  {tag:8} base L{i1+1}-{i2} (+{i2-i1}) / this L{j1+1}-{j2} (+{j2-j1})  n={span}")
        print(f"      fn: {encl(base, i1+1) if i1 < len(base) else '?'}")
        for s in other[j1:j2][:3]:
            t = s.strip()
            if t:
                print(f"      + {t[:110]}")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        main(p)
