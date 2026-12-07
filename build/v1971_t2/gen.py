# -*- coding: utf-8 -*-
"""[v1971-cells-t2] 把 `RadiusCellExactFast` 的「每查询一轮 19 条依赖链 op」改成「每 Tb 条查询一轮」。

只改 ops/radius/v1971-cells-t2/op_kernel/radius.cpp 的一个函数体，其余字节不动。
判据全部用文本锚点（不靠行号），任何锚点缺失即抛错、不写盘。
"""
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
KER = os.path.join(ROOT, 'ops', 'radius', 'v1971-cells-t2', 'op_kernel', 'radius.cpp')

SETUP = '''    // ===== [v1971 · 本包唯一机制变量] T 查询批：把查询维铺满向量宽度 =====
    //   判据来自本仓两条**真机**反证：① `v1938` 把候选长度砍 61%~92%（`al` 大降）却慢 +9%/+12%
    //   ⇒ `RadiusCellExactFast` 的价不在 lane 吞吐上；② `v1961` 去掉逐查询 V→S 只换到 ~0
    //   ⇒ 也不在那条串行链上。剩下唯一与两条都相容的读法：**价 ∝ 每查询的"向量 op 发射轮数"**。
    //   于是把 Tb 条查询塞进一轮 `Tb*al <= 2048` lane 的 op：每查询轮数 ~19 -> ~19/Tb + 常数。
    //   `al >= 1024`（c5 的 1664）⇒ `Tb == 1` ⇒ `canB == false` ⇒ 整个函数退化成父包逐字原样。
    int Tb = 2048 / (al > 0 ? al : 1);
    if (Tb > 4) { Tb = 4; }
    if (Tb < 1) { Tb = 1; }
    const bool canB = (DD == 2) && (used > 0) && (al > 0) && (Tb >= 2) && (nq >= Tb);
    const int tt = Tb * al;                       // <= 2048
    // 批缓冲：全部落在 `DD == 2` 期间已死的区段，**UB 布局一字节不增**
    //   `packed(2)` = [72K,88K) —— 点号恒在 `packed(3)`、坐标只写 `packed(d<DD)` ⇒ DD==2 时从不被写
    //   `plane(2)`  = [32K,40K) —— 同理（`o0tie/o1tie` 在 plane(1) 的 [24K,32K) 死区，不碰这里）
    //   `u.dist`/`u.term`/`u.work` 本来就是这个函数的暂存，改成整批切片使用
    //   `u.raw[2048..)` = `u.dist` 的后半（[112K,120K)），Load 结束即死
    LocalTensor<float> bp0 = u.packed(2);
    LocalTensor<float> bp1 = u.packed(2)[2048];
    LocalTensor<float> bpI = u.plane(2);
    LocalTensor<float> qcB = u.work[2048];
    LocalTensor<float> wB = u.work;
    LocalTensor<float> dB = u.dist;
    LocalTensor<float> tB = u.term;
    LocalTensor<float> iT1B = u.raw[2048];
    if (canB) {
        // 每组一次：把已压实的候选列表首尾铺 `Tb` 份（`Adds(...,0.0f)` 是逐位恒等拷贝）
        for (int t = 0; t < Tb; ++t) {
            Adds(bp0[t*al], u.packed(0), 0.0f, (uint32_t)used);
            Adds(bp1[t*al], u.packed(1), 0.0f, (uint32_t)used);
            Adds(bpI[t*al], u.packed(3), 0.0f, (uint32_t)used);
        }
        PipeBarrier<PIPE_V>();
    }
'''

NEWLOOP = '''        int64_t rowI[32];
        // ---- ① 本批查询的全局号（宽收尾与尾路都要用）----
        for (int qq = 0; qq < rem; ++qq) {
            rowI[qq] = epoch + u.rows.GetValue(first + q0 + qq);
        }
        if (canB) {
            // ---- ② 空槽预填：整批一次（压实只写命中段，`[nh,kk)` 的 `-1` 靠这条）----
            Duplicate(u.work, -1.0f, (uint32_t)(rem * kk));
            // ---- ③ `iT1B`：每条查询的 `(i+1)` 铺 kk 份（o0 行逐 lane 乘数）----
            for (int qq = 0; qq < rem; ++qq) {
                Duplicate(iT1B[qq * kk], (float)(int32_t)(rowI[qq] + 1), (uint32_t)kk);
            }
            PipeBarrier<PIPE_V>();
        }
        int cov = 0;                      // 已走"配对路径"的查询数（恒从 0 起连续）
        {
            int qq = 0;
            while (canB && (qq + Tb) <= rem) {
                const int qa = q0 + qq;
                for (int d = 0; d < 2; ++d) {
                    for (int t = 0; t < Tb; ++t) {
                        Duplicate(qcB[t * al], u.ys.GetValue(d * 512 + qa + t), (uint32_t)al);
                    }
                    PipeBarrier<PIPE_V>();
                    auto tgt = d ? tB : dB;
                    Sub(tgt, d ? bp1 : bp0, qcB, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    Mul(tgt, tgt, tgt, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                }
                Add(dB, dB, tB, (uint32_t)tt);
                PipeBarrier<PIPE_V>();
                // 自身剔除（`ignSame == 1`）：与父包同一串 `Adds/Mul/Mins/Adds/Muls/Add`，
                //   只是 `Tb` 条查询共用一轮；`(j-i)^2` 的逐位精确性论证与父包逐字相同。
                if (a.ignSame) {
                    for (int t = 0; t < Tb; ++t) {
                        Duplicate(qcB[t * al], -(float)(int32_t)(rowI[qq + t]), (uint32_t)al);
                    }
                    PipeBarrier<PIPE_V>();
                    Add(wB, bpI, qcB, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    Mul(wB, wB, wB, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    Mins(wB, wB, 1.0f, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    Adds(wB, wB, -1.0f, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    Muls(wB, wB, -1.0e30f, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    Add(dB, dB, wB, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                }
                // 掩码与压实仍逐查询（掩码宽度必须是该查询自己的 `al` 位）
                for (int t = 0; t < Tb; ++t) {
                    CompareScalar(u.mask, dB[t * al], a.r2, CMPMODE::LE, (uint32_t)al);
                    PipeBarrier<PIPE_V>();
                    uint64_t selv = 0;
                    GatherMask(u.work[(qq + t) * kk].ReinterpretCast<int32_t>(),
                               u.packed(3).ReinterpretCast<int32_t>(),
                               u.mask.ReinterpretCast<uint32_t>(), true, (uint32_t)used,
                               {1,1,0,0}, selv);
                    PipeBarrier<PIPE_V>();
                }
                qq += Tb;
            }
            cov = qq;
        }
        // ---- ④ 宽收尾：`cov` 条查询的 o1/o0 行一次算完（每批 8 条宽 op，与 `Tb` 无关）----
        if (cov > 0) {
            const int covn = cov * kk;
            Cast(u.i32tie, u.work, RoundMode::CAST_ROUND, covn);
            PipeBarrier<PIPE_V>();
            Mins(u.idtie, u.work, 0.0f, covn);
            PipeBarrier<PIPE_V>();
            Adds(u.idtie, u.idtie, 1.0f, covn);
            PipeBarrier<PIPE_V>();
            Mul(u.idtie, u.idtie, iT1B, covn);
            PipeBarrier<PIPE_V>();
            Adds(u.idtie, u.idtie, -1.0f, covn);
            PipeBarrier<PIPE_V>();
        }
        // ---- ⑤ 尾路：不足一批 `Tb` 的查询走父包逐字原样（`canB == false` 时整批都走这里）----
        for (int qq = cov; qq < rem; ++qq) {
            const int64_t i = rowI[qq];
            for (int d=0; d<DD; ++d) {
                auto v = d ? u.term : u.dist;
                Adds(v, u.packed(d), -u.ys.GetValue(d*512+q0+qq), al);
                PipeBarrier<PIPE_V>();
                Mul(v,v,v,al);
                PipeBarrier<PIPE_V>();
                if (d) { Add(u.dist,u.dist,v,al); PipeBarrier<PIPE_V>(); }
            }
            if (a.ignSame) {
                Adds(u.work, u.packed(3), -(float)(int32_t)i, al);
                PipeBarrier<PIPE_V>();
                Mul(u.work, u.work, u.work, al);
                PipeBarrier<PIPE_V>();
                Mins(u.work, u.work, 1.0f, al);
                PipeBarrier<PIPE_V>();
                Adds(u.work, u.work, -1.0f, al);
                PipeBarrier<PIPE_V>();
                Muls(u.work, u.work, -1.0e30f, al);
                PipeBarrier<PIPE_V>();
                Add(u.dist, u.dist, u.work, al);
                PipeBarrier<PIPE_V>();
            }
            CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);
            PipeBarrier<PIPE_V>();
            Duplicate(u.work, -1.0f, (uint32_t)kk);
            PipeBarrier<PIPE_V>();
            uint64_t selv = 0;
            GatherMask(u.work.ReinterpretCast<int32_t>(), u.packed(3).ReinterpretCast<int32_t>(),
                       u.mask.ReinterpretCast<uint32_t>(), true, (uint32_t)used, {1,1,0,0}, selv);
            PipeBarrier<PIPE_V>();
            Cast(u.i32tie[qq*kk], u.work, RoundMode::CAST_ROUND, kk);
            Mins(u.idtie[qq*kk], u.work, 0.0f, kk);
            PipeBarrier<PIPE_V>();
            Adds(u.idtie[qq*kk], u.idtie[qq*kk], 1.0f, kk);
            PipeBarrier<PIPE_V>();
            Muls(u.idtie[qq*kk], u.idtie[qq*kk], (float)(int32_t)(i+1), kk);
            PipeBarrier<PIPE_V>();
            Adds(u.idtie[qq*kk], u.idtie[qq*kk], -1.0f, kk);
            PipeBarrier<PIPE_V>();
        }
'''


def main():
    write = '--write' in sys.argv
    with io.open(KER, 'r', encoding='utf-8', newline='') as f:
        text = f.read()
    assert '\r\n' not in text, 'CRLF in source'
    lines = text.split('\n')

    def find(pred, lo, hi, what):
        for k in range(lo, hi):
            if pred(lines[k]):
                return k
        raise SystemExit('anchor not found: %s' % what)

    dfn = find(lambda s: 'void RadiusCellExactFast(' in s, 0, len(lines), 'def')
    # 函数体尾：下一个模板函数的定义
    endf = find(lambda s: ('inline void RadiusCellGroup(' in s) or ('template<int DD, bool FP16>' in s and k2 > dfn)
                if False else False, dfn + 1, len(lines), 'never') if False else None
    for k2 in range(dfn + 1, len(lines)):
        if 'RadiusCellGroup(' in lines[k2] and 'inline void' in lines[k2]:
            endf = k2
            break
    assert endf, 'function end not found'
    R = find(lambda s: s.strip() == 'int64_t rowI[32];', dfn, endf, 'rowI decl')
    TT = find(lambda s: s.strip() == 'const int tot = rem * kk;', R, endf, 'tot decl')
    QB = find(lambda s: s.strip() == 'if (qb < 1) { qb = 1; }', dfn, R, 'qb clamp')
    old = '\n'.join(lines[R:TT])
    for must in ('Adds(u.idtie[qq*kk], u.idtie[qq*kk], -1.0f, kk);',
                 'GatherMask(u.work.ReinterpretCast<int32_t>()',
                 'for (int qq = 0; qq < rem; ++qq) {',
                 'CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);'):
        if must not in old:
            raise SystemExit('region mismatch, missing: %s' % must)
    print('== 锚点 ==')
    print('  def  @L%d  %s' % (dfn + 1, lines[dfn].strip()[:78]))
    print('  end  @L%d  %s' % (endf + 1, lines[endf].strip()[:78]))
    print('  qb   @L%d  %s' % (QB + 1, lines[QB].strip()))
    print('  rowI @L%d' % (R + 1))
    print('  tot  @L%d' % (TT + 1))
    print('  被替换 %d 行 (L%d..L%d)' % (TT - R, R + 1, TT))
    print('== 旧区段 ==')
    print(old)
    new_lines = lines[:QB + 1] + SETUP.split('\n')[:-1] + lines[QB + 1:R] + \
        NEWLOOP.split('\n')[:-1] + lines[TT:]
    out = '\n'.join(new_lines)
    assert '\r\n' not in out
    print('== 新函数行数 ==  %d' % (len(new_lines)))
    print('  +%d 行 / 文件 %d -> %d B' % (len(out.split('\n')) - len(lines), len(text), len(out)))
    if not write:
        print('DRY RUN（加 --write 落盘）')
        return
    with io.open(KER, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    with io.open(KER, 'rb') as f:
        raw = f.read()
    print('写盘 %d B  \\r\\n=%d' % (len(raw), raw.count(b'\r\n')))
    import hashlib
    print('md5 %s' % hashlib.md5(raw).hexdigest())


main()
