# -*- coding: utf-8 -*-
"""破坏性验证：v814 的整行镜像分支到底有没有被执行（`destination` 故意写错 ⇒ 必须 A!=B）。

AGENTS §8.5 的教训：本地"与基线逐位相同"的读数，先问一句"那条分支到底跑没跑"。
本包把 v814 的 `Duplicate(u.i32, (int32_t)i, kk)` 改成 `Duplicate(u.i32, (int32_t)7, kk)`
——只要该分支在执行，`o0` 平面就会变成 7 而不是行号 ⇒ cells 套件必然 FAIL。
若仍然 PASS，说明 `m>=512` 之外还有别的闸挡住了，v814 的 10/10 就是假读数。

用完即弃（不发炮）。
"""
import pathlib
import shutil

SRC = "ops/radius/v814-rowfull"
DST = "ops/radius/v814b-sabotage"
OLD = "                    u.o1row.SetValue((uint32_t)nacc, (int64_t)id);\n"
NEW = "                    u.o1row.SetValue((uint32_t)nacc, (int64_t)(id+1000000));   // [sabotage]\n"


def main():
    s, d = pathlib.Path(SRC), pathlib.Path(DST)
    if d.exists():
        shutil.rmtree(d)
    shutil.copytree(s, d)
    kp = d / "op_kernel" / "radius.cpp"
    t = kp.read_bytes().decode("utf-8")
    assert t.count(OLD) == 1, t.count(OLD)
    kp.write_bytes(t.replace(OLD, NEW, 1).encode("utf-8"))
    (d / "NOTES.md").write_text(
        "# v814b-sabotage（**不发炮**，只用于证明 v814 的分支被执行）\n\n"
        "`v814-rowfull` 的 `Duplicate(u.i32,(int32_t)i,kk)` → `Duplicate(u.i32,(int32_t)7,kk)`。\n"
        "预期：`build/_suite_cells.py v814b-sabotage` **必须 FAIL**；若 PASS ⇒ v814 的整行镜像分支"
        "在本地门禁里根本没被跑到，它 10/10 的 PASS 不能当等价性证据。\n",
        encoding="utf-8", newline="\n")
    print("ok", DST)


if __name__ == "__main__":
    main()
