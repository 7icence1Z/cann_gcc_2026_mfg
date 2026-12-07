# -*- coding: utf-8 -*-
"""[\ v2230 · 阶段 4 逐句解剖\] 用**原子计数器**（无丢包、无跨线程基线污染）逐句数阶段 4 的
UB 标量访问，回答 lead 的"57.5 次/查询 vs 静态 5~6 次，放大 9× 烧在哪几行"。

为什么必须换仪器：`anatomy.py` 用的是冻结 shim 的 `++g_n_get/g_n_set`，那 40 条线程共享一个
`long long` ⇒ ① 突发处**丢更新**（实测 `g_n_dcc` 阶段 4 只记到 4 次，真值 ~80）；② `PReg` 的
`now - gPCur` 跨线程基线会让一条线程的 delta **夹进别人的进度**（虚高）。两种偏差同向叠加后
恰好互相抵消，才让"总 cycle / 实测 µs" 落在 0.74~1.07× —— **总分能对账，不等于每条读数可信**。
本次改成 `__sync_fetch_and_add` 的**逐句计数**：每个计数器只管一行代码、没有基线、没有 RMW 竞争。
价格律仍取 `OPLAW.md §2`（UB 标量访问 7.4、向量 op 64.6+0.036·L、DataCopyPad 30、flag 73）。

用法：`python -B build/v2230_s4/probe4.py [包名，默认 v2227-c4c5-newarch]`
产物：`build/v2230_s4/_s4.log`（每用例一行 PB0..PB31）
"""
import importlib.util
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', (sys.argv[1] if len(sys.argv) > 1 else 'v2227-c4c5-newarch'))
DST = os.path.join(ROOT, 'ops', 'radius', 'v2230-probe-tmp')
LOG = os.path.join(ROOT, 'build', 'v2230_s4', '_s4.log')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

NCNT = 32
PBNAME = {
    0: '阶段4 点循环体进入次数 (= 本核点数)',
    1: '阶段4 点 u.raw.GetValue (每点 DD 次)',
    2: '阶段4 点 格号 GetValue (cidP/cidA)',
    3: '阶段4 点 写游标 cAccI.GetValue',
    4: '阶段4 点 写游标 cAccI.SetValue',
    5: '阶段4 点 pSX[dst]=vx (UB 标量写)',
    6: '阶段4 点 pSY[dst]=vy',
    7: '阶段4 点 pSJ[dst]=fj',
    8: '阶段4 点 pSZ[dst]=vz (D=3)',
    9: '阶段4 点 halo 3^D 邻域迭代次数',
    10: '阶段4 查询循环体进入次数 (= 本核查询数)',
    11: '阶段4 查询 u.raw.GetValue',
    12: '阶段4 查询 格号 GetValue',
    13: '阶段4 查询 写游标 qAccI.GetValue',
    14: '阶段4 查询 写游标 qAccI.SetValue',
    15: '阶段4 查询 pQX[dst]=vx',
    16: '阶段4 查询 pQY[dst]=vy',
    17: '阶段4 查询 pQJ[dst]=fj',
    18: '阶段4 查询 pQZ[dst]=vz (D=3)',
    19: '阶段5 格循环迭代次数',
    20: '阶段4 点 LoadPts 调用次数',
    21: '阶段4 查询 LoadPts 调用次数',
    22: '阶段4 点 分块次数',
    23: '阶段4 查询 分块次数',
    24: '阶段6 批循环迭代次数',
    25: '阶段6 行循环迭代次数 (else 臂第一趟)',
    26: '阶段6 u.dd.GetValue (每行 1 次)',
    27: '阶段6 row32.SetValue 补 -1 (每行 ≤7)',
    28: '阶段6 Duplicate(row32[r2*kk8], qi, cntA) (每行 1)',
    29: '阶段6 整批 Duplicate(-1) 次数',
    30: '阶段6 第二趟行循环次数',
    31: '阶段6 Cast+DataCopyPad 落盘批数',
}

GLOB = r'''
// ===== [v2230 STAGE4] 逐句原子计数（临时探针包，正式包零字节） =====
#include <cstdio>
static long long gPB[__NCNT__];
static inline void PBC(int k) { __sync_fetch_and_add(&gPB[k], 1LL); }
static long long gPMeta[6] = {-1, -1, -1, -1, -1, -1};
struct V2230S4Dump {
    ~V2230S4Dump() {
        void *fp = (void *)fopen("__LOG__", "a");
        if (!fp) { return; }
        FILE *f = (FILE *)fp;
        fprintf(f, "META n=%ld m=%ld k=%ld D=%ld f16=%ld\n",
                gPMeta[0], gPMeta[1], gPMeta[2], gPMeta[3], gPMeta[4]);
        fprintf(f, "PB");
        for (int i = 0; i < __NCNT__; ++i) { fprintf(f, " %lld", gPB[i]); }
        fprintf(f, "\n");
        fclose(f);
    }
} gV2230S4Dump;
'''

# 只在**阶段 4 区段内**替换（点半段 / 查询半段各自唯一），避免误伤阶段 5 的同名语句
P_INJ = [
    ('        for (int32_t t = 0; t < len; ++t) {',
     '        for (int32_t t = 0; t < len; ++t) {\n            PBC(0);'),
    ('            const float vx = u.raw.GetValue((uint32_t)(t * DD + 0));',
     '            const float vx = (PBC(1), u.raw.GetValue((uint32_t)(t * DD + 0)));'),
    ('            const float vy = u.raw.GetValue((uint32_t)(t * DD + 1));',
     '            const float vy = (PBC(1), u.raw.GetValue((uint32_t)(t * DD + 1)));'),
    ('(DD == 3) ? u.raw.GetValue((uint32_t)(t * DD + 2)) : 0.0f;',
     '(DD == 3) ? (PBC(1), u.raw.GetValue((uint32_t)(t * DD + 2))) : 0.0f;'),
    ('                ? cidP.GetValue((uint32_t)(cidBase + pb0 + t))',
     '                ? (PBC(2), cidP.GetValue((uint32_t)(cidBase + pb0 + t)))'),
    ('                : u.cidA.GetValue((uint32_t)t);',
     '                : (PBC(2), u.cidA.GetValue((uint32_t)t));'),
    ('                dst = cAccI.GetValue((uint32_t)cid);',
     '                dst = (PBC(3), cAccI.GetValue((uint32_t)cid));'),
    ('                cAccI.SetValue((uint32_t)cid, dst + 1);',
     '                { PBC(4); cAccI.SetValue((uint32_t)cid, dst + 1); }'),
    ('                pSX[(uint32_t)dst] = vx;',
     '                { PBC(5); pSX[(uint32_t)dst] = vx; }'),
    ('                pSY[(uint32_t)dst] = vy;',
     '                { PBC(6); pSY[(uint32_t)dst] = vy; }'),
    ('            pSJ[(uint32_t)dst] = fj;',
     '            { PBC(7); pSJ[(uint32_t)dst] = fj; }'),
    ('            if (DD == 3) { pSZ[(uint32_t)dst] = vz; }',
     '            if (DD == 3) { PBC(8); pSZ[(uint32_t)dst] = vz; }'),
    ('                        const int32_t sl2 = sS4.GetValue(hp);',
     '                        PBC(9); const int32_t sl2 = sS4.GetValue(hp);'),
    ('        RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.x, st, len);',
     '        PBC(20); RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.x, st, len);'),
    ('        const int32_t pb0 = (int32_t)(st - p0);',
     '        PBC(22); const int32_t pb0 = (int32_t)(st - p0);'),
]
Q_INJ = [
    ('        for (int32_t t = 0; t < len; ++t) {',
     '        for (int32_t t = 0; t < len; ++t) {\n            PBC(10);'),
    ('            const float vx = u.raw.GetValue((uint32_t)(t * DD + 0));',
     '            const float vx = (PBC(11), u.raw.GetValue((uint32_t)(t * DD + 0)));'),
    ('            const float vy = u.raw.GetValue((uint32_t)(t * DD + 1));',
     '            const float vy = (PBC(11), u.raw.GetValue((uint32_t)(t * DD + 1)));'),
    ('(DD == 3) ? u.raw.GetValue((uint32_t)(t * DD + 2)) : 0.0f;',
     '(DD == 3) ? (PBC(11), u.raw.GetValue((uint32_t)(t * DD + 2))) : 0.0f;'),
    ('                ? cidP.GetValue((uint32_t)(cidBase + (int32_t)npt + qb0 + t))',
     '                ? (PBC(12), cidP.GetValue((uint32_t)(cidBase + (int32_t)npt + qb0 + t)))'),
    ('                : u.cidA.GetValue((uint32_t)t);',
     '                : (PBC(12), u.cidA.GetValue((uint32_t)t));'),
    ('                dst = qAccI.GetValue((uint32_t)cid);',
     '                dst = (PBC(13), qAccI.GetValue((uint32_t)cid));'),
    ('                qAccI.SetValue((uint32_t)cid, dst + 1);',
     '                { PBC(14); qAccI.SetValue((uint32_t)cid, dst + 1); }'),
    ('            pQX[(uint32_t)dst] = vx;',
     '            { PBC(15); pQX[(uint32_t)dst] = vx; }'),
    ('            pQY[(uint32_t)dst] = vy;',
     '            { PBC(16); pQY[(uint32_t)dst] = vy; }'),
    ('            pQJ[(uint32_t)dst] = (float)(int32_t)(st + t);',
     '            { PBC(17); pQJ[(uint32_t)dst] = (float)(int32_t)(st + t); }'),
    ('            if (DD == 3) { pQZ[(uint32_t)dst] = vz; }',
     '            if (DD == 3) { PBC(18); pQZ[(uint32_t)dst] = vz; }'),
    ('        RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.y, st, len);',
     '        PBC(21); RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.y, st, len);'),
    ('        const int32_t qb0 = (int32_t)(st - q0);',
     '        PBC(23); const int32_t qb0 = (int32_t)(st - q0);'),
]
# 阶段 6 逐行臂（全局唯一）
S6_INJ = [
    ('            Duplicate(u.row32, (int32_t)-1, (uint32_t)(nb * kk8));       // 整批一次铺 -1',
     '            PBC(29); Duplicate(u.row32, (int32_t)-1, (uint32_t)(nb * kk8));'),
    ('            for (int32_t r2 = 0; r2 < nb; ++r2) {                    // 第一趟：只发向量写',
     '            for (int32_t r2 = 0; r2 < nb; ++r2) { PBC(25);           // 第一趟：只发向量写'),
    ('                const int32_t cnt = (int32_t)(u.dd.GetValue((uint32_t)(tb + r2)) + 0.5f);',
     '                const int32_t cnt = (int32_t)((PBC(26), u.dd.GetValue((uint32_t)(tb + r2))) + 0.5f);'),
    ('                if (cntA > 0) { Duplicate(u.row32[r2 * kk8], (int32_t)qi, (uint32_t)cntA); }',
     '                if (cntA > 0) { PBC(28); Duplicate(u.row32[r2 * kk8], (int32_t)qi, (uint32_t)cntA); }'),
    ('            for (int32_t r2 = 0; r2 < nb; ++r2) {                     // 第二趟：逐行 ≤7 槽标量补 -1',
     '            PBC(30); for (int32_t r2 = 0; r2 < nb; ++r2) {           // 第二趟：逐行 ≤7 槽标量补 -1'),
    ('                    u.row32.SetValue((uint32_t)(r2 * kk8 + s), (int32_t)-1);',
     '                    PBC(27); u.row32.SetValue((uint32_t)(r2 * kk8 + s), (int32_t)-1);'),
    ('            Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));',
     '            PBC(31); Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));'),
]

S4H = '    // ================= 阶段 4：点重排 + 查询重排 → sync#3 ================='
S5H = '    // ================= 阶段 5：按格处理'
QH = '    for (int64_t st = q0; q0 < 0'   # 占位，实际用下面的真锚点

MISS = []


def sub(t, old, new, tag):
    n = t.count(old)
    if n != 1:
        MISS.append('%s 命中 %d 次: %r' % (tag, n, old[:80]))
        return t
    return t.replace(old, new, 1)


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()

    # 1) 元信息 + 区段切分
    i4 = t.index(S4H)
    i5 = t.index(S5H)
    iq = t.index('    for (int64_t st = q0;', i4)
    head, s4p, s4q, tail = t[:i4], t[i4:iq], t[iq:i5], t[i5:]

    for old, new in P_INJ:
        s4p = sub(s4p, old, new, 'S4点')
    for old, new in Q_INJ:
        s4q = sub(s4q, old, new, 'S4查')
    for old, new in S6_INJ:
        tail = sub(tail, old, new, 'S6')
    out = head + s4p + s4q + tail

    # 2) 全局块（放在模板定义之前，保证 static 计数器先于 kernel）
    anchor = ('template <int DD, bool FP16, class SyncFn>\n'
              '__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR(')
    if out.count(anchor) != 1:
        MISS.append('GLOB 锚点命中 %d 次' % out.count(anchor))
    else:
        out = out.replace(anchor, GLOB.replace('__NCNT__', str(NCNT)).replace('__LOG__', LOG.replace('\\', '/'))
                          + '\n' + anchor, 1)
    # 3) 元信息闩（入口处）
    ent = 'if (a.bid < 0 || a.bid >= 40) { return false; }'
    if out.count(ent) == 1:
        out = out.replace(ent, ent + '\n    { gPMeta[0] = (long)a.n; gPMeta[1] = (long)a.m;'
                          ' gPMeta[2] = (long)a.k; gPMeta[3] = (long)(DD == 3 ? 3 : 2);'
                          ' gPMeta[4] = FP16 ? 1 : 0; }', 1)
    else:
        MISS.append('入口锚点命中 %d 次' % out.count(ent))

    io.open(kp, 'w', encoding='utf-8', newline='\n').write(out)
    if MISS:
        print('[probe4] 有 %d 个锚点没命中：' % len(MISS))
        for m in MISS:
            print('   ', m)
    if os.path.exists(LOG):
        os.remove(LOG)
    print('探针包 %s' % DST)

    rs = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')
    spec = importlib.util.spec_from_file_location('run_suite', rs)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.CASES[:] = [
        ('s4-c4-n16k-m512',      16385,   512, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
        ('s4-c4-n16k-m5120',     16385,  5120, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
        ('s4-c4-n16k-m25600',    16385, 25600, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
        ('s4-c5-n57k-m5120',     57344,  5120, 3, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
        ('s4-c5-n57k-m5120-f16', 57344,  5120, 3, 64, 6.0, 'f16', 0, False, 400, 1, 1, (40,)),
    ]
    rc = mod.main(['run_suite.py', os.path.basename(DST)])
    shutil.rmtree(DST, ignore_errors=True)
    print('[probe4] 临时包已删')
    return rc


if __name__ == '__main__':
    sys.exit(main() or 0)
