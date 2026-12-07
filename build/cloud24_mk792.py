# -*- coding: utf-8 -*-
"""[v792-spinmap] 一发仪器：把「每格跑的是哪条路径」编码成耗时指纹（语义不变）。

## 为什么做这一发

v791（seg 向量臂；真机三形状 29×、mismatch 与标量链逐字节相同）判题读数
**c4 627.1 / c6 383.1，与基线相同** ⇒ **判题机 c4/c6 不走 `seg` 标量链**，根因假设被否。
根因猜了两次都不中，这次不再猜：直接测「每格进了哪个函数」。

## 仪器（二进制指纹，单位 ≈ 3 µs，一次即可解码）

| 权重 | Δµs | 位置 |
|---|---|---|
| 1 | 3 | `RadiusGridScan`（稠密臂） |
| 2 | 6 | `RadiusVecGateScan` / `RadiusVecGateScanHalf`（门控臂） |
| 4 | 12 | `RadiusRunRangeBlocked`（查询分块扫描） |
| 8 | 24 | `RadiusScanQuery`（逐查询标量链） |
| 16 | 48 | `RadiusBucketScan`（一维 F2 桶） |
| 32 | 96 | `RadiusQueryCells`（cells 臂） |

每段自旋依赖运行时值（`a.k/a.n/a.r2`），结果进一个**永不成立**的分支 ⇒ 语义不变、编译期不可折叠。
判据：8/8 Pass、precision 全 1；`Δ/3` 必须是 0..63 的整数，把它读成位掩码即得该格的路径集合；
全部 8 格应有非零指纹（否则说明还有第七条未插桩的路）。

用法: python -X utf8 -B build/cloud24_mk792.py
"""
import hashlib
import pathlib
import shutil

BASE = "v784-utable32"
NEW = "v792-spinmap"
ITER_PER_UNIT = 1500      # 64 位乘加 ≈4 cycle/步 ⇒ 1500 步 ≈ 3 µs

TPL = '''
    {{   // [v792] 指纹 %(tag)s：%(w)d 单位 ≈ %(us)d µs（运行时相关，不可折叠；分支永不成立）
        int64_t seed_ = a.k + a.n + (int64_t)(a.r2 > 0.0f ? 1 : 3);
        int64_t acc_ = 0;
        for (int64_t v_ = 0; v_ < (int64_t)%(iter)d; ++v_) {{ acc_ = acc_ * 3 + (seed_ >> 3); }}
        if (acc_ == (int64_t)0x5A5A5A5A5A5ALL) {{ a.o1[0] = -1; }}
    }}
'''

TPL_Q = '''
    {{   // [v792] 指纹 %(tag)s：%(w)d 单位 ≈ %(us)d µs
        int64_t seed_ = k + n + (int64_t)(r2 > 0.0f ? 1 : 3);
        int64_t acc_ = 0;
        for (int64_t v_ = 0; v_ < (int64_t)%(iter)d; ++v_) {{ acc_ = acc_ * 3 + (seed_ >> 3); }}
        if (acc_ == (int64_t)0x5A5A5A5A5A5ALL) {{ o1[0] = -1; }}
    }}
'''

TARGETS = [
    ("GridScan",  1, "__aicore__ inline bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,"),
    ("VecGate",   2, "__aicore__ inline void RadiusVecGateScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,"),
    ("VecGateH",  2, "__aicore__ inline void RadiusVecGateScanHalf(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,"),
    ("Blocked",   4, "__aicore__ inline void RadiusRunRangeBlocked(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,"),
    ("Bucket",   16, "__aicore__ inline bool RadiusBucketScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,"),
    ("Cells",    32, "__aicore__ inline bool RadiusQueryCells(const RadiusCoreArgs &a,int64_t qs0,int64_t qs1,"),
]


def main():
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{NEW}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    assert b"\r\n" not in raw
    text = raw.decode("utf-8")

    for tag, w, sig in TARGETS:
        assert text.count(sig) == 1, (tag, text.count(sig))
        i = text.index(sig)
        j = text.index("{", i) + 1
        text = text[:j] + (TPL % dict(tag=tag, w=w, us=w * 3, iter=w * ITER_PER_UNIT)) + text[j:]

    sig_q = "__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,"
    assert text.count(sig_q) == 1
    i = text.index(sig_q)
    j = text.index("{", i) + 1
    text = text[:j] + (TPL_Q % dict(tag="ScanQuery", w=8, us=24, iter=8 * ITER_PER_UNIT)) + text[j:]

    out = text.encode("utf-8")
    kp.write_bytes(out)
    assert out.count(b"\r\n") == 0
    (dst / "NOTES.md").write_text(
        f"# {NEW}\n\n"
        f"- 血统：`{BASE}`（kernel md5 `1E4C94B33E72944ED468D35C0991F6EA` → 本包 `{hashlib.md5(out).hexdigest().upper()}`，"
        f"{len(out) - len(raw):+d} B），host / tiling 一字未动。\n"
        f"- **仪器包，不是提速包**：6 个候选入口各埋定长自旋（二进制权重 1/2/4/8/16/32，单位 ≈3 µs），"
        f"把「该格进了哪些函数」编码成耗时指纹；语义不变（自旋结果进永不成立的分支）。\n"
        f"- 要回答的问题：v791（seg 向量臂，真机 29×、逐字节等价）判题 c4 627.1 / c6 383.1 与基线相同 "
        f"⇒ 判题机 c4/c6 不走 seg 链，那它们到底进哪个函数。\n"
        f"- 预登记判据：8/8 Pass、precision 全 1；每格 `Δ/3` 为 0..63 整数，读成位掩码 = 路径集合；"
        f"若某格 Δ 不能被 3 整除或超过 189 µs，说明仪器失效（自旋被折叠或还有未插桩的路）。\n"
        f"- 未发（等发炮）。\n",
        encoding="utf-8", newline="\n")
    print(f"kernel md5 {hashlib.md5(out).hexdigest().upper()} {len(out) - len(raw):+d} B")


if __name__ == "__main__":
    main()
