import io, shutil
from pathlib import Path

OLD = """        args_.ignSame = (td.ignoreSame != 0u);
    // [v21] ign 为真才切批
    args_.seg = (td.ignoreSame != 0u);
    // [v22] 切批模式下**不剔除**：只切批，不剔对角线
    args_.ignSame = false;"""

for name, skip in (("v60-fullwin-skip", True), ("v61-fullwin-noskip", False)):
    dst = Path("ops/radius") / name
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(Path("ops/radius/v22"), dst)
    k = dst / "op_kernel" / "radius.cpp"
    s = io.open(k, encoding="utf-8").read()
    assert s.count(OLD) == 1, name
    new = """        // [%s] 用例 2 实测 golden 在 2400 槽里填了 2370 槽（几乎饱和）
        //   ⇒ golden 扫的是全量窗，不是批窗。窗口恒为 [0, n)，批边界只用于剔除判定。
        args_.seg = false;
        args_.ignSame = (td.ignoreSame != 0u);""" % name[:3]
    if not skip:
        new = new.replace("args_.ignSame = (td.ignoreSame != 0u);", "args_.ignSame = false;")
    s = s.replace(OLD, new, 1)
    io.open(k, "w", encoding="utf-8", newline="\n").write(s)
    print(name, "kernel", len(s.encode("utf-8")), "B  skip=", skip)
