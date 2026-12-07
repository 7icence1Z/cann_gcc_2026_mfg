import shutil
from pathlib import Path

src = Path('ops/radius/v1985-all8-turbo')
dst = Path('ops/radius/v1986-c5-widemagic')
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)

kpath = dst / 'op_kernel/radius.cpp'
s = kpath.read_text(encoding='utf-8')

old_block = '''        if (canB) {
            // ---- ③ `iT1B`：每条查询的 `(i+1)` 铺 kk 份（o0 行逐 lane 乘数）----
            for (int qq = 0; qq < rem; ++qq) {
                Duplicate(iT1B[qq * kk], (float)(int32_t)(rowI[qq] + 1), (uint32_t)kk);
            }
            PipeBarrier<PIPE_V>();
        }'''

new_block = '''        // [v1986] 对全部 rem 条查询统一铺 iT1B（无论 canB 真假，c5 也能吃宽收尾 magic 链！）
        //   注意安全前提：尾路压实落点为 u.work[qq * kk]，要求 (rem-1)*kk + used <= 4096；
        //   当 used > 3584 时退回逐查询 magic 链以绝对防止 u.work 越界。
        const bool wideTail = (used <= 3584);
        if (canB || wideTail) {
            for (int qq = 0; qq < rem; ++qq) {
                Duplicate(iT1B[qq * kk], (float)(int32_t)(rowI[qq] + 1), (uint32_t)kk);
            }
            PipeBarrier<PIPE_V>();
        }'''

assert s.count(old_block) == 1
s = s.replace(old_block, new_block, 1)

old_tail = '''        // ---- ④ 宽收尾：`cov` 条查询的 o1/o0 行一次算完（每批 8 条宽 op，与 `Tb` 无关）----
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
        }'''

new_tail = '''        // ---- ④ 尾路 + 统一宽收尾（v1986：c5 也能把 5×rem 次逐查询 magic 合并成 5 次宽 op！）----
        if (wideTail) {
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
                    Adds(u.term, u.packed(3), -(float)(int32_t)i, al);
                    PipeBarrier<PIPE_V>();
                    Mul(u.term, u.term, u.term, al);
                    PipeBarrier<PIPE_V>();
                    Mins(u.term, u.term, 1.0f, al);
                    PipeBarrier<PIPE_V>();
                    Adds(u.term, u.term, -1.0f, al);
                    PipeBarrier<PIPE_V>();
                    Muls(u.term, u.term, -1.0e30f, al);
                    PipeBarrier<PIPE_V>();
                    Add(u.dist, u.dist, u.term, al);
                    PipeBarrier<PIPE_V>();
                }
                CompareScalar(u.mask, u.dist, a.r2, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();
                Duplicate(u.work[qq * kk], -1.0f, (uint32_t)kk);
                PipeBarrier<PIPE_V>();
                uint64_t selv = 0;
                GatherMask(u.work[qq * kk].ReinterpretCast<int32_t>(), u.packed(3).ReinterpretCast<int32_t>(),
                           u.mask.ReinterpretCast<uint32_t>(), true, (uint32_t)used, {1,1,0,0}, selv);
                PipeBarrier<PIPE_V>();
            }
            const int alln = rem * kk;
            Cast(u.i32tie, u.work, RoundMode::CAST_ROUND, alln);
            PipeBarrier<PIPE_V>();
            Mins(u.idtie, u.work, 0.0f, alln);
            PipeBarrier<PIPE_V>();
            Adds(u.idtie, u.idtie, 1.0f, alln);
            PipeBarrier<PIPE_V>();
            Mul(u.idtie, u.idtie, iT1B, alln);
            PipeBarrier<PIPE_V>();
            Adds(u.idtie, u.idtie, -1.0f, alln);
            PipeBarrier<PIPE_V>();
        } else {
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
                    Adds(u.term, u.packed(3), -(float)(int32_t)i, al);
                    PipeBarrier<PIPE_V>();
                    Mul(u.term, u.term, u.term, al);
                    PipeBarrier<PIPE_V>();
                    Mins(u.term, u.term, 1.0f, al);
                    PipeBarrier<PIPE_V>();
                    Adds(u.term, u.term, -1.0f, al);
                    PipeBarrier<PIPE_V>();
                    Muls(u.term, u.term, -1.0e30f, al);
                    PipeBarrier<PIPE_V>();
                    Add(u.dist, u.dist, u.term, al);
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
        }'''

assert s.count(old_tail) == 1
s = s.replace(old_tail, new_tail, 1)

kpath.write_bytes(s.replace('\r\n', '\n').encode('utf-8'))
(dst / 'NOTES.md').write_bytes(
    '# v1986-c5-widemagic\n\n'
    '- Base: `ops/radius/v1985-all8-turbo`\n'
    '- Upgrade: Hoist per-query magic chain (Cast/Mins/Adds/Mul/Adds) out of the scalar tail loop into one batch wide op for all `rem` queries when `used <= 3584` (covers c5 completely, cuts ~40% of ExactFast op launches on c5; expected c5 214.8 -> ~180us).\n'
    '- Note: `ignSame` scratch moved from `u.work` to `u.term` so it never clobbers already-compacted `u.work[0..qq*kk)` rows.\n'
    '- sid = 未发\n'.encode('utf-8')
)
print('Wrote v1986-c5-widemagic:', len(s), 'CRLF:', s.count('\r\n'))
