"""Line-level diff summary between variant packages' op_kernel/radius.cpp.

Prints only changed line numbers and the changed text (trimmed), never a full dump.
"""
import difflib
import pathlib
import sys

BASE = pathlib.Path("ops/radius/v735-qcells-ncby-n")
ROOTS = [pathlib.Path("ops/radius"), pathlib.Path("2_roxy/cloud24_accel")]


def load(pkg):
    for root in ROOTS:
        d = root / pkg
        k = d / "op_kernel" / "radius.cpp"
        if k.exists():
            return k.read_text(encoding="utf-8", newline="").split("\n"), d
    return None, None


def main(pkg):
    base, bd = load(BASE.name)
    other, od = load(pkg)
    if other is None:
        print(f"{pkg}: no op_kernel/radius.cpp")
        return
    sm = difflib.SequenceMatcher(None, base, other, autojunk=False)
    hunks = [op for op in sm.get_opcodes() if op[0] != "equal"]
    nb = len(base)
    no = len(other)
    print(f"{pkg}: base {nb} lines / this {no} lines / {len(hunks)} hunks")
    host = (bd / "op_host" / "radius.cpp").read_text(encoding="utf-8", newline="")
    host2 = (od / "op_host" / "radius.cpp").read_text(encoding="utf-8", newline="")
    print(f"  host same={host == host2}  kernel md5 differs={base != other}")
    changed = sum(max(b[2] - b[1], b[4] - b[3]) for b in hunks)
    print(f"  changed lines ~{changed}")
    for tag, i1, i2, j1, j2 in hunks[:40]:
        print(f"  --- {tag} base[{i1+1}:{i2}] -> this[{j1+1}:{j2}]")
        for line in base[i1:i2][:6]:
            print(f"    - {line.strip()[:120]}")
        for line in other[j1:j2][:6]:
            print(f"    + {line.strip()[:120]}")
    if len(hunks) > 40:
        print(f"  ... {len(hunks) - 40} more hunks")


if __name__ == "__main__":
    for pkg in sys.argv[1:]:
        main(pkg)
        print()
