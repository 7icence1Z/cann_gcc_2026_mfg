# -*- coding: utf-8 -*-
"""`v2204-c4-kwin` 第二轮：把标量补尾换成**向量重扫全池**（第二遍），并加 `kwOff` 一次失败即关。

三处改造（都只在本包已改过的那 4 个块内，不新增作用域外的东西）：

P1  `const int32_t kk8 = rst;` 之后加 `bool kwOff = false;`
    ⇒ 一次探测判定"窗口无利可图"就永久关掉本核后续所有探测。**最坏情况只赔一次探针**（≈0.3 µs/核）。
P2  探针闸门 `if (kwOk && (qp == 0))` → `if (kwOk && (!kwOff) && (qp == 0))`；
    `az = azT;` 之后加 `if (azT >= (int32_t)al) { kwOff = true; }`。
P3  删掉第一遍里的**标量**补尾，改成批内第一遍之后的一遍**向量**重扫（用 `u.msk[0]` 当掩码、`u.tmp`/`u.hits` 当便签）。
    标量补尾 22 cycle/lane，向量 ≈0.35 cycle/lane ⇒ 便宜 ~60×；这条把「补尾必须罕见」从设计约束里删掉。

LF-only 写出；打印体积 / CRLF / md5 / 上传合计。
"""
import hashlib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
K = os.path.join(ROOT, 'ops', 'radius', 'v2204-c4-kwin', 'op_kernel', 'radius.cpp')
FILES4 = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
          'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

with io.open(K, 'r', encoding='utf-8', newline='') as f:
    t = f.read()
print('读入 %d B  CRLF=%d' % (len(t.encode('utf-8')), t.count('\r\n')))


def sub1(old, new, tag):
    global t
    n = t.count(old)
    if n != 1:
        raise SystemExit('%s 锚点计数 %d != 1\n%r' % (tag, n, old[:120]))
    t = t.replace(old, new)
    print('  %s OK (+%d B)' % (tag, len(new.encode('utf-8')) - len(old.encode('utf-8'))))


# ---------------------------------------------------------------- P1
sub1('    const int32_t kk8 = rst;\n',
     '    const int32_t kk8 = rst;\n'
     '    // [v2204 · KWIN] 一次探测判定「窗口无利可图」就永久关掉本核后续探测：\n'
     '    //   让最坏情况（池里命中数 ≤ kk）只赔**一次**探针 ≈ 0.3 µs/核，而不是每池赔一次。\n'
     '    bool kwOff = false;\n', 'P1 kwOff')

# ---------------------------------------------------------------- P2
sub1('                if (kwOk && (qp == 0)) {\n',
     '                if (kwOk && (!kwOff) && (qp == 0)) {\n', 'P2a probe gate')
sub1('                    az = azT;\n#ifdef RADIUS_PROBE\n                    RadiusProbeHook(41, (int32_t)nhFx);',
     '                    az = azT;\n'
     '                    if (azT >= (int32_t)al) { kwOff = true; }   // 无利可图 ⇒ 本核不再探测\n'
     '#ifdef RADIUS_PROBE\n                    RadiusProbeHook(41, (int32_t)nhFx);', 'P2b kwOff set')

# ---------------------------------------------------------------- P3（a）删标量补尾
S0 = t.index('                            // ===== [v2204 · KWIN] 窗口内命中不足 kk 的**精确补尾** =====\n')
E0 = t.index('                            if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }\n', S0)
removed = t[S0:E0]
assert 'cnt2' in removed and removed.count('if (') >= 2 and len(removed) < 4000, len(removed)
t = t[:S0] + t[E0:]
print('  P3a 删除标量补尾 %d B（%d 行）' % (len(removed.encode('utf-8')), removed.count('\n')))

# ---------------------------------------------------------------- P3（b）插入第二遍向量重扫
ANCH = ('                            if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }\n'
        '                        }\n')
assert t.count(ANCH) == 2, t.count(ANCH)      # spOK 臂在前（!spOK 臂同缩进，取第一处）
I0 = t.index(ANCH)
PASS2 = '''                            if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }
                        }
                        // ===== [v2204 · KWIN] 第二遍：窗口内命中不足 kk 的查询，用**向量重扫全池**精确补尾 =====
                        //   ① 为什么单开一遍：补尾需要一张自己的掩码，而 `u.msk` 在第一遍里被 nb 条查询按槽分割占用；
                        //      第一遍结束后 `u.msk` / `u.tmp` / `u.hits` 全部空闲 ⇒ 这里拿 `u.msk[0]` 当掩码，**零新增 UB**。
                        //   ② 为什么必须向量化：标量补尾 = 3 次 UB 标量读 + 1 次 SetValue ≈ 22 cycle/lane；
                        //      本段用父包同款原语（Adds/Mul/Add + CompareScalar + GatherMask + Cast）≈ 0.35 cycle/lane
                        //      ⇒ 便宜 ~60×。这条把「补尾必须罕见」从设计约束里彻底删掉（实测 5.7 % 触发率也不再是成本）。
                        //   ③ 为什么精确：池按 j 升序 ⇒ 窗口取到的 cnt 个就是全池的前 cnt 个；本段用父包原语把**全池**重算一遍、
                        //      重新 `GatherMask(count = al)` + `Cast` 覆盖 `rw[0, nc8f)`；而 `rw[nc8f, kk8)` 仍是第一遍前
                        //      `Duplicate(u.row32, -1, nb*kk8)` 铺的 -1（nc8f >= 窗口的 nc8）⇒ 与父包「扫全池取前 kk」逐位相同。
                        if ((az < (int32_t)al)) {
                            for (int32_t tq = 0; tq < nb; ++tq) {
                                if ((int32_t)nhv[tq] >= (int32_t)kk) { continue; }
                                const int64_t qi5 = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                                const float q5x = u.qcb.GetValue((uint32_t)(q + tq));
                                const float q5y = u.qcb.GetValue((uint32_t)(RadiusCsrUB<DD>::qblk + q + tq));
                                const float q5z = (DD == 3)
                                    ? u.qcb.GetValue((uint32_t)(2 * RadiusCsrUB<DD>::qblk + q + tq)) : 0.0f;
                                LocalTensor<float> f5 = u.tmp;
                                LocalTensor<float> t5 = u.hits.template ReinterpretCast<float>();
                                PipeBarrier<PIPE_V>();      // tq 的 Cast 与本次重写 row32 之间
                                for (int32_t d = 0; d < DD; ++d) {
                                    auto s5 = (d == 0) ? u.ppx : ((d == 1) ? u.ppy : u.ppz);
                                    const float y5 = (d == 0) ? q5x : ((d == 1) ? q5y : q5z);
                                    if (d == 0) {
                                        Adds(f5, s5, -y5, al);
                                        PipeBarrier<PIPE_V>();
                                        Mul(f5, f5, f5, (uint32_t)al);
                                    } else {
                                        Adds(t5, s5, -y5, al);
                                        PipeBarrier<PIPE_V>();
                                        Mul(t5, t5, t5, (uint32_t)al);
                                        PipeBarrier<PIPE_V>();
                                        Add(f5, f5, t5, (uint32_t)al);
                                    }
                                    PipeBarrier<PIPE_V>();
                                }
                                if (a.ignSame) {   // 与第一遍的 6 条 IDW 逐字同构（只是把长度收成 al、单查询）
                                    Adds(t5, u.ppj, -(float)(int32_t)qi5, al);
                                    PipeBarrier<PIPE_V>();
                                    Mul(t5, t5, t5, (uint32_t)al);
                                    PipeBarrier<PIPE_V>();
                                    Mins(t5, t5, 1.0f, (uint32_t)al);
                                    PipeBarrier<PIPE_V>();
                                    Adds(t5, t5, -1.0f, (uint32_t)al);
                                    PipeBarrier<PIPE_V>();
                                    Muls(t5, t5, -1.0e30f, (uint32_t)al);
                                    PipeBarrier<PIPE_V>();
                                    Add(f5, f5, t5, (uint32_t)al);
                                    PipeBarrier<PIPE_V>();
                                }
                                CompareScalar(u.msk, f5, a.r2, CMPMODE::LE, (uint32_t)al);
                                PipeBarrier<PIPE_V>();
                                LocalTensor<int32_t> d5 = u.tmp.template ReinterpretCast<int32_t>();
                                uint64_t n5 = 0;
                                GatherMask(d5, u.ppj.template ReinterpretCast<int32_t>(),
                                           u.msk.template ReinterpretCast<uint32_t>()[0], true,
                                           (uint32_t)al, {1, 1, 0, 0}, n5);
                                PipeBarrier<PIPE_ALL>();    // 只有补尾查询才付这道 V->S
                                const int32_t cc = ((int32_t)n5 < (int32_t)kk) ? (int32_t)n5 : (int32_t)kk;
                                const int32_t c8 = (cc + 7) & ~7;
                                if (c8 > 0) {
                                    Cast(u.row32[(uint32_t)(tq * kk8)], d5,
                                         RoundMode::CAST_NONE, (uint32_t)c8);
                                }
                                pCN[(uint32_t)qi5] = (float)(int32_t)cc;
#ifdef RADIUS_PROBE
                                RadiusProbeHook(43, (int32_t)cc);
#endif
                                if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }
                            }
                        }
'''
t = t[:I0] + PASS2 + t[I0 + len(ANCH):]
print('  P3b 插入第二遍 %d B' % len(PASS2.encode('utf-8')))

# ---------------------------------------------------------------- 写回
b = t.encode('utf-8')
assert b.count(b'\r') == 0, b.count(b'\r')
with io.open(K, 'wb') as f:
    f.write(b)
print('写出 %d B  CRLF=0  md5=%s' % (len(b), hashlib.md5(b).hexdigest()))
tot = sum(os.path.getsize(os.path.join(ROOT, 'ops', 'radius', 'v2204-c4-kwin', r)) for r in FILES4)
print('4 文件合计 %d B（上限 390000）%s' % (tot, 'OK' if tot < 390000 else 'FAIL'))
