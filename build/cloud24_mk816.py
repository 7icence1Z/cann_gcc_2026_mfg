"""v816-hitsonly —— 只写命中区 `[0,nacc)`，尾槽交回 L2123-2126

唯一变量（相对 v735-qcells-ncby-n）：`RadiusCellExact` 里 cells 臂**最后一批候选**
（`st+len==a.n`）且该行 `count==0` 时，把逐槽标量 GM 存换成：

  ① 纯前缀（`ids` 里有效 id 全在失效 id 之前，且 `!ignSame` 或没有自命中）⇒ **零标量存**：
     `Duplicate(i32,i,nacc)` → `Cast<int64>` 落 `o0row`；`Cast<int64←int32>(o1row, u.hits)` 落 `o1row`；
  ② 否则退回标量，但只把命中**攒进 UB**（不写 GM），再同一对 `DataCopyPad` 出去。

两条共同的关键点：**尾槽一个字节都不写**——`RadiusCellGroup` L2123-2126 在我之后按
`counts[q]` 统一把 `[counts,k)` 填 `-1`，所以 `blockLen` 只到 `nacc*8`。

为什么不是 v814 的路子：v814 把整行 `kk` 槽都写了（含 47 个尾槽 `-1`），标量存次数没减
⇒ 判题 c4 `696.0` vs 基线 `659.1`（**慢 5.6%**）、c5 `321.0` vs `310.2`（慢 3.5%）。本包把
标量存从 `2*nacc + 2*(kk-nacc)` 降到 `0`（纯前缀行）或 `nacc`（压缩行）。

`counts[q]` / `pending` 与标量路径同值（否则调用方 `RadiusCellGroup` 会按 `pending==0` 提前 `break`）。

用法：python -B build/cloud24_mk816.py
"""
import hashlib
import pathlib
import shutil

BASE = "v735-qcells-ncby-n"
NEW = "v816-hitsonly"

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
    '    // [v816] 命中区镜像缓冲：塞进 `u.plane(0)` 的 8 KiB 死区（Exact 期间 plane/raw/serial\n'
    '    //   都不在用，下一块 slab 会整块重写）⇒ UB 末端仍是 182272，与 v735 同布局。\n'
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
    '        // ===== [v816 · 本包唯一机制变量] 命中区 [0,nacc) 向量镜像 + 两次 DMA =====\n'
    '        //   触发三条：① 本批是该格最后一批（`last`）；② 该行前面一个命中都没写过（`count==0`）；\n'
    '        //   ③ 行基址 32 B 对齐（`DataCopyPad` 要求）。\n'
    '        //   **尾槽不写**：`RadiusCellGroup` L2123-2126 之后按 `counts[q]` 把 `[counts,k)` 填 `-1`。\n'
    '        if (last && count == 0 && (int)a.k <= 256) {\n'
    '            const int kk = (int)a.k;\n'
    '            __gm__ int64_t *p0 = &a.o0[i*a.k];\n'
    '            __gm__ int64_t *p1 = &a.o1[i*a.k];\n'
    '            if ((((uint64_t)(uintptr_t)p0) & 31u) == 0u && (((uint64_t)(uintptr_t)p1) & 31u) == 0u) {\n'
    '                // ① 先探：有效 id 必须是「纯前缀」（失效 id 只会出现在尾巴：候选表尾部补的 -1\n'
    '                //   与 slab 尾部填充 lane）。是前缀 ⇒ 结构上等价于标量循环的前 count 个接受项。\n'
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
    '                // ② 非纯前缀（`ignSame` 自命中、或失效 id 夹在中间）⇒ 标量压缩，只攒 UB 不写 GM。\n'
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
    '                    PipeBarrier<PIPE_V>();\n'
    '                    if (pure) { Cast(u.o1row, u.hits, RoundMode::CAST_NONE, nacc); }\n'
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
// ===== [v816] 本地门禁 shim 补丁（只对本地 shim 生效，真机不编）—— 抄 v580 L1209-1223 =====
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
        __doc__.split("用法:")[0].replace('"""v816-hitsonly', '# v816-hitsonly') +
        f"\n## 落盘指纹\n\n- 血统：`{BASE}`\n"
        f"- 本包内核 md5 `{md5}`，{len(out)} B（{len(out)-len(raw):+d} B，**UB 末端 182272 不变**）\n"
        "- 生成：`build/cloud24_mk816.py`；**未发**。\n",
        encoding="utf-8", newline="\n")
    print(f"{NEW} kernel {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()
