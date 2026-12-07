# -*- coding: utf-8 -*-
"""[v799-hitrow] 判题密度下**命中写回整行向量化**：把每行 K 槽从「2·K 次标量 GM 存」换成「2 次 `DataCopyPad`」。

## 为什么（今天的三个硬读数，全部同 run A/B/A）

1. `[判]` v737（内核 = v735，只把 `armWorth` 置 false）：c4 `1302.940` / c5 `908.510`，而 v735/v794 是
   `636.7/646.7` 与 `312.7/318.0` ⇒ **cells 臂在判题机上确实在跑**（2.05× / 2.86×）。c3/c6 不动 ⇒ 不在该臂。
2. `[机]` 同一个判题代理 fixture（`ab24_c4_fp32_20000_6000_64_2`，**稠密 r=2.0，v735 = 622 µs**，
   与判题机 c4 的 636 µs 只差 2%）上三分：
   - `v742-probe-build`（建候选 + 复核，不写回）= **85.9 µs（14%）**
   - `v743-probe-nostore`（不写回）= **363.2 µs**
   ⇒ **写回 259 µs = 42%**，且全是**命中写回**（`o0` 重复 `i`、`o1` 逐个 id）。
3. `[判]` v794（把尾槽 `-1` 改成协作预填 + 删掉尾循环）在判题机上**零变化**，在稠密箱上也是 632→623：
   ⇒ 判题机 c4/c5 的行**被命中填满**（`RadiusCellExact` L2036 `if (count == a.k) continue;` 直接跳过），
   **尾槽根本没有存**，所以能省的只剩命中写回。这与 AGENTS §0.0「命中率 10~20%」的旧口径冲突，
   **以判题读数为准**（旧口径来自 v741 的间接推断，已作废）。

## 唯一变量

`op_kernel/radius.cpp`：
① `RadiusCellUB` 尾部加三个张量（`i32` 1024 B + `o0row`/`o1row` 各 2048 B = 5 KiB，UB 还剩 10 240 B）；
② `RadiusCellExact` 在 `GatherMask` 之后加一条**整行填满**快路径：
   `!ignSame && count==0 && nh>=k && k<=256 && (k&3)==0` ⇒ 本 packet 的前 k 个命中就是 first-K 的答案
   ⇒ `Duplicate(int32)`+`Cast(i64←i32)` 铺 `o0` 行（`i` 在整行是常量）、前 k 个 id 两次 `Cast` 加宽成 int64 铺 `o1` 行、
   两次 `DataCopyPad`（基址 `i*k*8` 是 64 B 整数倍、长度 `k*8` 是 32 B 整数倍），`count=k`，`continue`。
   任一条不满足 ⇒ **原标量循环原封不动**（fail-closed）。
③ `#if defined(FPGATE_LAND)` 下一份 `Cast(int64←int32)` / `Cast(int32←float)` 门禁 shim 补丁
   （**逐字抄 `v580-c3hunt` L1216-1223**，真机上被预处理删掉，走 `dav_c220/..._vconv_impl.h:975` 白名单真实现）。

## 为什么不是已封方向

- §0.5 第 4 条关的是「`QMc` 收窄窗口」「靠空槽比例吃收益」「只换一种批量 `DataCopy`」；§0.5 第 5 条的
  「`Cast`+bulk `Copy` 取出（`v378`）」是**每查询一次 GM DMA 取 hits**（跨核/对齐都不成立）。
  本条是**在 cells 臂内核内**、行基址天然 64 B 对齐的整行落盘，是 AGENTS §0.2 与审计都点名「没测过」的
  「命中先攒进 UB、再按输出行分段落盘」。
- 也不是 v626/v639 的「空槽预填」（那两条只动空槽；本条动**命中槽**），不是 v604-msbulk 的 NP 块批量。

## 预期与预登记判据

- 每行 2·k 次标量存（≈24 cyc/次）+ k 次 V→S 取出，换成 2 次 `DataCopyPad` + 3 条短向量指令
  ⇒ 判题代理（622 µs，写回 259 µs）预期 **−15%~−30%**。
- **判据**：箱上 `r=2.0` 稠密 fixture 比 v735 快 **≥8%**、`r=0.126` 不慢 >2%、`verify` 全 `PASS` ⇒ 才发炮。
- 反证条件：若稠密 fixture 上快但**判题机不动**，则说明 `count==0 && nh>=k` 在判题机上不成立（行不是"一个
  packet 内填满"），本条作废，写进 FACTS。

用法: python -X utf8 -B build/cloud24_mk799.py
"""
import hashlib
import pathlib
import shutil

BASE = "v735-qcells-ncby-n"
NEW = "v799-hitrow"
KMD5_BASE = "DEDA94B5A45279914314F687E144A922"

UB_OLD = '    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};\n'
UB_NEW = (
    '    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};\n'
    '    // [v799] 命中写回整行向量化：i32 中转 + 两行 int64（Duplicate 不支持 int64，见 v580 真机报错原文）\n'
    '    LocalTensor<int32_t> i32{TPosition::VECCALC, 182272, 256};\n'
    '    LocalTensor<int64_t> o0row{TPosition::VECCALC, 183296, 256};\n'
    '    LocalTensor<int64_t> o1row{TPosition::VECCALC, 185344, 256};\n'
)
ASSERT_OLD = 'static_assert(170*1024+6144+512*4 <= 192512, "query-cell UB end");\n'
ASSERT_NEW = (
    'static_assert(170*1024+6144+512*4 <= 192512, "query-cell UB end");\n'
    'static_assert(185344+256*8 <= 192512, "v799 hit-row buffers");\n'
)

SHIM = '''
// ===== [v799] 本地门禁 shim 补丁（**只对本地 shim 生效，真机一个字节都不编**）=====
//   `build/_suite_vec.py` 的 B 列用 `build/research/2dtile/shim2dt.h` 做真语义替身，那份 shim 只有
//   `Cast(float<->half)`；本包要用 `Cast(int64<-int32)` 与 `Cast(int32<-float)`。逐字抄 v580 L1209-1223
//   （真机已 rc=0：`Tuple<int64_t,int32_t>` 在 `dav_c220/kernel_operator_vec_vconv_impl.h:975` 白名单里）。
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
    '        // ===== [v799 · 本包唯一变量] 整行在**本次 packet 内**填满 ⇒ 前 k 个命中就是 first-K 答案\n'
    '        //   条件全 fail-closed：不开 ignore_same_index（否则要逐命中剔除 j==i）、count==0（否则要在\n'
    '        //   行内追加，起点 `i*k+count` 不是 32 B 整数倍）、nh>=k、k<=256（UB 槽数）、k%4==0（行宽 32 B 倍）。\n'
    '        //   `o0` 行在整条查询内恒为 i ⇒ 一条 Duplicate 铺满；`o1` 行 = 前 k 个 id，两次 Cast 加宽到 int64。\n'
    '        if (!a.ignSame && count == 0 && (int)nh >= (int)a.k && a.k <= 256 && (a.k & 3) == 0) {\n'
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
SHIM_ANCHOR = 'struct RadiusCellUB {'


def main():
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{NEW}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    assert hashlib.md5(raw).hexdigest().upper() == KMD5_BASE, hashlib.md5(raw).hexdigest()
    text = raw.decode("utf-8")
    for old, new, tag in ((SHIM_ANCHOR, SHIM + SHIM_ANCHOR, "shim"),
                          (UB_OLD, UB_NEW, "ub"),
                          (ASSERT_OLD, ASSERT_NEW, "assert"),
                          (HIT_OLD, HIT_NEW, "hit")):
        assert text.count(old) == 1, (tag, text.count(old))
        text = text.replace(old, new, 1)
    out = text.encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()
    (dst / "NOTES.md").write_text(
        __doc__.split("用法:")[0].replace('"""[v799-hitrow]', "# v799-hitrow") + "\n"
        f"## 落盘指纹\n\n- 血统：`{BASE}`（内核 md5 `{KMD5_BASE}`，160 736 B）\n"
        f"- 本包内核 md5 `{md5}`，{len(out)} B（{len(out) - len(raw):+d} B）\n"
        "- 生成脚本：`build/cloud24_mk799.py`；**未发**。\n",
        encoding="utf-8", newline="\n")
    print(f"{NEW} kernel {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()
