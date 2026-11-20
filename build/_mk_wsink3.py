import io, os, shutil, sys

SRC = 'ops/radius/v383-wsink2'
DST = 'ops/radius/v384-wsink3'
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
io.open(DST + '/NOTES.md', 'w', encoding='utf-8', newline='').write(
    '# v384-wsink3 —— 写端攒批（精确长度、零垃圾写）\n\n未发炮，无 sid。\n\n'
    '## 病理链\n'
    '* v382：`DataCopyPad` 的 UB 源按 `(lo4-s)` 槽偏移 ⇒ `s%4!=0` 时只有 8/16/24 B 对齐 ⇒ **Runtime Error**（case 1）。\n'
    '* v383：UB 源改成恒为偏移 0（**RE 消失，对齐这一刀成立**），但尾段改成「终点向上取整到 4 槽、多写的槽稍后必被覆盖」\n'
    '  ⇒ **case 3 `prec=0.9565`，整表 WA**。那个覆盖论证在判题机上不成立。\n\n'
    '## 本包\n'
    '**精确长度，零垃圾写**：DMA 只覆盖 `n & ~3` 个槽（起点与终点都是 4 槽 = 32 B 对齐），\n'
    '余下 ≤3 槽一律走原 `RadiusPut`（命中值用 4 个标量 `tv[4]` 承接、空槽直接写 `-1`）。\n'
    '⇒ 写出的每个槽与原逐槽实现逐位相同，**不存在任何"稍后会被覆盖"的依赖**。\n'
    '过门条件与原版一致：`kk%4==0`、起点 4 槽对齐、整段剩余行都归本核两行区间。\n')

P = DST + '/op_kernel/radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()

OLD_HIT = '''                uint32_t nst = 0u;
                for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                    const int64_t g = nbase + (int64_t)sel.GetValue((uint32_t)r);
                    // [v350 · E] ignore_same_index = 取出时逐槽跳过（与 v332 标量内层逐位同口径）
                    if (!(a.ignSame && g == qbase + q)) {
                        if (canB) {
                            ws0.SetValue(nst, qbase + q);
                            ws1.SetValue(nst, g);
                        } else {
                            RadiusPut(a.o0, a.o1, sb0 + (int64_t)nst, qbase + q, g, a0, b0, a1, b1);
                        }
                        ++nst;
                        ++cntq;
                    }
                }
                if (canB && nst > 0u) {
                    int64_t hi = sb0 + (int64_t)((nst + 3u) & ~(uint32_t)3);
                    if (hi > re0) { hi = re0; }
                    RadiusFlushChunk(gWS0, ws0, sb0, hi);
                    RadiusFlushChunk(gWS1, ws1, sb0, hi);
                }
'''

NEW_HIT = '''                uint32_t nst = 0u;
                int64_t tv[4];                 // [v384] 最后 ≤3 个命中槽的 row1 值（row0 恒为 qbase+q）
                for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                    const int64_t g = nbase + (int64_t)sel.GetValue((uint32_t)r);
                    // [v350 · E] ignore_same_index = 取出时逐槽跳过（与 v332 标量内层逐位同口径）
                    if (!(a.ignSame && g == qbase + q)) {
                        if (canB) {
                            ws0.SetValue(nst, qbase + q);
                            ws1.SetValue(nst, g);
                            tv[nst & 3u] = g;
                        } else {
                            RadiusPut(a.o0, a.o1, sb0 + (int64_t)nst, qbase + q, g, a0, b0, a1, b1);
                        }
                        ++nst;
                        ++cntq;
                    }
                }
                if (canB && nst > 0u) {
                    // [v384] 精确长度：DMA 只吃 4 槽整倍数，余下 ≤3 槽用原逐槽写补齐（零垃圾写）
                    const uint32_t nfl = nst & ~(uint32_t)3;
                    if (nfl > 0u) {
                        RadiusFlushChunk(gWS0, ws0, sb0, sb0 + (int64_t)nfl);
                        RadiusFlushChunk(gWS1, ws1, sb0, sb0 + (int64_t)nfl);
                    }
                    for (uint32_t t = nfl; t < nst; ++t) {
                        RadiusPut(a.o0, a.o1, sb0 + (int64_t)t, qbase + q, tv[t & 3u], a0, b0, a1, b1);
                    }
                }
'''

OLD_EMP = '''            if (canE) {
                const uint32_t ne = (uint32_t)(kk - cs);
                for (uint32_t t = 0u; t < ne; ++t) {
                    ws0.SetValue(t, (int64_t)-1);
                    ws1.SetValue(t, (int64_t)-1);
                }
                RadiusFlushChunk(gWS0, ws0, se, ree);
                RadiusFlushChunk(gWS1, ws1, se, ree);
            } else {
'''

NEW_EMP = '''            if (canE) {
                // [v384] 精确长度：DMA 吃 4 槽整倍数，余下 ≤3 槽直接逐槽写 -1（空槽不需要承接值）
                const uint32_t ne = (uint32_t)(kk - cs);
                const uint32_t nefl = ne & ~(uint32_t)3;
                for (uint32_t t = 0u; t < nefl; ++t) {
                    ws0.SetValue(t, (int64_t)-1);
                    ws1.SetValue(t, (int64_t)-1);
                }
                if (nefl > 0u) {
                    RadiusFlushChunk(gWS0, ws0, se, se + (int64_t)nefl);
                    RadiusFlushChunk(gWS1, ws1, se, se + (int64_t)nefl);
                }
                for (uint32_t t = nefl; t < ne; ++t) {
                    RadiusPut(a.o0, a.o1, se + (int64_t)t, -1, -1, a0, b0, a1, b1);
                }
            } else {
'''

for tag, old, new in (('HIT', OLD_HIT, NEW_HIT), ('EMP', OLD_EMP, NEW_EMP)):
    n = s.count(old)
    if n != 1:
        sys.exit('FAIL %s: 出现 %d 次' % (tag, n))
    s = s.replace(old, new)

assert 'ugly' not in s
io.open(P, 'w', encoding='utf-8', newline='').write(s)
print('OK 2/2 hunks; bytes=%d' % len(s.encode('utf-8')))
