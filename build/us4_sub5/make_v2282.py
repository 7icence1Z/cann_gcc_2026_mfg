# -*- coding: utf-8 -*-
"""[v2282] 从 v2265-c5-postS-ign 复制并打 P0 补丁（单 lane 屏蔽搬进掩码域）。

唯一变量（相对 v2265）：
  ① c2 回退：`segA = false`（沿用 v2266/v2276 的已验证回退，与 v2276 逐字同式）
  ② [new] `ignore_same_index` 的 5 条全宽向量罚链 -> CompareScalar(NE) + And<uint16_t>
  ③ [配套] `mskB` 仅 D=3 抬 512 -> 1024（第二个掩码面 msk2 的落地空间；D=2 布局逐字节不动）

一切文本改写走本脚本（AGENTS §7.1c：不在 pwsh 字符串里拼反引号）。
"""
import io
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2265-c5-postS-ign')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2282-c5-andmask')
K = os.path.join(DST, 'op_kernel', 'radius.cpp')

if not os.path.isdir(DST):
    shutil.copytree(SRC, DST)
    print('copied ->', DST)

txt = io.open(K, encoding='utf-8', newline='').read()
n0 = len(txt)


def sub(old, new, cnt=1):
    global txt
    got = txt.count(old)
    assert got == cnt, 'anchor hits %d (want %d): %s' % (got, cnt, old[:90])
    txt = txt.replace(old, new)


# ---------------------------------------------------------------- ① segA = false
sub("    const bool segA = a.seg && (a.bx > 1) && (a.by > 0) && (DD == 2) && (!FP16) && (kk < 64) && (!gate322);",
    "    // [v2282] `segA` 整臂关闭（与 v2266/v2276 逐字同式）：`v2136` 的 segA 在 `bx=2 ∧ by=2 ∧ k=32`\n"
    "    //   上返回 golden DIFF（3 例），而 34 例套件的 c2 用的是 `k=8` ⇒ 永久覆盖缺口。\n"
    "    //   本包不碰 c2 的新机制，只要它走已验证的 probe 支（三区序）。\n"
    "    const bool segA = false;  (void)gate322;")

# ---------------------------------------------------------------- ③ mskB（仅 D=3）
sub("    static constexpr int mskB = 512;     // [v2045] 掩码字节：`w <= pcap <= 4096` lane ⇒ 512 B",
    "    // [v2282] `mskB` 仅 D=3 抬到 1024：新增的第二个掩码面 `msk2` 需要 `w/8` 字节\n"
    "    //   （c5 `w = 2496` ⇒ 312 B）；D=2 的 `w` 可到 4096 ⇒ 单面就要 512 B、两个面放不下，\n"
    "    //   所以 D=2 **不启用**掩码域路径（保留旧 5-op 链），`mskB` 与整条布局逐字节不动。\n"
    "    static constexpr int mskB = (DD == 2) ? 512 : 1024;   // [v2045] 掩码字节（v2282: D=3 双面）")

# ---------------------------------------------------------------- ③ msk2 面
sub("    LocalTensor<uint8_t>  msk  {TPosition::VECCALC, oMK, mskB};",
    "    LocalTensor<uint8_t>  msk  {TPosition::VECCALC, oMK, mskB};\n"
    "    // [v2282] 第二个掩码面：`[oMK + 512, oMK + 1024)`（即 D=3 的 mskB=1024 的后半块）。\n"
    "    //   D=2 的 mskB 仍是 512 ⇒ 本面别名到 `msk` 自己（不越界、不进 oHT），\n"
    "    //   且 D=2 永不进入使用它的分支。容量写死 512 B：`w <= wcap = 2560` ⇒\n"
    "    //   `m16 = (((w+15)>>4)+15)&~15 <= 160` 个 uint16 = **320 B** ≤ 512，留两倍余量。\n"
    "    LocalTensor<uint8_t>  msk2 {TPosition::VECCALC, (DD == 2) ? oMK : (oMK + 512), 512};")

# ---------------------------------------------------------------- ② 罚链 -> 掩码域
sub("""                    if (spOK && a.ignSame) {""",
    """                    // [v2282 · 唯一变量] 本批的 `ignore_same_index` 是否走了**掩码域**（False ⇒ 未走，
                    //   后面的 `And` 必须跳过，否则会把野的 msk2 与刚写好的 msk 相与 ⇒ 直接 WA）。
                    bool neMsk = false;
                    if (spOK && a.ignSame) {""")

sub("""                        if ((!postS) && (a.r2 < 1.0e29f)) {""",
    """                        if ((!postS) && (a.r2 < 1.0e29f)) {""")

sub("""                        } else {
                        for (int32_t ts = 0; ts < nb; ++ts) {
                            const int32_t qi2 = (int32_t)u.qif.GetValue((uint32_t)(q + ts));
                            Adds(tB[ts * as], u.ppj, -(float)(int32_t)qi2, al);
                        }
                        PipeBarrier<PIPE_V>();
                        Mul(tB, tB, tB, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        Mins(tB, tB, 1.0f, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        Adds(tB, tB, -1.0f, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        Muls(tB, tB, -1.0e30f, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        Add(dB, dB, tB, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        }
                    }
                    CompareScalar(u.msk, dB, a.r2, CMPMODE::LE, (uint32_t)w);
                    PipeBarrier<PIPE_V>();""",
    """                        } else {
                        for (int32_t ts = 0; ts < nb; ++ts) {
                            const int32_t qi2 = (int32_t)u.qif.GetValue((uint32_t)(q + ts));
                            Adds(tB[ts * as], u.ppj, -(float)(int32_t)qi2, al);
                        }
                        PipeBarrier<PIPE_V>();
                        // ===== [v2282 · 唯一变量] 单 lane 屏蔽从"距离域"搬进"掩码域" =====
                        //   旧链（5 条全宽向量 op，代价 5w lane）的净效果是
                        //      `dB[lane] += 1e30 当且仅当 u.ppj[lane] == qi`
                        //   （`t = ppj - qi` 为整数差 ⇒ `t*t ∈ {0,1,4,...}` ⇒ `Mins(·,1) = [t==0]`
                        //    ⇒ `(·-1)*(-1e30) = [t==0 ? +1e30 : 0]`，见 v2217 注释）。
                        //   它只为了**清掉一个 bit**，却要对 w 个 lane 做 5 条 op ⇒ 纯废料。
                        //   新写法：`tB` 里已经是 `ppj - qi`（整数可精确表示，≤ 2^24 ⇒ 差精确）
                        //    ⇒ `CompareScalar(NE, 0)` 得到"非本点"掩码，再与 `dB <= r2` 掩码按位与。
                        //   官方 `And`（Atlas A2 只支持 uint16_t/int16_t）：
                        //     template <typename T> void And(const LocalTensor<T>& dst,
                        //         const LocalTensor<T>& src0, const LocalTensor<T>& src1, const int32_t& count);
                        //   掩码是**位压缩**的（`CompareScalar` 产出，`GatherMask` 按 `[(tq*as)/32]` 读
                        //   ⇒ 1 bit/lane，LSB-first 已由 v653-bitscan 证实）⇒ 按 `w/16` 个 uint16 计、
                        //   向上对齐到 16 个 uint16（= 32 B 写粒度）。
                        //   `tB` 的 `[ts*as + al, (ts+1)*as)` 是**上一批的残留**，但 `GatherMask` 每条只读
                        //   `< al` 位 ⇒ 与野 bit 无关（与本文件已有的 `CompareScalar(dB, LE, w)` 同前提）。
                        if (DD == 3) {
                            CompareScalar(u.msk2, tB, 0.0f, CMPMODE::NE, (uint32_t)w);
                            PipeBarrier<PIPE_V>();
                            neMsk = true;
                        } else {
                            Mul(tB, tB, tB, (uint32_t)w);
                            PipeBarrier<PIPE_V>();
                            Mins(tB, tB, 1.0f, (uint32_t)w);
                            PipeBarrier<PIPE_V>();
                            Adds(tB, tB, -1.0f, (uint32_t)w);
                            PipeBarrier<PIPE_V>();
                            Muls(tB, tB, -1.0e30f, (uint32_t)w);
                            PipeBarrier<PIPE_V>();
                            Add(dB, dB, tB, (uint32_t)w);
                            PipeBarrier<PIPE_V>();
                        }
                        }
                    }
                    CompareScalar(u.msk, dB, a.r2, CMPMODE::LE, (uint32_t)w);
                    PipeBarrier<PIPE_V>();
                    if (neMsk) {
                        // `w` 个 bit ⇔ `w/16` 个 uint16，向上取到 16 的倍数（32 B）
                        And(u.msk.template ReinterpretCast<uint16_t>(),
                            u.msk.template ReinterpretCast<uint16_t>(),
                            u.msk2.template ReinterpretCast<uint16_t>(),
                            (int32_t)((((int32_t)w + 15) >> 4) + 15) & ~15);
                        PipeBarrier<PIPE_V>();
                    }""")

io.open(K, 'w', encoding='utf-8', newline='\n').write(txt)
print('kernel: %d -> %d B (delta %+d)' % (n0, len(txt), len(txt) - n0))
assert '\r\n' not in txt
