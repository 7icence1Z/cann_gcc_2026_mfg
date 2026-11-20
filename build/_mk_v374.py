"""第 163 炮 v374-vecidx 的生成器（唯一变量：恒等表 ixs 用 CreateVecIndex 造）。

从基点包复制整树，只改 op_kernel/radius.cpp 里的一处：
    for (uint32_t e = 0; e < ntab; ++e) { ixs.SetValue(e, (int32_t)e); }
→   CreateVecIndex(ixs, (int32_t)0, ntab);

用法：
    python -B build/_mk_v374.py                 # 默认基点 v373-ntab
    python -B build/_mk_v374.py v373-ntab

纪律：文本一律 UTF-8 + LF（newline='' 读写，不做换行翻译）。
"""
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
PKG = "v374-vecidx"
BASE = sys.argv[1] if len(sys.argv) > 1 else "v373-ntab"

OLD = (
    "    // [v358] 恒等表 ixs[e] = e（GatherMask 的 src）。标量建表 = v327 的真机形态；\n"
    "    //   一次性、每核 2048 次 SetValue，相对稠密扫的 M·n 成本可忽略。\n"
    "    for (uint32_t e = 0; e < ntab; ++e) { ixs.SetValue(e, (int32_t)e); }\n"
)

NEW = """    // ===== [v374 · 第 163 炮] 恒等表改 CreateVecIndex 造（本炮唯一变量）=====
    // 逐元素等价：`CreateVecIndex(ixs,(int32_t)0,ntab)` 写 ixs[e] = 0 + e = e，
    //   与 v373 那行标量循环（ixs.SetValue(e,(int32_t)e)）逐位相同。
    //
    // 真机逐字签名（**CANN 9.2.1 / 910B3 实机取证**，2026-11-20，非抄文档）：
    //   asc/impl/basic_api/kernel_operator_vec_createvecindex_intf_impl.h:43
    //     template <typename T>
    //     __aicore__ inline __in_pipe__(S) __out_pipe__(V) void CreateVecIndex(
    //         LocalTensor<T>& dst, const T& firstValue, uint64_t mask,
    //         uint8_t repeatTime, uint16_t dstBlkStride, uint8_t dstRepStride);
    //   ASCENDC_ASSERT 的 SupportType<T, half, int16_t, float, int32_t> ⇒ int32_t 在白名单里。
    //   三参重载的真机用法：asc/impl/adv_api/detail/sort/topk/topk_3510_impl.h:1296
    //     CreateVecIndex(indexSrcTmp, static_cast<int32_t>(0), topKInfo.inner);
    //
    // 为什么敢放这个位置（"造表位置有罪"这条 4 连败结论本炮在证伪）：
    //   ① 它 `__in_pipe__(S)` ⇒ 走**标量管道**，不占向量管道；而炸掉的三发
    //      （第 157 炮 int32 `Muls`、第 159 炮 `Cast`、第 160 炮 `ArithProgression`）
    //      **全是 V 管道**。
    //   ② `ArithProgression` 的真身只有 `adv_api/detail/index/arithprogression/
    //      arithprogression_3510_impl.h`（`_3510_` = 新架构专用，内部是 `__simd_vf__`
    //      + `Reg::` 寄存器风格）⇒ 它在 **c220（910B3）上很可能根本不存在**，
    //      那一发的 RE 是"API 不存在"，不是"位置有毒"。
    //   ③ 三参形式在**本仓**有真机活先例：`v344-seggm-grid` L1370
    //      `CreateVecIndex(ix, (int32_t)s, al)`（在 `RadiusVecGateScan` 最内层每查询循环里，
    //      不在任何 `#if` 内）⇒ 该签名在判题机上**能编译**、在真机上**能执行**，双证。
    //
    // 越界/垃圾元素的可证性（32 B 写粒度律）：
    //   向量写按 32 B 上取整 ⇒ 实际写 ceil(ntab/8)*8 个 int32。而 ntab = min(NB,n) ≤ NB = 2048，
    //   NB 是 8 的整数倍 ⇒ ceil(ntab/8)*8 ≤ NB ⇒ **永不越出 `oIX` 槽（NB*4 B）**。
    //   表尾垃圾项恒不被读：两张表的读点只有 `Gather(...,nvu)` 与 `GatherMask(...,nvu)`，
    //   而 nvu ≤ min(n-nbase, NB) 且 nbase ≥ 0 ⇒ 读到的下标 < ntab（v373 已立此证）。
    //
    // 收益：每核省 ntab 次标量 SetValue。v373 实测两张表合计约 c1 8.6 / c7 11 / c2 15.6 µs，
    //   本炮只摘掉其中 ixs 那张 ⇒ 预期 c1/c7/c2 各减约 4.3 / 5.5 / 7.8 µs。
    CreateVecIndex(ixs, (int32_t)0, ntab);
    PipeBarrier<PIPE_ALL>();   // S 管写 UB → 后续 V 管（GatherMask 在 L1178 读它）显式定序
"""


def main():
    src = ROOT / "ops" / "radius" / BASE
    dst = ROOT / "ops" / "radius" / PKG
    if not src.is_dir():
        sys.exit("base missing: %s" % src)
    if dst.exists():
        import shutil

        shutil.rmtree(dst)
    import shutil

    shutil.copytree(src, dst)

    kpath = dst / "op_kernel" / "radius.cpp"
    with open(kpath, "r", encoding="utf-8", newline="") as fh:
        text = fh.read()
    cnt = text.count(OLD)
    if cnt != 1:
        sys.exit("OLD block occurrence = %d (must be 1); 基点不对或已被改过" % cnt)
    text = text.replace(OLD, NEW)
    with open(kpath, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)

    raw = kpath.read_bytes()
    print("BASE = %s" % BASE)
    print("PKG  = ops/radius/%s" % PKG)
    print("radius.cpp: %d B, LF=%d, CRLF=%d" % (len(raw), raw.count(b"\n"), raw.count(b"\r\n")))
    print("CreateVecIndex 出现 %d 次 / ixs.SetValue 残留 %d 次"
          % (text.count("CreateVecIndex("), text.count("ixs.SetValue(")))


if __name__ == "__main__":
    main()
