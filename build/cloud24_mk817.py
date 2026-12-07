"""v817-f2i —— cells 臂写回段整段向量化（判 `Cast<float→int32>` 真机可用性）

唯一变量（相对 v735-qcells-ncby-n，双变量论证见下）：`RadiusCellExact` 里 cells 臂**最后一批候选**
（`st+len==a.n`）且该行 `count==0`、且 `ids` 里有效 id 是**纯前缀**时，整段走向量：

    Cast(u.i32b, u.hits.ReinterpretCast<float>(), CAST_ROUND, nacc)   // float → int32
    Cast(u.o1row, u.i32b, CAST_NONE, nacc)                            // int32 → int64（v580 已验可用）
    Duplicate(u.i32, (int32_t)i, nacc); Cast(u.o0row, u.i32, CAST_NONE, nacc)
    DataCopyPad(g0/g1, blockLen = nacc*8)                             // 尾槽交给 L2123-2126

⇒ 每查询标量 GM 存从 `2*nacc` 降到 **0**；尾槽一个字节都不写（`counts[q]=nacc`，`RadiusCellGroup`
L2123-2126 之后统一填 `-1`）。

**为什么这是一发值得赌的炮**：千域云 DECOMP（40 reps）测得判题密度下 cells 臂 = 建候选 26% /
精确复核 18% / **标量写回 56%**（≈128 次标量 GM 存/查询）。v814 用「整行镜像 + DMA」替换失败
（判题 c4 `696.0` vs `659.1`），根因已定位：**标量存次数一个没减**（尾槽 47 + 命中 17）+ 每行一次
`SetFlag/WaitFlag<MTE3_V>`。要真减，必须把 id 写成 int64 也向量化，而这只有 `Cast<float→int32>`
一条路。§0.5 的四条 RE 全在「造表」位置（`Muls`/`ArithProgression`/`CreateVecIndex`/`Cast` int↔float
换到 `oIXB` 仍首格 RE），**从没在写回路径上试过 `Cast`**。

**预登记判据**：
- 若 `Cast<float→int32>` 真机可用 ⇒ 写回段 56% → ~5%，预期 c4 `659 → ~330`（**2.0×**）、
  c5 `310 → ~170`（1.8×）⇒ 两格各 +6~7 分，均分 **+1.5 以上**（进前 6，摸前 5）。
- 若 RE（Runtime Error / 首格挂）⇒ 记一条 `[REAL PLATFORM]` 反证，**本条能力线永久关闭**
  （含 query-tile 里任何 int 索引构造），并把 56% 写回段标成「结构不可动」。

双改动的拆分说明：`nacc` 前缀判定 + 尾槽不写 是同一件事的两半（不知道 `nacc` 就不知道写多长；
写长就必须填尾槽）。二者缺一不可，且 `counts/pending` 与标量路径逐值同（否则调用方 `break` 提前）。

用法：python -B build/cloud24_mk817.py
"""
import hashlib
import pathlib
import shutil

BASE = "v735-qcells-ncby-n"
NEW = "v817-f2i"

SIG_OLD = (
    "__aicore__ inline int RadiusCellExact(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,\n"
    "                                      int first, int nq, int used) {\n"
)
SIG_NEW = (
    "__aicore__ inline int RadiusCellExact(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,\n"
    "                                      int first, int nq, int used, int last) {\n"
)

CALL_OLD = "            if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used)) { break; }\n"
CALL_NEW = ("            if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used,"
            "(st+len==a.n)?1:0)) { break; }\n")

UB_OLD = '    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};\n'
UB_NEW = (
    '    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};\n'
    '    // [v817] 命中区镜像缓冲：塞进 `u.plane(0)` 的 8 KiB 死区（Exact 期间 plane/raw/serial\n'
    '    //   都不在用，下一块 slab 会整块重写）⇒ UB 末端仍是 182272，与 v735 同布局。\n'
    '    LocalTensor<int32_t> i32{TPosition::VECCALC, 16*1024, 256};\n'
    '    LocalTensor<int64_t> o0row{TPosition::VECCALC, 16*1024+1024, 256};\n'
    '    LocalTensor<int64_t> o1row{TPosition::VECCALC, 16*1024+1024+2048, 256};\n'
    '    LocalTensor<int32_t> i32b{TPosition::VECCALC, 16*1024+1024+2048+2048, 256};\n'
)

HIT_OLD = (
    '        auto ids = u.hits.ReinterpretCast<float>();\n'
    '        for (int j=0; j<(int)nh && count<a.k; ++j) {\n'
)
HIT_FAST = (
    '        auto ids = u.hits.ReinterpretCast<float>();\n'
    '        // ===== [v817 · 本包唯一机制变量] 命中区整段向量镜像（含 float→int32 转换）=====\n'
    '        //   触发三条：① 本批是该格最后一批（`last`）；② 该行前面一个命中都没写过（`count==0`）；\n'
    '        //   ③ 行基址 32 B 对齐（`DataCopyPad` 要求）。**尾槽不写**：`RadiusCellGroup`\n'
    '        //   L2123-2126 之后按 `counts[q]` 把 `[counts,k)` 填 `-1`。\n'
    '        if (last && count == 0 && (int)a.k <= 256) {\n'
    '            const int kk = (int)a.k;\n'
    '            __gm__ int64_t *p0 = &a.o0[i*a.k];\n'
    '            __gm__ int64_t *p1 = &a.o1[i*a.k];\n'
    '            if ((((uint64_t)(uintptr_t)p0) & 31u) == 0u && (((uint64_t)(uintptr_t)p1) & 31u) == 0u) {\n'
    '                // ① 探前缀：有效 id 必须全在失效 id 之前（候选表尾部的 -1 与 slab 尾部填充 lane\n'
    '                //   都在末尾）且 `ignSame` 下不能有自命中，否则要做压缩。\n'
    '                int nacc = 0;\n'
    '                bool pure = true;\n'
    '                bool seenBad = false;\n'
    '                for (int j=0; j<(int)nh && nacc<kk; ++j) {\n'
    '                    float v = ids.GetValue(j);\n'
    '                    if (v >= 0.0f) {\n'
    '                        if (seenBad || (a.ignSame && (int)v == i)) { pure = false; break; }\n'
    '                        ++nacc;\n'
    '                    } else {\n'
    '                        seenBad = true;\n'
    '                    }\n'
    '                }\n'
    '                // ② 非纯前缀 ⇒ 标量压缩，但只把命中攒进 UB（不写 GM）。\n'
    '                if (!pure) {\n'
    '                    nacc = 0;\n'
    '                    for (int j=0; j<(int)nh && nacc<kk; ++j) {\n'
    '                        float v = ids.GetValue(j);\n'
    '                        if (!(v >= 0.0f)) { continue; }\n'
    '                        int id = (int)v;\n'
    '                        if (a.ignSame && id==i) { continue; }\n'
    '                        u.o1row.SetValue((uint32_t)nacc, (int64_t)id);\n'
    '                        ++nacc;\n'
    '                    }\n'
    '                }\n'
    '                if (nacc > 0) {\n'
    '                    Duplicate(u.i32, (int32_t)i, nacc);\n'
    '                    PipeBarrier<PIPE_V>();\n'
    '                    Cast(u.o0row, u.i32, RoundMode::CAST_NONE, nacc);\n'
    '                    if (pure) {\n'
    '                        PipeBarrier<PIPE_V>();\n'
    '                        Cast(u.i32b, ids, RoundMode::CAST_ROUND, nacc);\n'
    '                        PipeBarrier<PIPE_V>();\n'
    '                        Cast(u.o1row, u.i32b, RoundMode::CAST_NONE, nacc);\n'
    '                    }\n'
    '                    PipeBarrier<PIPE_ALL>();\n'
    '                    {\n'
    '                        GlobalTensor<int64_t> g0;\n'
    '                        GlobalTensor<int64_t> g1;\n'
    '                        g0.SetGlobalBuffer(p0);\n'
    '                        g1.SetGlobalBuffer(p1);\n'
    '                        DataCopyPad(g0, u.o0row, {1, (uint32_t)(nacc*8), 0, 0, 0});\n'
    '                        DataCopyPad(g1, u.o1row, {1, (uint32_t)(nacc*8), 0, 0, 0});\n'
    '                    }\n'
    '                    SetFlag<HardEvent::MTE3_V>(0);\n'
    '                    WaitFlag<HardEvent::MTE3_V>(0);\n'
    '                }\n'
    '                u.counts.SetValue(q, nacc);\n'
    '                pending += (nacc < kk) ? 1 : 0;\n'
    '                PipeBarrier<PIPE_ALL>();\n'
    '                continue;\n'
    '            }\n'
    '        }\n'
    '        for (int j=0; j<(int)nh && count<a.k; ++j) {\n'
)

SHIM = '''
// ===== [v817] 本地门禁 shim 补丁（只对本地 shim 生效，真机不编）=====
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
        __doc__.split("用法:")[0].replace('"""v817-f2i', '# v817-f2i') +
        f"\n## 落盘指纹\n\n- 血统：`{BASE}`\n"
        f"- 本包内核 md5 `{md5}`，{len(out)} B（{len(out)-len(raw):+d} B，**UB 末端 182272 不变**）\n"
        "- 生成：`build/cloud24_mk817.py`；**未发**。\n",
        encoding="utf-8", newline="\n")
    print(f"{NEW} kernel {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()
