# -*- coding: utf-8 -*-
"""[v2524-c6seg] 生成脚本：段内只装一次行（段级 -1 预填 + 标量补丁）。

唯一机制变量，四件配套：
  1. 段级 `-1` 预填（每 `qchunk=32` 查询一次，不是每查询一次）
  2. 删掉查询循环内的整行装配链（父包每查询 7 条向量 op + 6 道 PipeBarrier<PIPE_V>）
  3. 命中用标量补丁（h≈1.23 ⇒ 2.5 次/查询；UB 标量 7.4 cycle/次）
  4. 每段 1 发 DataCopyPad（父包已经是这样，不改）

只读写 ops/radius/v2524-c6seg/op_kernel/radius.cpp。
"""
import hashlib
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2524-c6seg')
K = os.path.join(PKG, 'op_kernel', 'radius.cpp')

MARK = '// ================= [v2063 · 本包唯一变量] 段末整行装配'
END_SIG = '            SetFlag<HardEvent::V_S>(0);'

NEW = '''            // ================= [v2524 · 本包唯一机制变量] 段内只装一次行 =================
            //  父包（v2063 起）：**每查询** 7 条向量 op 整行装配
            //      （Duplicate×3 + GatherMask×2 + Cast×2，中间 6 道 PipeBarrier<PIPE_V>）
            //      ⇒ `cnq = 32` 查询 × 7 = 224 条向量 op / 段（c6 每查询均摊 ≈ 7×73 = 511 cycle）。
            //  本包：① 段级 `-1` 预填 **每段一次**（`cnslot ≤ 2048` 槽 × 2 列 ⇒ ≤4 条向量 op / 段，
            //            每查询摊薄 ≤ 0.125 条）；
            //        ② 命中槽改**标量补丁**（`h ≈ 1.23` ⇒ 2.5 次/查询，UB 标量 7.4 cycle/次）；
            //        ③ 每查询只留 1 条 `GatherMask`（取压实下标）—— 这条是契约强制的，摊不掉。
            //  契约逐条保持：
            //    · first-K 按扫描序：池按扫描序累积、`GatherMask` 压实保序 ⇒ 前 `nh` 个即前 K；
            //      `nh > kk` 时截断到 `kk`，被截掉的槽保持段级预填的 `-1`。
            //    · 未命中槽 `(-1,-1)`：段级预填给的就是 `int64 -1`（int32 视图填 64 位全 1）。
            //    · 行内 `i` 列 = 本查询号 `qi`，`j` 列 = 点号；`out` 仍是 int64（`sjr`/`sir` 是 int64 视图）。
            //  与已闭线的划界（详见 NOTES.md）：`v649/v650` 是**逐查询**预填、`v838` 是**按序装 (i,id) 对**，
            //    本条是**每 32 查询一次的段级预填 + 逐命中标量补丁**，两者都不是。
            PipeBarrier<PIPE_ALL>();          // 段级唯一一道：等扫描阶段最后一次标量池写（S）落定
            {
                LocalTensor<int32_t> w0i(TPosition::VECCALC, oW0, (uint32_t)(cnslot * 2));
                LocalTensor<int32_t> w1i(TPosition::VECCALC, oW1, (uint32_t)(cnslot * 2));
                Duplicate(w0i, (int32_t)-1, (uint32_t)(cnslot * 2));   // 每 int64 -1 = 低/高 32 位全 1
                Duplicate(w1i, (int32_t)-1, (uint32_t)(cnslot * 2));
            }
            PipeBarrier<PIPE_V>();
#ifdef V2524_C6SEG_PROBE
            ++g_v2524_seg;
            ++g_v2524_prefill;
#endif
            for (int64_t q = 0; q < cnq; ++q) {
                const int64_t qi = cqs0 + q;
                LocalTensor<int32_t> poolq(TPosition::VECCALC,
                    (uint32_t)(oPOOL + (uint32_t)q * PST * 4u), PST);
                LocalTensor<uint32_t> jmq(TPosition::VECCALC,
                    (uint32_t)(oJM + (uint32_t)q * MST), nblk);
                LocalTensor<int64_t> sjr(TPosition::VECCALC,
                    (uint32_t)(oW1 + (uint32_t)(q * kk) * 8u), (uint32_t)kk);
                LocalTensor<int64_t> sir(TPosition::VECCALC,
                    (uint32_t)(oW0 + (uint32_t)(q * kk) * 8u), (uint32_t)kk);
                uint64_t rsv = 0ull;
                if (q > 0) {
                    SetFlag<HardEvent::S_V>(0);        // 上一轮标量补丁读完 `jseq` -> 本轮 GatherMask 才可覆写
                    WaitFlag<HardEvent::S_V>(0);
                }
                GatherMask(jseq, poolq, jmq, true, PST, {1, 1, 0, 0}, rsv);
                SetFlag<HardEvent::V_S>(0);            // 压实结果 -> 标量可读
                WaitFlag<HardEvent::V_S>(0);
                int32_t nh = (int32_t)rsv;
                if (nh > (int32_t)kk) { nh = (int32_t)kk; }          // 契约：first-K 按扫描序截断
#ifdef V2524_C6SEG_PROBE
                g_v2524_nh += (long long)rsv;
                if ((int32_t)rsv > (int32_t)kk) { g_v2524_trunc += (long long)((int32_t)rsv - (int32_t)kk); }
#endif
                for (int32_t s = 0; s < nh; ++s) {
                    const int32_t jv = jseq.GetValue((uint32_t)s);
                    sjr.SetValue((uint32_t)s, (int64_t)jv);
                    sir.SetValue((uint32_t)s, (int64_t)qi);
                }
#ifdef V2524_C6SEG_PROBE
                g_v2524_patch += (long long)nh;
#endif
            }
'''

PROBE = '''#ifdef V2524_C6SEG_PROBE
// ===== [v2524-c6seg] 活性证据计数器（与 v2007 C3AN 探针同款静态计数）=====
static long long g_v2524_launch  = 0;   // 进入本臂次数（判题拓扑 bn=40 ⇒ 40）
static long long g_v2524_seg     = 0;   // 段数 = 外层 `qoff` 迭代次数
static long long g_v2524_prefill = 0;   // 段级 `-1` 预填次数（断言 == g_v2524_seg）
static long long g_v2524_patch   = 0;   // 标量补丁次数（断言 == g_v2524_nh）
static long long g_v2524_nh      = 0;   // Σ 压实命中数（= 写出的命中槽数）
static long long g_v2524_trunc   = 0;   // 被 kk 截掉的槽数（>0 说明 first-K 截断真跑过）
static long long g_v2524_dcp     = 0;   // `DataCopyPad` 发数（每段 = 2×ceil(cnslot/WSLOT4)）
static long long g_v2524_queries = 0;   // 本臂处理查询总数
static long long g_v2524_loopop  = 0;   // 查询循环内执行的向量 op 数（本包应为 1/查询 = GatherMask）
#endif
'''

PROBE_ANCHOR = ('template <int DD, bool FP16, typename HT = half>\n'
                '__aicore__ __attribute__((noinline)) bool RadiusTile4Scan(')


def main():
    b = open(K, 'rb').read()
    t = b.decode('utf-8')
    assert t.count(MARK) == 1, '锚点命中 %d 次' % t.count(MARK)
    # 1) 定位块：[MARK 行, 其后首个 END_SIG 行) 之间（含 for 的收尾 `}`）
    L = t.split('\n')
    i0 = next(i for i, l in enumerate(L) if MARK in l)
    i1 = next(i for i in range(i0 + 1, len(L)) if L[i] == END_SIG)
    span = L[i0:i1]
    assert any('Cast(sjr' in l for l in span), 'span 里没有 Cast(sjr'
    assert any('Cast(sir' in l for l in span), 'span 里没有 Cast(sir'
    assert span[-1].strip() == '}', 'span 末行不是 for 的收尾: %r' % span[-1]
    old_n = len(span)
    newL = NEW.split('\n')
    if newL and newL[-1] == '':
        newL = newL[:-1]
    L2 = L[:i0] + newL + L[i1:]
    t2 = '\n'.join(L2)

    # 2) 探针计数器声明：插在 RadiusTile4Scan 定义之前
    assert t2.count(PROBE_ANCHOR) == 1
    t2 = t2.replace(PROBE_ANCHOR, PROBE + PROBE_ANCHOR)

    # 2b) 探针增量：进臂计数（与 v2007 同址）+ 每段 DataCopyPad 发数
    A_LAUNCH = ('#ifdef V2007_C3AN_PROBE\n'
                '        ++g_v2007_launch;\n'
                '        g_v2007_queries += (long long)nq;\n'
                '#endif\n')
    N_LAUNCH = (A_LAUNCH +
                '#ifdef V2524_C6SEG_PROBE\n'
                '        ++g_v2524_launch;\n'
                '        g_v2524_queries += (long long)nq;\n'
                '#endif\n')
    assert t2.count(A_LAUNCH) == 1, 'launch 锚点 %d 次' % t2.count(A_LAUNCH)
    t2 = t2.replace(A_LAUNCH, N_LAUNCH)

    A_DCP = '                DataCopyPad(gw1[csbase + f], v1, cp);\n'
    N_DCP = (A_DCP +
             '#ifdef V2524_C6SEG_PROBE\n'
             '                g_v2524_dcp += 2;   // 本迭代发 2 发（gw0 / gw1）\n'
             '#endif\n')
    assert t2.count(A_DCP) == 1, 'dcp 锚点 %d 次' % t2.count(A_DCP)
    t2 = t2.replace(A_DCP, N_DCP)

    # 3) 写回
    with io.open(K, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t2)

    ob = t2.encode('utf-8')
    ol = t2.count('\n')
    print('替换块 %d 行 -> %d 行（%+d）' % (old_n, len(newL), len(newL) - old_n))
    print('文件 %d B / %d 行 / md5 %s' % (len(ob), ol, hashlib.md5(ob).hexdigest()))
    print('CRLF=%d 裸CR=%d ctrl=%d'
          % (ob.count(b'\r\n'), ob.count(b'\r') - ob.count(b'\r\n'),
             len([c for c in t2 if ord(c) < 0x20 and c not in '\n\t'])))
    print('四件配套自查：段级预填=%d 处 / 标量补丁=%d 处 / 段级 DataCopyPad 循环=%d 处 / 查询内 Cast=%d 处'
          % (t2.count('Duplicate(w0i'), t2.count('sir.SetValue'), t2.count('for (int64_t f = 0; f < cnslot'),
             t2[i0:i0 + 9000].count('Cast(')))


if __name__ == '__main__':
    main()
