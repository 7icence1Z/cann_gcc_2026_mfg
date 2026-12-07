# -*- coding: utf-8 -*-
"""v809-rowdma2 —— 整行命中两次 DMA 写回，**UB 总占用零增长** + 守卫放宽到 `ignSame`。

## 相对 v799-dry 改了什么（都是为了把"税"消掉/把"触发"打开）

1. **UB 零增长**：v799-dry 把 `i32/o0row/o1row` 追加在 182272 之后（UB 末端 182272 → 189504，**+7.2 KiB**），
   判题 µs 四格一致 +4~6%。本包改放到 **`u.plane(0)`（16 KiB 起 8 KiB）那块死区**里 ——
   `RadiusCellExact` 执行时三块 `u.plane(d)` 与 `u.raw/u.halves` 都**不在用**（装填只在
   `RadiusCellGroup` 的 slab 循环里，`Exact` 只读 `u.packed(d)` / `u.dist` / `u.term`），
   下一块 slab 会重写它们。⇒ `static_assert` 末端**仍是 182272**，UB 布局与 v735 逐字节相同。
2. **守卫放宽**：v799-dry 要求 `!a.ignSame`（判题 c4/c5 若开着 `ignore_same_index` ⇒ 一次都不触发）。
   本包把自剔除搬进"干跑"：`id<0 || (a.ignSame && id==i)` 任一命中就退回标量 ⇒ **语义不变，覆盖面变大**。
3. **对齐改成运行期判定**（不再要求 `k%4==0`）：`DataCopyPad` 要求 GM 基址 32 B 对齐，
   行基址 = `&a.o0[i*a.k]`，直接判 `((uint64_t)(uintptr_t)ptr & 31u) == 0`，不满足就退回标量。

## 等价性（构造上，不依赖任何 API 语义假设）

标量循环接受集合 = `ids[0..nh)` 里满足 `id>=0 && !(ignSame && id==i)` 的前 k 个。所以：
干跑逐个读前 k 个，**全部可接受** ⇒ 它们就是标量会落盘的 k 个、且顺序相同 ⇒ 两次 DMA 逐槽同值。
任何一条不满足（含 `count!=0` 行内追加、`nh<k`、越界、对齐不过）⇒ 原标量循环原封不动。

## 唯一机制变量

`RadiusCellExact` 里的整行快路径（条件 + 两次 `DataCopyPad` 替掉 `2·k` 次标量 GM 存 + `k` 次 V→S 读）。

## 预登记判据

判题机 c4 或 c5 任一格 **≥10% 快**且 8/8 Pass、precision 1 ⇒ 机制在真机成立（+1.3 分以上）；
c1/c2/c7/c8 不许因体积掉 >2%（本包 UB 零增长、源码 +约 2.3 KB，若仍掉 ⇒ 「税」与 UB 无关而是源码字节，写进 FACTS）；
三格全平 ⇒ 「整行在一个 packet 内填满」在判题形状不成立，本条作废。

用法: python -X utf8 -B build/cloud24_mk809.py
"""
import hashlib
import pathlib
import shutil

BASE = "v735-qcells-ncby-n"
NEW = "v809-rowdma2"
KMD5_BASE = "DEDA94B5A45279914314F687E144A922"

UB_OLD = '    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};\n'
UB_NEW = (
    '    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};\n'
    '    // [v809] 整行写回缓冲：**放在 u.plane(0) 的 8 KiB 死区里**（Exact 期间 plane/raw 都不在用，\n'
    '    //   下一块 slab 会整块重写）⇒ UB 末端一字节不增，与 v735 布局逐字节相同。\n'
    '    //   `Duplicate<int64_t>` 真机不支持（见 v580 NOTES）⇒ 走 int32 中转 + `Cast<int64_t,int32_t>`。\n'
    '    LocalTensor<int32_t> i32{TPosition::VECCALC, 16*1024, 256};\n'
    '    LocalTensor<int64_t> o0row{TPosition::VECCALC, 16*1024+1024, 256};\n'
    '    LocalTensor<int64_t> o1row{TPosition::VECCALC, 16*1024+1024+2048, 256};\n'
)
ASSERT_OLD = 'static_assert(170*1024+6144+512*4 <= 192512, "query-cell UB end");\n'
ASSERT_NEW = (
    'static_assert(170*1024+6144+512*4 <= 192512, "query-cell UB end");\n'
    'static_assert(16*1024+1024+2048+2048 <= 24*1024, "v809 row buffers inside the dead plane(0) slab");\n'
)
SHIM = '''
// ===== [v809] 本地门禁 shim 补丁（只对本地 shim 生效，真机不编）—— 抄 v580 L1209-1223 =====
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
    '        auto ids = u.hits.ReinterpretCast<float>();\n'
    '        for (int j=0; j<(int)nh && count<a.k; ++j) {\n'
)
HIT_NEW = (
    '        PipeBarrier<PIPE_ALL>();\n'
    '        auto ids = u.hits.ReinterpretCast<float>();\n'
    '        // ===== [v809 · 本包唯一机制变量] 本 packet 内就填满该行 ⇒ 整行两次 DMA 落盘\n'
    '        //   等价性靠「干跑」：`!ignSame` 时标量只剔除 `id<0`，`ignSame` 时再剔除 `id==i`；\n'
    '        //   前 k 个逐个读一遍、全部可接受 ⇒ 它们就是标量会写的那 k 个（同序）⇒ DMA 逐槽同值。\n'
    '        //   任一条不满足 ⇒ 原标量循环原封不动（fail-closed）。\n'
    '        if (count == 0 && (int)nh >= (int)a.k && a.k <= 256) {\n'
    '            const int kk = (int)a.k;\n'
    '            __gm__ int64_t *p0 = &a.o0[i*a.k];\n'
    '            __gm__ int64_t *p1 = &a.o1[i*a.k];\n'
    '            int ok = ((((uint64_t)(uintptr_t)p0) & 31u) == 0u && (((uint64_t)(uintptr_t)p1) & 31u) == 0u) ? 1 : 0;\n'
    '            for (int j=0; ok && j<kk; ++j) {\n'
    '                float v = ids.GetValue((uint32_t)j);\n'
    '                if (!(v >= 0.0f)) { ok = 0; break; }\n'
    '                if (a.ignSame && (int)v == (int)i) { ok = 0; break; }\n'
    '            }\n'
    '            if (ok) {\n'
    '                Duplicate(u.i32, (int32_t)i, kk);\n'
    '                PipeBarrier<PIPE_V>();\n'
    '                Cast(u.o0row, u.i32, RoundMode::CAST_NONE, kk);\n'
    '                PipeBarrier<PIPE_V>();\n'
    '                Cast(u.i32, ids, RoundMode::CAST_ROUND, kk);\n'
    '                PipeBarrier<PIPE_V>();\n'
    '                Cast(u.o1row, u.i32, RoundMode::CAST_NONE, kk);\n'
    '                PipeBarrier<PIPE_ALL>();\n'
    '                {\n'
    '                    GlobalTensor<int64_t> g0;\n'
    '                    GlobalTensor<int64_t> g1;\n'
    '                    g0.SetGlobalBuffer(p0);\n'
    '                    g1.SetGlobalBuffer(p1);\n'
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
    for old, new, tag in (("struct RadiusCellUB {", SHIM + "struct RadiusCellUB {", "shim"),
                          (UB_OLD, UB_NEW, "ub"), (ASSERT_OLD, ASSERT_NEW, "assert"),
                          (HIT_OLD, HIT_NEW, "hit")):
        assert text.count(old) == 1, (tag, text.count(old))
        text = text.replace(old, new, 1)
    out = text.encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()
    (dst / "NOTES.md").write_text(
        __doc__.split("用法:")[0].replace('"""v809-rowdma2', '# v809-rowdma2') +
        f"\n## 落盘指纹\n\n- 血统：`{BASE}`（内核 md5 `{KMD5_BASE}`，160 736 B）\n"
        f"- 本包内核 md5 `{md5}`，{len(out)} B（{len(out)-len(raw):+d} B 源码，**UB 末端 182272 不变**）\n"
        "- 生成：`build/cloud24_mk809.py`；**未发**。\n",
        encoding="utf-8", newline="\n")
    print(f"{NEW} kernel {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()
