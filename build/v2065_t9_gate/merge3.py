# -*- coding: utf-8 -*-
"""Generic line-based 3-way merge (base -> A, base -> B) using difflib.

Only change hunks from A are applied onto B.  A hunk is applicable iff its
base range falls entirely inside one *equal* block of (base -> B), i.e. B did
not touch those base lines.  Otherwise the hunk is reported as a conflict and
the script exits non-zero (no output written).

Usage: python -X utf8 -B merge3.py <base> <A> <B> <out>
"""
import difflib
import pathlib
import sys


def read_lines(p):
    data = pathlib.Path(p).read_bytes()
    assert b"\r\n" not in data, f"CRLF in {p}"
    return data.decode("utf-8").splitlines(keepends=True)


def hunks_from(base, other):
    sm = difflib.SequenceMatcher(None, base, other, autojunk=False)
    out = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != "equal":
            out.append((tag, i1, i2, other[j1:j2]))
    return out


def main():
    if len(sys.argv) != 5:
        print(__doc__)
        return 2
    base_p, a_p, b_p, out_p = sys.argv[1:5]
    base, a, b = read_lines(base_p), read_lines(a_p), read_lines(b_p)
    # base -> B equal blocks in base coordinates
    smb = difflib.SequenceMatcher(None, base, b, autojunk=False)
    eq_blocks = [(i1, i2, j1, j2) for tag, i1, i2, j1, j2 in smb.get_opcodes() if tag == "equal"]
    applied = []
    for tag, i1, i2, repl in hunks_from(base, a):
        target = None
        for (bi1, bi2, bj1, bj2) in eq_blocks:
            if i1 >= bi1 and i2 <= bi2:
                # base[i1:i2] unchanged in B; map offset
                j = bj1 + (i1 - bi1)
                target = (j, j + (i2 - i1))
                break
        if target is None:
            print(f"[CONFLICT] hunk base[{i1}:{i2}] ({tag}) not inside one equal block")
            for ln in base[i1:i2][:4]:
                print("   | " + ln.rstrip())
            return 1
        j1, j2 = target
        assert b[j1:j2] == base[i1:i2], "mapping invariant broken"
        applied.append((j1, j2, i1, i2, tag, repl))
    # apply descending
    merged = list(b)
    for j1, j2, i1, i2, tag, repl in sorted(applied, key=lambda x: -x[0]):
        merged[j1:j2] = repl
    data = "".join(merged)
    assert "\r\n" not in data
    pathlib.Path(out_p).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(out_p).write_bytes(data.encode("utf-8"))
    print(f"[OK] applied {len(applied)} hunks from A onto B -> {out_p}")
    print(f"     lines: base={len(base)} B={len(b)} merged={len(merged)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
