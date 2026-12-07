"""e2 — 从 v735 复制两个**门控探针包**（唯一变量 = `armWorth` 常量取值）。

目的：`armWorth` 现在的常数（`rho=0.156`、`F=1400`）反解自旧模型，而真机 median 显示
「查询格臂」在 `m in [4500,8000]` 比 `RadiusGridScan` 慢 2.3-2.9x（n=20000 时）。要直接 A/B
两臂在**同一 shape** 下的代价，必须能把门强制拨到两边。

  v737-probe-armoff : armWorth = false  -> 只走 RadiusGridScan
  v738-probe-arman  : armWorth = true   -> 只走 RadiusQueryCells（内层 m>=512 等闸仍 fail-closed）

只在原表达式后追加一行覆盖，其余逐字节同 v735。
"""
import pathlib

ROOT = pathlib.Path("ops/radius")
SRC = ROOT / "v735-qcells-ncby-n"
OLD = ("    bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f\n"
       "                     - (float)a.n * 128.0f / (float)a.m) > 0.0f;")

PROBES = [
    ("v737-probe-armoff", "false",
     "强制**关**臂：`RadiusQueryCells` 永不进，全部 `!seg` 单批 shape 落回 `RadiusGridScan`。"),
    ("v738-probe-arman", "true",
     "强制**开**臂：只要 `bx==1 && by==1` 就试 `RadiusQueryCells`（内层 `m>=512 / n>=1024 / k%8==0` 闸仍是 fail-closed）。"),
]

TM = """# {name} —— `armWorth` 门控探针（**只上真机做 A/B，不进判题**）

- 血统：`v735-qcells-ncby-n`（内核 md5 `DEDA94B5A45279914314F687E144A922`，160 736 B）整目录复制。
- **唯一变量**：`op_kernel/radius.cpp` L2229-2231，原 `armWorth` 表达式之后追加一行
  `armWorth = {val};`。其余所有源码逐字节相同。
- 作用：{what}
- 为什么不是已封方向：v722/v726 那条「128 空间格重扫」的实验**从没有在同一 shape 上与
  `RadiusGridScan` 直接对撞过** —— 判题只有 8 格、且窗口噪声 ±0.45 分，分不出这件事。
- 预期（`[UNVERIFIED]`，真机 median 判）：`v737` 在 m in [4500,8000] 的 c4-like 形状上应显著更快。
- 预登记判据：真机 `driver2` 40 reps 中位数，同 shape 下两包相差 >5% 才算两臂真不同。
- 判题：**未发**（探针包，不占额度）。
"""


def main():
    src_text = (SRC / "op_kernel" / "radius.cpp").read_text(encoding="utf-8", newline="")
    assert OLD in src_text, "anchor missing"
    assert src_text.count(OLD) == 1
    for name, val, what in PROBES:
        dst = ROOT / name
        if dst.exists():
            print("rm existing %s" % dst)
            import shutil
            shutil.rmtree(dst)
        import shutil
        shutil.copytree(SRC, dst)
        p = dst / "op_kernel" / "radius.cpp"
        text = (dst / "op_kernel" / "radius.cpp").read_text(encoding="utf-8", newline="")
        new = OLD + "\n    armWorth = %s;   // [%s] 真机 A/B 门控探针" % (val, name)
        text = text.replace(OLD, new)
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        raw = p.read_bytes()
        assert b"\r\n" not in raw, "CRLF!"
        (dst / "NOTES.md").write_bytes(
            TM.format(name=name, val=val, what=what).replace("\r\n", "\n").encode("utf-8"))
        print("%-22s %s  %d B  (+%d)" % (name, val, len(raw), len(raw) - len(src_text.encode())))


if __name__ == "__main__":
    main()
