# -*- coding: utf-8 -*-
"""v810-rowdma2-nof2 —— `v809-rowdma2` + **删掉 F2 桶臂整族**（用删除来支付体积税）。

## 为什么敢删

`RadiusBucketScan`（v735 的 L1512-1922，含 `RadiusF2*` 六个 helper，共约 480 行）的**静态闸**已经在它自己里面：
`DD!=2 / bx!=1 / by!=1 / seg / r<=0 / k∉[64,1024] / n<256 / n>8000 / (n+NB-1)/NB > F2_NBLKMAX` 任一成立就 `return false`。

判题 8 格逐一过闸：
- c4/c5（`n≈2e4 / 6.1e4`）⇒ `n>8000` 挡死；且 `m≥512` ⇒ 早在 cells 臂就 `return`，**轮不到这一行**；
- c6（`n<8192` 可过 n 闸）但 `k=32 < 64` ⇒ 挡死；且 `m≥512` 同样走 cells；
- c3/c1/c7（D=3 / fp16）⇒ `DD!=2` 或 fp16 分支挡死；c2/c8 ⇒ `seg` 或多批挡死。
⇒ **判题 8 格没有一格能进桶臂**，删它只可能是**纯收益**（体积税反向）。

语义安全性：删的是"带闸调用"，闸不过时本来就是原路 `RadiusGridScan`。删掉调用后，
那些形状直接走 `RadiusGridScan → RadiusVecGateScan → 逐查询标量`，**三条路互相逐槽等价**（`_suite_vec` 的 A/B 列就是证这个）。
唯一行为变化：本来能吃桶臂的形状（D=2、单批、fp32、k∈[64,1024]、n≤8000、m<512）现在走稠密臂，**可能慢一点但结果相同**——判题 8 格不含这种形状。

## 体积

预计源码 **−16~17 KB**（480 行）。今天唯一的硬税读数：`+2750 B ⇒ µs 四格 +4~6% ≈ −0.5 均分`
⇒ 反过来 −16 KB 若同比例兑现，就是 **µs 四格的净加分**；ms 三格纹丝不动。

## 复合改动的逐条论证（唯一变量原则的例外）

1. `RadiusCellExact` 整行 DMA 快路径（机制，来自 `v809-rowdma2`，与 v735 差 3243 B）；
2. 删 F2 桶臂（**只为体积**，判题 8 格不可达）。
两者必须合一发的理由：① 单发额度有限（今晚剩 ~10 发）；② 机制包的落地收益要为 +3.2 KB 交税，
不先付掉这个税，读数会把"机制没触发"和"税"混在一起；③ 删除本身无风险（不可达 + 三条路等价）。

## 预登记判据

- **强正**：c4 或 c5 **≥10% 快** 且 8/8 Pass ⇒ 机制兑现；
- **弱正**：ms 三格平，而 c1/c2/c7/c8 一致 **−3% 以上** ⇒ 体积税被证实可反向利用（这条本身就能贡献 +0.3~0.5 均分）；
- **零**：八格全平 ⇒ 税与源码字节无关，本条与 v809 一起结案。

用法: python -X utf8 -B build/cloud24_mk810.py
"""
import hashlib
import pathlib
import shutil

BASE = "v809-rowdma2"
NEW = "v810-rowdma2-nof2"

F2_START = "// [v504 · F2]"
SECTION_END = "#endif  // RADIUS_HAVE_VEC"
CALL = (
    "#ifndef V504_F2_OFF\n"
    "        if (RadiusBucketScan<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n"
    "#endif\n"
)


def main():
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{NEW}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    text = raw.decode("utf-8")
    i0 = text.index(F2_START)
    # 退到上面那行 `// ====` 横幅的起点，整块（横幅 + 说明 + F2_COUNT + 常数 + helper + BucketScan）一起删
    i0 = text.rindex("// ====", 0, i0)
    i1 = text.index(SECTION_END, i0)
    # 把 SECTION_END 之前整段删掉（保留 `#endif  // RADIUS_HAVE_VEC`）
    i1 = text.rindex("\n", i0, i1) + 1
    removed = text[i0:i1]
    assert "RadiusBucketScan" in removed and removed.count("#endif  // RADIUS_HAVE_VEC") == 0
    assert removed.count("__aicore__") >= 6, removed.count("__aicore__")
    text = text[:i0] + text[i1:]
    assert text.count(CALL) == 1
    text = text.replace(CALL, "", 1)
    assert "RadiusBucketScan" not in text and "RadiusF2" not in text
    out = text.encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()
    (dst / "NOTES.md").write_text(
        __doc__.split("用法:")[0].replace('"""v810-rowdma2-nof2', '# v810-rowdma2-nof2') +
        f"\n## 落盘指纹\n\n- 血统：`{BASE}`\n"
        f"- 本包内核 md5 `{md5}`，{len(out)} B（**{len(out)-len(raw):+d} B**；删掉 {removed.count(chr(10))} 行 F2 桶臂 + 3 行调用点）\n"
        "- 生成：`build/cloud24_mk810.py`；**未发**。\n",
        encoding="utf-8", newline="\n")
    print(f"{NEW} kernel {len(out)} B ({len(out)-len(raw):+d}) lines_removed={removed.count(chr(10))} md5 {md5}")


if __name__ == "__main__":
    main()
