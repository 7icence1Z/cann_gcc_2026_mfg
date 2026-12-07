# -*- coding: utf-8 -*-
"""[v2038] 一次性改写 build/v2038_csr_v2/gen.py：
   ① 停用 P2/P4 的 cid 向量化（已被 ut_cidvec.cpp 判为**不正确设计**，见下）；
   ② 修 P1（阶段 6 按批写回）里的 V→S 冒险：逐行 `Duplicate(qi)` 之后是**标量**补 -1，
      `PipeBarrier<PIPE_V>` 只管向量队列，必须用 V_S flag；
   ③ 加两个 `#ifdef RADIUS_PROBE` 探针钩子（真机编译零字节），供 40 核台架统计
      「排池格 / 非排池格」的 `used` 分布 —— c4 上 spOK 命中率的唯一证据。

cid 向量化为什么被废：`RadiusCsrCid` 是**逐维截断**再组合
`cid = trunc(vx) + trunc(vy)·gx (+ trunc(vz)·gx·gy)`；向量臂只有 `Maxs/Mins` 夹取，
**没有 float→int32 的向量截断通道**（`Cast(int32←float)` 是本仓 v371 已判死的通道），
于是我把"只在和上截断一次"当成了等价 —— uv 单测实测 ref=108 / got=116（12.52 + 3.24·32），
36858/54385 点错 ⇒ 结构上不成立，不是参数问题。
"""
import io

P = 'build/v2038_csr_v2/gen.py'
t = io.open(P, encoding='utf-8', newline='').read()
n = 0


def must(old, new, tag):
    global t, n
    c = t.count(old)
    assert c == 1, '%s: count=%d' % (tag, c)
    t = t.replace(old, new)
    n += 1
    print('  %-12s OK' % tag)


# ---------- ① 停用 cid 向量化 ----------
must('''CSR_HD = ("template <int DD, bool FP16, class SyncFn>\\n"
          "__aicore__ inline bool RadiusGlobalCSR(const RadiusCoreArgs &a, SyncFn syncAll) {\\n")
t = rep(t, CSR_HD, HELP + CSR_HD, 'HELP')''',
     '''# [FALSIFIED v2038] cid 向量化（HELP/P2p/P2q/P4p/P4q）**不应用**：向量臂没有
#   float->int32 截断通道，逐维 trunc 无法表达 => ut_cidvec.cpp 实测 36858/54385 点错
#   （ref=108 vs got=116 = 12.52 + 3.24*32）。常量保留作证据，不许再打开。
CSR_HD = ("template <int DD, bool FP16, class SyncFn>\\n"
          "__aicore__ inline bool RadiusGlobalCSR(const RadiusCoreArgs &a, SyncFn syncAll) {\\n")
# t = rep(t, CSR_HD, HELP + CSR_HD, 'HELP')''',
     'HELP-off')

for tag in ('P2p', 'P2q', 'P4p', 'P4q'):
    idx = t.find("'%s')" % tag)
    assert idx > 0, tag
    ls = t.rfind('\n', 0, idx) + 1
    line = t[ls:idx + len(tag) + 3]
    assert line.startswith('t = rep(t, '), (tag, line)
    must(line, '# [FALSIFIED v2038] ' + line, tag + '-off')

# ---------- ② P1：注释纠偏 + V→S + 批次探针 ----------
must('    //   ⇒ k=64 时 B=4、k=32 时 B=8，每次等待摊到 4~8 行。',
     '    //   ⇒ k=64 时 B=32、k=32 时 B=64、k=2048 时 B=1，每次等待摊到 B 行。',
     'P1-comment')

must('''            if (cntA > 0) { Duplicate(u.row32[r2 * kk8], (int32_t)qi, (uint32_t)cntA); }
            PipeBarrier<PIPE_V>();''',
     '''            if (cntA > 0) { Duplicate(u.row32[r2 * kk8], (int32_t)qi, (uint32_t)cntA); }
            // V 写 qi → **S** 补 -1（同一批 lane！`PipeBarrier<PIPE_V>` 只管向量队列，挡不住标量）
            SetFlag<HardEvent::V_S>(0); WaitFlag<HardEvent::V_S>(0);''',
     'P1-VS')

must('        int32_t nb = (int32_t)nq - tb; if (nb > rowB) { nb = rowB; }',
     '''        int32_t nb = (int32_t)nq - tb; if (nb > rowB) { nb = rowB; }
#ifdef RADIUS_PROBE
        RadiusProbeHook(3, (int32_t)nb);                    // 探针：阶段 6 每批行数
#endif''',
     'PROBE-batch')

# ---------- ③ spOK 探针（锚在血统原文上，追加一条新 rep） ----------
must("out = t.encode('utf-8')",
     '''# [v2038] 探针：排池格/非排池格 + 其 used（`RADIUS_PROBE` 只由本地台架定义 ⇒ 真机零字节）
SPOK_OLD = """                spOK = spCal;
            }
"""
SPOK_NEW = SPOK_OLD + """#ifdef RADIUS_PROBE
            RadiusProbeHook(spOK ? 2 : 1, (int32_t)used);
#endif
"""
t = rep(t, SPOK_OLD, SPOK_NEW, 'PROBE-spOK')

out = t.encode('utf-8')''',
     'PROBE-spOK')

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('gen.py patched, %d edits' % n)
