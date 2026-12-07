# -*- coding: utf-8 -*-
"""[\ v2230 · 网格粒度扫描\] 把 `cs`（格边长）整体乘以 K，扫 K ∈ {1.00,1.10,1.15,1.20,1.26,1.32}
在 **c5 判题形状**（`D=3, f16, n=57344, m=5120, k=64`）与 **c4 判题形状**（`D=2, f32, n=24576, m=25600, k=64`）上
实测：格数 / Σal / max al / `qn==1` 格数 / `al>nmax` 溢出格数 / `spOK` 真假格数 / 池 DMA 道数 / SortPoolG 次数。

语义不变性：`cs` 只增 ⇒ `cs ≥ r` 仍成立 ⇒ ±1 环带仍覆盖所有 `|Δ| ≤ r` 的点，批内 `d² ≤ r²` 过滤照旧 ⇒ **逐字节等价**。

用法：`python -B build/v2230_s4/probe7.py`
产物：`build/v2230_s4/_grid.log`（每行一次 (K, 用例) 的 PB 向量）
"""
import importlib.util
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
SRC = os.path.join(ROOT, 'ops', 'radius', ARGS[0] if ARGS else 'v2221-s4pack-c4dma')
NOCS = '--nocs' in sys.argv          # 包内已自带格边长改动 ⇒ 不再打 K 补丁，只装探针
DST = os.path.join(ROOT, 'ops', 'radius', 'v2232-gridprobe-tmp')
LOG = os.path.join(ROOT, 'build', 'v2230_s4', '_grid.log')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

NCNT = 24
NAME = {
    0: '格数(qn>0)', 1: 'qOff读', 2: 'cTot读', 3: 'cOff读', 4: '池DMA道数',
    5: '池投毒Duplicate', 6: '查询批循环', 7: 'qif读', 8: '行循环ts',
    9: 'SortPoolG实跑次数', 10: 'Σused', 11: 'Σqn', 12: 'Σal', 13: 'Σnsl',
    14: '阶段6批循环', 15: '阶段4分块', 16: 'qn==1 的格数', 17: 'MAX al',
    18: 'al>nmax 的格数', 19: 'spOK=1 格数', 20: 'spOK=0 格数',
    21: 'K×100', 22: 'cells声明值(gx*gy*gz)', 23: 'Σ(3^D 估计池长)',
}

GLOB = r'''
// ===== [v2232 GRIDP] 网格粒度扫描探针（临时包，正式包零字节） =====
#include <cstdio>
static long long gPB[__NCNT__];
static inline void PBC(int k) { __sync_fetch_and_add(&gPB[k], 1LL); }
static inline void PBA(int k, long long v) { __sync_fetch_and_add(&gPB[k], v); }
static inline void PBMX(int k, long long v) {
    long long old = gPB[k];
    while (v > old) { if (__sync_bool_compare_and_swap(&gPB[k], old, v)) { break; } old = gPB[k]; }
}
static long long gPMeta[8] = {-1, -1, -1, -1, -1, -1, -1, -1};
struct V2232GDump {
    ~V2232GDump() {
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
} gV2232GDump;
'''

# ── 1) 格边长 ×K（只改 cs/iv，gn 随 span*iv 自动变小；行号 = v2221 L4458-4459）──
CS_OLD = """        cs[d] = c;
        iv[d] = 1.0f / c;"""
CS_NEW = """        cs[d] = c * __KS__;
        iv[d] = (1.0f / c) / __KS__;          // [v2232] 扫描用：格边长 ×K（语义不变，cs 仍 ≥ r）"""

GLOB_ANCHOR = ('template <int DD, bool FP16, class SyncFn>\n'
               '__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR(')

S5H = '    // ================= 阶段 5：按格处理'
S6H = '    // ================= 阶段 6'

S5 = [
    ('        if (qn <= 0) { continue; }',
     '        if (qn <= 0) { continue; }\n        PBC(0); PBA(11, qn); if (qn == 1) { PBC(16); }'),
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
    # spOK 判定（两处赋值之后统一记一次）
    ('            spOK = spCal && (al64 <= spNmax);',
     '            spOK = spCal && (al64 <= spNmax);\n'
     '            PBMX(17, (long long)al64); PBC(spOK ? 19 : 20);'
     '\n            if (al64 > (int32_t)RadiusCsrUB<DD>::nmax) { PBC(18); }'),
    ('            if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }',
     '            if (spOK && (!useHalo)) { PBC(9); RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }'),
    ('                        const int32_t qi2 = (int32_t)u.qif.GetValue((uint32_t)(q + ts));',
     '                        const int32_t qi2 = (int32_t)(PBC(7), u.qif.GetValue((uint32_t)(q + ts)));'),
]
# 注：`for (int32_t ts = 0; ts < nb; ++ts)` 在阶段 5 有 4 处（qsArm/快路/…）⇒ 不做，槽 8 留 0。


def sub(t, old, new, tag):
    n = t.count(old)
    if n != 1:
        raise SystemExit('[probe7] 锚点 %s 命中 %d 次: %r' % (tag, n, old[:80]))
    return t.replace(old, new, 1)


def build(kf):
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    # 格边长三角（包内自带改动时跳过）
    if not NOCS:
        t = sub(t, CS_OLD, CS_NEW.replace('__KS__', '%.4ff' % kf), 'CS')
    # 探针
    i5, i6 = t.index(S5H), t.index(S6H)
    s5 = t[i5:i6]
    for old, new in S5:
        n = s5.count(old)
        if n == 2 and 'u.qif.GetValue' in old:
            s5 = s5.replace(old, new)          # qsArm / 标量路各一处，两处都是真读 ⇒ 全替
            continue
        s5 = sub(s5, old, new, 'S5')
    t = t[:i5] + s5 + t[i6:]
    glob = GLOB.replace('__NCNT__', str(NCNT)).replace('__LOG__', LOG.replace('\\', '/'))
    t = sub(t, GLOB_ANCHOR, glob + '\n' + GLOB_ANCHOR, 'GLOB')
    ent = 'if (a.bid < 0 || a.bid >= 40) { return false; }'
    t = sub(t, ent, ent + '\n    { gPMeta[0] = (long)a.n; gPMeta[1] = (long)a.m;'
                      ' gPMeta[2] = (long)a.k; gPMeta[3] = (long)(DD == 3 ? 3 : 2);'
                      ' gPMeta[4] = FP16 ? 1 : 0; gPMeta[5] = (long)%d; }' % int(round(kf * 100)), 'ENT')
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)


def run_suite():
    rs = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')
    spec = importlib.util.spec_from_file_location('run_suite', rs)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.CASES[:] = [
        ('g-c5-n57k-m5120-f16', 57344, 5120, 3, 64, 6.0, 'f16', 0, False, 400, 1, 1, (40,)),
        ('g-c4-n24k-m25600', 24576, 25600, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ]
    return mod.main(['run_suite.py', os.path.basename(DST)])


def main():
    if os.path.exists(LOG):
        os.remove(LOG)
    ks = [1.00] if NOCS else [1.00, 1.10, 1.15, 1.20, 1.26, 1.32]
    for kf in ks:
        build(kf)
        rc = run_suite()
        print('[probe7] K=%.2f suite rc=%s' % (kf, rc))
    shutil.rmtree(DST, ignore_errors=True)
    print('[probe7] 临时包已删；日志 =', LOG)
    # 解析
    rows = []
    cur = None
    for ln in io.open(LOG, encoding='utf-8'):
        ln = ln.strip()
        if ln.startswith('META'):
            cur = dict(x.split('=') for x in ln.split()[1:])
        elif ln.startswith('PB ') and cur is not None:
            v = [int(x) for x in ln.split()[1:]]
            rows.append((cur, v))
    agg = {}
    for m, v in rows:
        key = (int(m['D']), int(m['f16']), v[21])
        a = agg.setdefault(key, [0] * NCNT)
        for i in range(NCNT):
            if i == 17:
                a[i] = max(a[i], v[i])
            elif i == 21:
                a[i] = v[i]
            else:
                a[i] += v[i]
    hdr = ['D', 'f16', 'K'] + ['c%d' % i for i in range(21)] + ['maxal']
    print('\t'.join(hdr))
    for key in sorted(agg):
        a = agg[key]
        print('%d\t%d\t%.2f\t' % (key[0], key[1], key[2] / 100.0) + '\t'.join(str(a[i]) for i in range(21)) + '\t%d' % a[17])
    print('\n槽位语义：')
    for i in range(NCNT):
        print('  c%-2d = %s' % (i, NAME.get(i, '?')))
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)
