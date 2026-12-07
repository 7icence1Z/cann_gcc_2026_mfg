# -*- coding: utf-8 -*-
"""v799-rowfill —— v799 的**修正版**：整行命中写回向量化 + `-1` 补齐项挡板。

## 坏槽根因（推导 + 待真机确认）

`RadiusCellGroup` L2114-2116：
```
int end = used+(int)count;
used = (end+7)&~7;                                  // 必须上取整：下一 slab 的 u.packed(d)[used] 要 32 B 对齐
for (int j=end; j<used; ++j) { u.packed(3).SetValue(j,-1.0f); }
```
`RadiusCellExact` 的 `GatherMask(u.hits, u.packed(3), u.mask, true, (uint32_t)used, ...)` 扫的是前 `used` 个 lane，
**包含补齐 lane**；补齐 lane 的掩码位来自 `u.dist` 的脏 lane，可能为 1 ⇒ 命中列表的**尾部**掺进 `-1`。
原标量循环 `if (id<0) continue;` 挡掉了它；v799 的快路径直接取前 k 个 ⇒ 偶尔把 `-1` 当 id 写下去。

箱子读数（v799 本体，`ab24_c4_fp32_20000_6000_64_2` 稠密 r=2.0）：v735 `618.4` → **`171.5 µs（−72%）**，
`mismatches=7/768000`；c5 稠密 `584.3` → **`195.3（−67%）**，`5037/652800`。稀疏档 `381.8 → 369.0`（−3%，PASS）。

## 修正（1 次标量 V→S 读，成本可忽略）

补齐项**必在尾部**（GatherMask 按 lane 序出数）⇒ 只要**第 k-1 个**不是 `-1`，前 k 个就全是真命中：
```
&& ids.GetValue((uint32_t)((int)a.k-1)) >= 0.0f
```

## 唯一变量（相对 v735）

① `RadiusCellUB` 尾部 +3 个张量（`i32` 1 KiB / `o0row` / `o1row` 各 2 KiB，仍在 192 512 B 内：上界 187 392）；
② `RadiusCellExact` 的整行填满快路径（`!ignSame && count==0 && nh>=k && k<=256 && k%4==0 && ids[k-1]>=0`）
   ⇒ `Duplicate(int32)`+`Cast(i64←i32)` 铺 `o0` 行、前 k 个 id 两次 `Cast` 加宽成 int64 铺 `o1` 行、两次 `DataCopyPad`；
   任一条不满足 ⇒ 原标量循环原封不动（fail-closed）；
③ `#if defined(FPGATE_LAND)` 门禁 shim 补丁（逐字抄 v580 L1209-1223；真机不编）。

## 预登记判据

箱上 `ab24_c4_fp32_20000_6000_64_2`：`mismatches=0` 且比 v735 快 **≥25%** ⇒ 发炮；
c5 稠密同判据；`r=0.126`/`r=0.1` 不许慢 >2%；`c6b`/`c3h`（不走 cells 臂）不许慢 >3%（+2.9 KB 体积税）。
若判题机上仍不动 ⇒ 「整行在一个 packet 内填满」这个前提在判题形状上不成立，本条作废并写进 FACTS。

用法: python -X utf8 -B build/cloud24_mk799c.py
"""
import hashlib
import pathlib
import shutil

BASE = "v735-qcells-ncby-n"
NEW = "v799-rowfill"
KMD5_BASE = "DEDA94B5A45279914314F687E144A922"

UB_OLD = '    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};\n'
UB_NEW = (
    '    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};\n'
    '    // [v799] 整行写回：i32 中转 + 两行 int64（`Duplicate<int64_t>` 真机不支持，见 v580 NOTES L1242-1244）\n'
    '    LocalTensor<int32_t> i32{TPosition::VECCALC, 182272, 256};\n'
    '    LocalTensor<int64_t> o0row{TPosition::VECCALC, 183296, 256};\n'
    '    LocalTensor<int64_t> o1row{TPosition::VECCALC, 185344, 256};\n'
)
ASSERT_OLD = 'static_assert(170*1024+6144+512*4 <= 192512, "query-cell UB end");\n'
ASSERT_NEW = (
    'static_assert(170*1024+6144+512*4 <= 192512, "query-cell UB end");\n'
    'static_assert(185344+256*8 <= 192512, "v799 hit-row buffers end");\n'
)
SHIM = '''
// ===== [v799] 本地门禁 shim 补丁（**只对本地 shim 生效，真机不编**）—— 逐字抄 v580 L1209-1223 =====
//   shim 只有 `Cast(float<->half)`；本包要 `Cast(int64<-int32)`（白名单 dav_c220/kernel_operator_vec_vconv_impl.h:975）
//   与 `Cast(int32<-float)`。真机上整段被预处理删掉。
#if defined(FPGATE_LAND)
namespace AscendC {
inline void Cast(LocalTensor<int64_t> dst, const LocalTensor<int32_t> &src, RoundMode, int32_t count)
{
    for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }
}
inline void Cast(LocalTensor<int32_t> dst, const LocalTensor<float> &src, RoundMode, int32_t count)
{
    for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int32_t)src.GetValue((uint32_t)k)); }
}
}
#endif

'''
HIT_OLD = (
    '        PipeBarrier<PIPE_ALL>();\n'
    '        auto ids = u.hits.ReinterpretCast<float>();\n'
    '        for (int j=0; j<(int)nh && count<a.k; ++j) {\n'
)
HIT_NEW = (
    '        PipeBarrier<PIPE_ALL>();\n'
    '        auto ids = u.hits.ReinterpretCast<float>();\n'
    '        // ===== [v799 · 本包唯一变量] 本 packet 就把这一行填满 ⇒ 前 k 个命中即 first-K 答案，整行两次 DMA\n'
    '        //   ① `!ignSame`：否则要逐命中剔 j==i，不能整段搬；\n'
    '        //   ② `count==0`：否则行内是追加，起点 `i*k+count` 不是 32 B 整数倍（DataCopyPad 基址要求）；\n'
    '        //   ③ `nh>=k`：本 packet 内够了；④ `k<=256`：UB 槽数；⑤ `k%4==0`：行长 k*8 B 是 32 B 倍；\n'
    '        //   ⑥ `ids[k-1]>=0`：`RadiusCellGroup` 把补齐到 8 的尾部填成 -1.0f，而 GatherMask 按 `used` 计数会把\n'
    '        //     它们收进列表**末尾**（原标量循环靠 `id<0` 挡）⇒ 只要第 k-1 个不是 -1，前 k 个就全真。\n'
    '        if (!a.ignSame && count == 0 && (int)nh >= (int)a.k && a.k <= 256 && (a.k & 3) == 0 &&\n'
    '            ids.GetValue((uint32_t)((int)a.k-1)) >= 0.0f) {\n'
    '            const int kk = (int)a.k;\n'
    '            Duplicate(u.i32, (int32_t)i, kk);\n'
    '            PipeBarrier<PIPE_V>();\n'
    '            Cast(u.o0row, u.i32, RoundMode::CAST_NONE, kk);\n'
    '            PipeBarrier<PIPE_V>();\n'
    '            Cast(u.i32, ids, RoundMode::CAST_ROUND, kk);\n'
    '            PipeBarrier<PIPE_V>();\n'
    '            Cast(u.o1row, u.i32, RoundMode::CAST_NONE, kk);\n'
    '            PipeBarrier<PIPE_ALL>();\n'
    '            {\n'
    '                GlobalTensor<int64_t> g0;\n'
    '                GlobalTensor<int64_t> g1;\n'
    '                g0.SetGlobalBuffer(&a.o0[i*a.k]);\n'
    '                g1.SetGlobalBuffer(&a.o1[i*a.k]);\n'
    '                DataCopyPad(g0, u.o0row, {1, (uint32_t)(kk*8), 0, 0, 0});\n'
    '                DataCopyPad(g1, u.o1row, {1, (uint32_t)(kk*8), 0, 0, 0});\n'
    '            }\n'
    '            SetFlag<HardEvent::MTE3_V>(0);\n'
    '            WaitFlag<HardEvent::MTE3_V>(0);\n'
    '            u.counts.SetValue(q, kk);\n'
    '            continue;\n'
    '        }\n'
    '        for (int j=0; j<(int)nh && count<a.k; ++j) {\n'
)


def main():
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{NEW}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    assert hashlib.md5(raw).hexdigest().upper() == KMD5_BASE
    text = raw.decode("utf-8")
    for old, new, tag in (('struct RadiusCellUB {', SHIM + 'struct RadiusCellUB {', "shim"),
                          (UB_OLD, UB_NEW, "ub"), (ASSERT_OLD, ASSERT_NEW, "assert"),
                          (HIT_OLD, HIT_NEW, "hit")):
        assert text.count(old) == 1, (tag, text.count(old))
        text = text.replace(old, new, 1)
    out = text.encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()
    (dst / "NOTES.md").write_text(
        __doc__.split("用法:")[0].replace('"""v799-rowfill', '# v799-rowfill') +
        f"\n## 落盘指纹\n\n- 血统：`{BASE}`（内核 md5 `{KMD5_BASE}`，160 736 B）\n"
        f"- 本包内核 md5 `{md5}`，{len(out)} B（{len(out)-len(raw):+d} B）\n"
        "- 生成：`build/cloud24_mk799c.py`；**未发**。\n",
        encoding="utf-8", newline="\n")
    print(f"{NEW} kernel {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()
