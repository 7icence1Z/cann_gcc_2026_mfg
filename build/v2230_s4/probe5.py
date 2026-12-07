# -*- coding: utf-8 -*-
"""[\ v2230 · 阶段 5 结构精确计数\] 只数**结构量**（循环次数 / DMA 发射 / UB 标量读 / Σ 长度），
全部走 `__sync_fetch_and_add` ⇒ 无丢包、无跨线程基线污染（与 probe4.py 同仪器）。

目的：probe4 已用无损计数证明**阶段 4 的真身 = 8×(n+m) = 335 880 次 UB 标量访问**
（解剖表里那 1 421 778 是跨线程基线污染的虚高，4.23×），于是 c4 的 415 µs 里有 82% 必须落在
阶段 1/2/3/5 —— 本脚本把最大的那个嫌疑（阶段 5：按格建池 + 距离 + 掩码 + 压实）的结构量数清，
再用价格律（`OPLAW.md §2`）把"每格 / 每查询 / 每行"的价算出来。

用法：`python -B build/v2230_s4/probe5.py [包名，默认 v2227-c4c5-newarch]`
产物：`build/v2230_s4/_s5.log`
"""
import importlib.util
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', (sys.argv[1] if len(sys.argv) > 1 else 'v2227-c4c5-newarch'))
DST = os.path.join(ROOT, 'ops', 'radius', 'v2231-probe-tmp')
LOG = os.path.join(ROOT, 'build', 'v2230_s4', '_s5.log')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

NCNT = 16
NAME = {
    0: '阶段5 进体格数 (qn>0)',
    1: '阶段5 u.qOff.GetValue (每格 2 次)',
    2: '阶段5 u.cTot.GetValue (每 run 一次)',
    3: '阶段5 u.cOff.GetValue (每 slot 一次)',
    4: '阶段5 池装填 DataCopyPad 发射数',
    5: '阶段5 池投毒 Duplicate 次数',
    6: '阶段5 查询批 (qblk) 循环次数',
    7: '阶段5 u.qif.GetValue (每行一次)',
    8: '阶段5 行循环 ts 次数 (= Σnb)',
    9: '阶段5 RadiusSortPoolG 调用次数',
    10: 'Σ used (池长, 8 对齐后)',
    11: 'Σ qn (本核实处理查询数)',
    12: 'Σ al (64 对齐池长)',
    13: 'Σ nsl (每格 run 数)',
    14: '阶段6 批循环次数',
    15: '阶段4 分块次数 (点+查询)',
}

GLOB = r'''
// ===== [v2230 STAGE5] 结构精确计数（临时探针包，正式包零字节） =====
#include <cstdio>
static long long gPB[__NCNT__];
static inline void PBC(int k) { __sync_fetch_and_add(&gPB[k], 1LL); }
static inline void PBA(int k, long long v) { __sync_fetch_and_add(&gPB[k], v); }
static long long gPMeta[6] = {-1, -1, -1, -1, -1, -1};
struct V2231S5Dump {
    ~V2231S5Dump() {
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
} gV2231S5Dump;
'''

# 阶段 5 区段内替换（区段 = 阶段5 头注释 .. 阶段6 头注释）
S5 = [
    ('        if (qn <= 0) { continue; }',
     '        if (qn <= 0) { continue; }\n        PBC(0); PBA(11, qn);'),
    ('        const int32_t cLo = (int32_t)u.qOff.GetValue((uint32_t)c);',
     '        const int32_t cLo = (int32_t)(PBC(1), u.qOff.GetValue((uint32_t)c));'),
    ('        const int32_t cHi = (int32_t)u.qOff.GetValue((uint32_t)(c + 1));',
     '        const int32_t cHi = (int32_t)(PBC(1), u.qOff.GetValue((uint32_t)(c + 1)));'),
    ('                    const int32_t c1 = u.cTot.GetValue((uint32_t)(cf0 + (x0 - xlo)));',
     '                    const int32_t c1 = (PBC(2), u.cTot.GetValue((uint32_t)(cf0 + (x0 - xlo))));'),
    ('                used += (rlen + 7) & ~7;',
     '                used += (rlen + 7) & ~7; PBC(13);'),
    ('                const int32_t cstart = u.cOff.GetValue((uint32_t)sCell[s]);',
     '                const int32_t cstart = (PBC(3), u.cOff.GetValue((uint32_t)sCell[s]));'),
    ('                DataCopyPad(u.ppx[wr], gSX[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);',
     '                PBC(4); DataCopyPad(u.ppx[wr], gSX[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);'),
    ('                DataCopyPad(u.ppy[wr], gSY[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);',
     '                PBC(4); DataCopyPad(u.ppy[wr], gSY[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);'),
    ('                DataCopyPad(u.ppj[wr], gSJ[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);',
     '                PBC(4); DataCopyPad(u.ppj[wr], gSJ[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);'),
    ('            Duplicate(u.ppx, POISON, al);',
     '            PBC(5); Duplicate(u.ppx, POISON, al); PBA(12, (long long)al);'),
    ('                DataCopyPad(u.qcb[0], gQX[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);',
     '                PBC(6); DataCopyPad(u.qcb[0], gQX[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);'),
    ('            if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }',
     '            PBC(9); if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }'),
    ('                        const int32_t qi2 = (int32_t)u.qif.GetValue((uint32_t)(q + ts));',
     '                        const int32_t qi2 = (int32_t)(PBC(7), u.qif.GetValue((uint32_t)(q + ts)));'),
    ('                        for (int32_t ts = 0; ts < nb; ++ts) {',
     '                        for (int32_t ts = 0; ts < nb; ++ts) { PBC(8);'),
]
# 阶段 6 批循环（全局唯一）
S6 = [
    ('        } else {\n            Duplicate(u.row32, (int32_t)-1, (uint32_t)(nb * kk8));',
     '        } else {\n            PBC(14);\n            Duplicate(u.row32, (int32_t)-1, (uint32_t)(nb * kk8));'),
]
# 阶段 4 分块次数（点/查询各一处，用 pb0/qb0 声明旁）
S4 = [
    ('        const int32_t pb0 = (int32_t)(st - p0);',
     '        PBC(15); const int32_t pb0 = (int32_t)(st - p0);'),
    ('        const int32_t qb0 = (int32_t)(st - q0);',
     '        PBC(15); const int32_t qb0 = (int32_t)(st - q0);'),
]

S5H = '    // ================= 阶段 5：按格处理'
S6H = '    // ================= 阶段 6'
MISS = []


def sub(t, old, new, tag):
    n = t.count(old)
    if n != 1:
        MISS.append('%s 命中 %d 次: %r' % (tag, n, old[:70]))
        return t
    return t.replace(old, new, 1)


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    i5, i6 = t.index(S5H), t.index(S6H)
    i4h = t.index('    // ================= 阶段 4：点重排 + 查询重排')
    s5 = t[i5:i6]
    for old, new in S5:
        s5 = sub(s5, old, new, 'S5')
    s6 = sub(t[i6:], S6[0][0], S6[0][1], 'S6')
    s4 = t[i4h:i5]
    for old, new in S4:
        s4 = sub(s4, old, new, 'S4')
    out = t[:i4h] + s4 + s5 + s6

    anchor = ('template <int DD, bool FP16, class SyncFn>\n'
              '__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR(')
    if out.count(anchor) != 1:
        MISS.append('GLOB 锚点命中 %d 次' % out.count(anchor))
    else:
        out = out.replace(anchor, GLOB.replace('__NCNT__', str(NCNT)).replace('__LOG__', LOG.replace('\\', '/'))
                          + '\n' + anchor, 1)
    ent = 'if (a.bid < 0 || a.bid >= 40) { return false; }'
    if out.count(ent) == 1:
        out = out.replace(ent, ent + '\n    { gPMeta[0] = (long)a.n; gPMeta[1] = (long)a.m;'
                          ' gPMeta[2] = (long)a.k; gPMeta[3] = (long)(DD == 3 ? 3 : 2);'
                          ' gPMeta[4] = FP16 ? 1 : 0; }', 1)
    else:
        MISS.append('入口锚点命中 %d 次' % out.count(ent))
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(out)
    if MISS:
        print('[probe5] 锚点未命中 %d 个：' % len(MISS))
        for m in MISS:
            print('   ', m)
    if os.path.exists(LOG):
        os.remove(LOG)

    rs = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')
    spec = importlib.util.spec_from_file_location('run_suite', rs)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.CASES[:] = [
        ('s5-c4-n16k-m512',      16385,   512, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
        ('s5-c4-n16k-m5120',     16385,  5120, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
        ('s5-c4-n16k-m25600',    16385, 25600, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
        ('s5-c5-n57k-m5120',     57344,  5120, 3, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
        ('s5-c5-n57k-m5120-f16', 57344,  5120, 3, 64, 6.0, 'f16', 0, False, 400, 1, 1, (40,)),
    ]
    rc = mod.main(['run_suite.py', os.path.basename(DST)])
    shutil.rmtree(DST, ignore_errors=True)
    print('[probe5] 临时包已删')
    return rc


if __name__ == '__main__':
    sys.exit(main() or 0)
