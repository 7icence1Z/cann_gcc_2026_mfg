# -*- coding: utf-8 -*-
"""v799-clean —— 整行命中写回向量化（**可证明等价**版）：先压掉 `-1`，再两次 DMA。

## 为什么不再靠"位置"猜

`v799-rowfill`（只加 `ids[k-1] >= 0` 挡板）在真人箱子稠密 fixture 上仍是 7 个坏槽，落盘对拍
（`build\\_diag799.py`，`OUTBIN` + python3 逐位比）给出的真实形态：

```
o1 第 3560 行 slot 60,61 got=-1        want=2082,2248
                 slot 62,63 got=2082,2248  want=2249,2273
```

⇒ `-1` 补齐项 **夹在真实命中中间**（不是尾部），所以"看第 k-1 个是不是负"挡不住。
`v799o0`（只铺 `o0`）`mismatches=0`，`v799o1`（只铺 `o1`）恰好 7 ⇒ 只有 `o1` 的值来源（`u.hits`）不可信。

## 可证明等价的做法

标量循环接受的集合 = `ids[0..nh)` 里 `id >= 0` 的那些（`ignSame` 已在门里排掉）。所以：

1. 只扫前 `min(nh, k+64)` 个候选（再多也没用，负项实际是极少数）；
2. `CompareScalar(u.pmask, ids, 0.0f, CMPMODE::GE, an)` + `GatherMask(u.hits2, u.hits, pmask, ...)`
   ⇒ 得到与标量**同一顺序、同一集合**的干净 int32 id 列表（顺带省掉 float→int32 的 `Cast`）；
3. `nh2 >= k` 才走快路径：`o0` 行 = `Duplicate(i)`+`Cast`，`o1` 行 = `Cast(hits2)`，两次 `DataCopyPad`；
   否则**原标量循环原封不动**（fail-closed）。

## 唯一变量（相对 v735）

- `RadiusCellUB` 尾部 +5 个张量：`i32`(1 KiB) / `o0row`(2 KiB) / `o1row`(2 KiB) / `hits2`(2 KiB) / `pmask`(64 B)，
  上界 189 504 B ≤ 192 512 B；
- `RadiusCellExact` 的整行填满快路径（条件：`!ignSame && count==0 && nh>=k && k<=256 && k%4==0 && nh2>=k`）；
- `#if defined(FPGATE_LAND)` 下 1 份 `Cast(int64<-int32)` shim 补丁（抄 v580 L1216-1223，真机不编）。

## 预登记判据

`ab24_c4_*_2`（判题代理）`mismatches=0` 且 ≥25% 快 ⇒ 发炮；c5 稠密同判据；
稀疏 `r=0.126` 不慢 >2%；`c6b` 不慢 >3%。若判题机上仍不动 ⇒ 「整行在一个 packet 内填满」在判题形状不成立，写进 FACTS 作废。

用法: python -X utf8 -B build/cloud24_mk799d.py
"""
import hashlib
import pathlib
import shutil

BASE = "v735-qcells-ncby-n"
NEW = "v799-clean"
KMD5_BASE = "DEDA94B5A45279914314F687E144A922"

UB_OLD = '    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};\n'
UB_NEW = (
    '    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};\n'
    '    // [v799] 整行写回：i32 中转 / 两行 int64 / 干净 id 列表 / 非负掩码\n'
    '    LocalTensor<int32_t> i32{TPosition::VECCALC, 182272, 256};\n'
    '    LocalTensor<int64_t> o0row{TPosition::VECCALC, 183296, 256};\n'
    '    LocalTensor<int64_t> o1row{TPosition::VECCALC, 185344, 256};\n'
    '    LocalTensor<int32_t> hits2{TPosition::VECCALC, 187392, 512};\n'
    '    LocalTensor<uint8_t> pmask{TPosition::VECCALC, 189440, 64};\n'
)
ASSERT_OLD = 'static_assert(170*1024+6144+512*4 <= 192512, "query-cell UB end");\n'
ASSERT_NEW = (
    'static_assert(170*1024+6144+512*4 <= 192512, "query-cell UB end");\n'
    'static_assert(189440+64 <= 192512, "v799 row buffers end");\n'
)
SHIM = '''
// ===== [v799] 本地门禁 shim 补丁（只对本地 shim 生效，真机不编）—— 抄 v580 L1209-1223 =====
//   shim 只有 `Cast(float<->half)`；本包要 `Cast(int64<-int32)`，真机走
//   `dav_c220/kernel_operator_vec_vconv_impl.h:975` 的 `Tuple<int64_t,int32_t>` 白名单。
#if defined(FPGATE_LAND)
namespace AscendC {
inline void Cast(LocalTensor<int64_t> dst, const LocalTensor<int32_t> &src, RoundMode, int32_t count)
{
    for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }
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
    '        // ===== [v799 · 本包唯一变量] 本 packet 内就填满该行 ⇒ 整行两次 DMA，替掉 2·k 次标量 GM 存 + k 次 V→S\n'
    '        //   等价性：`!ignSame` 时标量只做 `id<0` 剔除 ⇒ 先用「非负」掩码压实一遍，得到同序同集合的干净列表。\n'
    '        //   `count==0`（否则是行内追加，起点非 32 B 对齐）、`k<=256`/`k%4==0`（UB 槽数与行长 32 B 倍）。\n'
    '        if (!a.ignSame && count == 0 && (int)nh >= (int)a.k && a.k <= 256 && (a.k & 3) == 0) {\n'
    '            const int kk = (int)a.k;\n'
    '            int scan = (int)nh;\n'
    '            if (scan > kk + 64) { scan = kk + 64; }\n'
    '            const int an = (scan+63)&~63;\n'
    '            CompareScalar(u.pmask, ids, 0.0f, CMPMODE::GE, an);\n'
    '            PipeBarrier<PIPE_V>();\n'
    '            uint64_t nh2 = 0;\n'
    '            GatherMask(u.hits2, u.hits, u.pmask.ReinterpretCast<uint32_t>(),\n'
    '                       true,(uint32_t)scan,{1,1,0,0},nh2);\n'
    '            PipeBarrier<PIPE_ALL>();\n'
    '            if ((int)nh2 >= kk) {\n'
    '                Duplicate(u.i32, (int32_t)i, kk);\n'
    '                PipeBarrier<PIPE_V>();\n'
    '                Cast(u.o0row, u.i32, RoundMode::CAST_NONE, kk);\n'
    '                PipeBarrier<PIPE_V>();\n'
    '                Cast(u.o1row, u.hits2, RoundMode::CAST_NONE, kk);\n'
    '                PipeBarrier<PIPE_ALL>();\n'
    '                {\n'
    '                    GlobalTensor<int64_t> g0;\n'
    '                    GlobalTensor<int64_t> g1;\n'
    '                    g0.SetGlobalBuffer(&a.o0[i*a.k]);\n'
    '                    g1.SetGlobalBuffer(&a.o1[i*a.k]);\n'
    '                    DataCopyPad(g0, u.o0row, {1, (uint32_t)(kk*8), 0, 0, 0});\n'
    '                    DataCopyPad(g1, u.o1row, {1, (uint32_t)(kk*8), 0, 0, 0});\n'
    '                }\n'
    '                SetFlag<HardEvent::MTE3_V>(0);\n'
    '                WaitFlag<HardEvent::MTE3_V>(0);\n'
    '                u.counts.SetValue(q, kk);\n'
    '                continue;\n'
    '            }\n'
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
        __doc__.split("用法:")[0].replace('"""v799-clean', '# v799-clean') +
        f"\n## 落盘指纹\n\n- 血统：`{BASE}`（内核 md5 `{KMD5_BASE}`，160 736 B）\n"
        f"- 本包内核 md5 `{md5}`，{len(out)} B（{len(out)-len(raw):+d} B）\n"
        "- 生成：`build/cloud24_mk799d.py`；**未发**。\n",
        encoding="utf-8", newline="\n")
    print(f"{NEW} kernel {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()
