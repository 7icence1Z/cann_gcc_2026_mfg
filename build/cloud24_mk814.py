# -*- coding: utf-8 -*-
"""v814-rowfull —— cells 臂**整行镜像写回**：命中 + `-1` 尾槽都在 UB 里拼好，再两次 DMA 落盘。

## 为什么这一版能覆盖判题形状（v799/v809 覆盖不到的地方）

`RadiusCellGroup` 的 flush 条件是 `used >= packet(2048) || st+len == a.n`，而 **判题三格的「每格候选数」远小于 2048**：

| 格 | n | nc | 候选/格 ≈ n/nc | 会中途 flush 吗 |
|---|---|---|---|---|
| c4 | ≈2.0e4 | 80 | ≈250 | 不会 ⇒ **每格只调一次 `Exact`** |
| c5 | ≈6.1e4 | 40 | ≈1536 | 不会 ⇒ 一次 |
| c6 | <8.2e3 | 80 | ≈102 | 不会 ⇒ 一次 |

⇒ 若密度为 10~20%（FACTS §0 已定），每行命中 ≈ 25~50 < k（k=64/128）⇒ **行收不满**，
`v799/v809` 的闸 `nh >= a.k` **对大多数行恒假** ⇒ 一次没触发（判题读数证实：c4 只拿到 +1.4% 噪声）。
真正的大头是**尾槽 `-1` 的标量 GM 存**（每行 k−命中 个槽 × 2 个平面）。

## 本包机制（唯一机制变量）

`RadiusCellExact` 增加一个 `last` 入参（调用点传 `st+len==a.n`，即"这是该格的最后一批候选"）。
当 `last && count==0 && k<=256 && 行基址 32 B 对齐` 时：

1. 干跑 `nh` 个候选，按**与标量循环完全相同的判据**（`id>=0`、`ignSame` 时剔 `id==i`）取前 k 个，
   逐个 `SetValue` 进 UB 镜像 `u.o1row`（标量 UB 写，≈1 cycle，替代 24 cycle 的标量 GM 存）；
2. 不足 k 的部分在 UB 里填 `-1`（同样是 UB 标量写），`u.o0row` 用 `Duplicate(i)`+`Cast` 铺满；
3. 两次 `DataCopyPad`（`blockLen = k*8`，起点 `&a.o0[i*k]` / `&a.o1[i*k]`）把整行落盘；
4. `counts[q] = k` ⇒ 末尾的尾槽回填循环对这一行自动变成空转。

⇒ 每行 **2k 次标量 GM 存 → 2 次 DMA**；判题三格的写回份额按箱上分解是 **56%**，
即便 DMA 固定开销吃掉一部分，也足以把 c4/c5/c6 推进 **1.6~2×** 档（这是"翻倍级别"的唯一活口）。

### 为什么 `last` 是必要的（正确性，不是性能）

若在非最后一批就整行落盘并 `counts[q]=k`，后面 slab 的命中会因为 `count==k` 被跳过而**永久丢失**。
非最后一批、或 `count>0`（前面批次已写了一半）的行 ⇒ **原标量循环原封不动**（fail-closed）。

### 为什么加 `SetValue` 进 UB 不会破坏顺序

标量循环接受的是 `ids[0..nh)` 里满足判据的**前 k 个**；本包逐个按同一顺序 `SetValue` 进镜像，
所以 UB 镜像的 `[0,nacc)` 与标量会写进 GM 的 `[0,nacc)` **逐槽同值、同序**；`[nacc,k)` 两路都是 `-1`。

## 预登记判据（翻倍级的判据）

- **兑现**：c4 **≤400 µs**（−40%）或 c5 **≤190 µs**，且 8/8 Pass、precision 1 ⇒ 均分 +2 以上；
- **部分兑现**：c4/c5/c6 任两格 −10~25% ⇒ 保留并继续压 DMA 固定开销；
- **零**：三格全在 ±3% 内 ⇒ 写回不是判题机成本，`Exact` 的**读**（`GetValue` × nh）才是，改打 query-tile。

用法: python -X utf8 -B build/cloud24_mk814.py
"""
import hashlib
import pathlib
import shutil

BASE = "v735-qcells-ncby-n"
NEW = "v814-rowfull"

SIG_OLD = (
    "__aicore__ inline int RadiusCellExact(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,\n"
    "                                      int first, int nq, int used) {\n"
)
SIG_NEW = (
    "__aicore__ inline int RadiusCellExact(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,\n"
    "                                      int first, int nq, int used, int last) {\n"
)

CALL_OLD = "            if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used)) { break; }\n"
CALL_NEW = "            if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used,(st+len==a.n)?1:0)) { break; }\n"

UB_OLD = '    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};\n'
UB_NEW = (
    '    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};\n'
    '    // [v814] 整行镜像缓冲：塞进 `u.plane(0)` 的 8 KiB 死区（Exact 期间 plane/raw/serial 都不在用，\n'
    '    //   下一块 slab 会整块重写）⇒ UB 末端仍是 182272，与 v735 逐字节同布局。\n'
    '    LocalTensor<int32_t> i32{TPosition::VECCALC, 16*1024, 256};\n'
    '    LocalTensor<int64_t> o0row{TPosition::VECCALC, 16*1024+1024, 256};\n'
    '    LocalTensor<int64_t> o1row{TPosition::VECCALC, 16*1024+1024+2048, 256};\n'
)

HIT_OLD = (
    '        auto ids = u.hits.ReinterpretCast<float>();\n'
    '        for (int j=0; j<(int)nh && count<a.k; ++j) {\n'
)
HIT_FAST = (
    '        auto ids = u.hits.ReinterpretCast<float>();\n'
    '        // ===== [v814 · 本包唯一机制变量] 最后一批候选 ⇒ 整行镜像 + 两次 DMA =====\n'
    '        //   触发要三条：① 本批是该格最后一批（`last`，否则后续命中会被 count==k 跳过而丢失）；\n'
    '        //   ② 该行前面一个命中都没写过（`count==0`）；③ 行基址 32 B 对齐（`DataCopyPad` 要求）。\n'
    '        //   选中判据与下面标量循环**逐字同序**（`id>=0`，`ignSame` 时再剔 `id==i`），\n'
    '        //   `[nacc,k)` 两路都填 `-1` ⇒ 与标量路径逐槽等价。\n'
    '        if (last && count == 0 && (int)a.k <= 256) {\n'
    '            const int kk = (int)a.k;\n'
    '            __gm__ int64_t *p0 = &a.o0[i*a.k];\n'
    '            __gm__ int64_t *p1 = &a.o1[i*a.k];\n'
    '            if ((((uint64_t)(uintptr_t)p0) & 31u) == 0u && (((uint64_t)(uintptr_t)p1) & 31u) == 0u) {\n'
    '                int nacc = 0;\n'
    '                for (int j=0; j<(int)nh && nacc<kk; ++j) {\n'
    '                    int id = (int)ids.GetValue(j);\n'
    '                    if (id<0 || (a.ignSame && id==i)) { continue; }\n'
    '                    u.o1row.SetValue((uint32_t)nacc, (int64_t)id);\n'
    '                    ++nacc;\n'
    '                }\n'
    '                for (int t=nacc; t<kk; ++t) { u.o1row.SetValue((uint32_t)t, (int64_t)-1); }\n'
    '                Duplicate(u.i32, (int32_t)-1, kk);\n'
    '                PipeBarrier<PIPE_V>();\n'
    '                if (nacc > 0) { Duplicate(u.i32, (int32_t)i, nacc); PipeBarrier<PIPE_V>(); }\n'
    '                Cast(u.o0row, u.i32, RoundMode::CAST_NONE, kk);\n'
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
    '                u.counts.SetValue(q, nacc);\n'
    '                pending += (nacc < kk) ? 1 : 0;\n'
    '                PipeBarrier<PIPE_ALL>();\n'
    '                continue;\n'
    '            }\n'
    '        }\n'
    '        for (int j=0; j<(int)nh && count<a.k; ++j) {\n'
)

SHIM = '''
// ===== [v814] 本地门禁 shim 补丁（只对本地 shim 生效，真机不编）—— 抄 v580 L1209-1223 =====
#if defined(FPGATE_LAND)
namespace AscendC {
inline void Cast(LocalTensor<int64_t> dst, const LocalTensor<int32_t> &src, RoundMode, int32_t count)
{
    for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }
}
}
#endif

'''


def main():
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{NEW}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    text = raw.decode("utf-8")
    for old, new, tag in ((SIG_OLD, SIG_NEW, "sig"), (CALL_OLD, CALL_NEW, "call"),
                          (UB_OLD, UB_NEW, "ub"), (HIT_OLD, HIT_FAST, "hit"),
                          ("struct RadiusCellUB {", SHIM + "struct RadiusCellUB {", "shim")):
        assert text.count(old) == 1, (tag, text.count(old))
        text = text.replace(old, new, 1)
    out = text.encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()
    (dst / "NOTES.md").write_text(
        __doc__.split("用法:")[0].replace('"""v814-rowfull', '# v814-rowfull') +
        f"\n## 落盘指纹\n\n- 血统：`{BASE}`\n"
        f"- 本包内核 md5 `{md5}`，{len(out)} B（{len(out)-len(raw):+d} B，**UB 末端 182272 不变**）\n"
        "- 生成：`build/cloud24_mk814.py`；**未发**。\n",
        encoding="utf-8", newline="\n")
    print(f"{NEW} kernel {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()
