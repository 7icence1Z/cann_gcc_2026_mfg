# -*- coding: utf-8 -*-
"""v2278：在 scatter 前插桩，判定 CRASH 是 `cMy[]`（前缀没写）还是 `cAcc[]`（游标被毒）。

不改任何冻结文件：走 v2270_c6run.build_tu 生成 TU，再**文本后处理**插桩，重编、跑一次、打印。
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

ROOT = r'D:\cann_gcc_2026_mfg'
sys.path.insert(0, os.path.join(ROOT, 'build'))
os.chdir(ROOT)
spec = importlib.util.spec_from_file_location('c6', os.path.join(ROOT, 'build', 'v2270_c6run.py'))
c6 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c6)
ab = c6.ab
_DEAD = ('#if 0   /* TEST-ONLY: 喂回 kwCont 探针锚点 */\n'
         '                    bool kwCont = false;\n'
         '                                kwCont = false; break;\n'
         '#endif\n')
_orig = c6.ab.SIM.extract_core


def _patched(path):
    core = _orig(path)
    return core if 'bool kwCont = false;' in core else _DEAD + core


c6.ab.SIM.extract_core = _patched

PKG = sys.argv[1]
K, M, N = int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
exe = c6.build_tu(PKG, '_dbg', bnv_relax=True, arm_ret_true=False, dbg_print=False, force_c6=True)
tu = os.path.join(c6.OUTD, '_tu_%s_dbg.cpp' % PKG)

DBG = r'''
            {   // ==== [v2278 DBG] 越界时打印 UB 张量地址，判定是谁覆盖了 cMy ====
                if (!((dst >= 0) && (dst < 1000000))) {
                    const void *amy = (const void *)u.cMy.p;
                    const void *aac = (const void *)u.cAcc.p;
                    const void *aof = (const void *)u.cOff.p;
                    const void *aqm = (const void *)u.qMy.p;
                    const void *aqa = (const void *)u.qAcc.p;
                    const void *ara = (const void *)u.raw.p;
                    const void *asp = (const void *)u.spA.p;
                    const void *ahr = (const void *)u.hrow.p;
                    fprintf(stderr, "DBG st=%ld t=%d cid=%d dst=%d C=%d pblk=%d\n",
                            (long)st, (int)t, (int)cid, (int)dst, (int)C, (int)RadiusCsrUB<DD>::pblk);
                    fprintf(stderr, "DBG addr cMy=%p cAcc=%p cOff=%p qMy=%p qAcc=%p raw=%p spA=%p hrow=%p\n",
                            amy, aac, aof, aqm, aqa, ara, asp, ahr);
                    fprintf(stderr, "DBG dist cAcc-cMy=%ld cOff-cMy=%ld qMy-cMy=%ld qAcc-cMy=%ld raw-cMy=%ld spA-cMy=%ld\n",
                            (long)((const char *)aac - (const char *)amy), (long)((const char *)aof - (const char *)amy),
                            (long)((const char *)aqm - (const char *)amy), (long)((const char *)aqa - (const char *)amy),
                            (long)((const char *)ara - (const char *)amy), (long)((const char *)asp - (const char *)amy));
                    fprintf(stderr, "DBG val cMy=[%g %g %g] cOff=[%g %g %g] raw=[%g %g %g] spA=[%g %g]\n",
                            (double)(float)u.cMy.GetValue(0u), (double)(float)u.cMy.GetValue(1u), (double)(float)u.cMy.GetValue(2u),
                            (double)(float)u.cOff.GetValue(0u), (double)(float)u.cOff.GetValue(1u), (double)(float)u.cOff.GetValue(2u),
                            (double)(float)u.raw.GetValue(0u), (double)(float)u.raw.GetValue(1u), (double)(float)u.raw.GetValue(2u),
                            (double)(float)u.spA.GetValue(0u), (double)(float)u.spA.GetValue(1u));
                    fflush(stderr);
                }
            }
'''
src = io.open(tu, encoding='utf-8', newline='').read()
ANCHOR = 'pSX[(uint32_t)dst] = vx;'
assert src.count(ANCHOR) == 1, 'anchor %d' % src.count(ANCHOR)
src = src.replace(ANCHOR, DBG + '\n            ' + ANCHOR)
PRE = r'''
    {   // ==== [v2278 DBG] 前缀刚算完：判定输入(hrow/cAcc)是否已被毒 ====
        if ((int32_t)u.cOff.GetValue(0u) < 0 || (int32_t)u.cMy.GetValue(0u) < 0) {
            fprintf(stderr, "PRE C=%d cOff=[%d %d %d] cMy=[%d %d %d] cTot=[%d %d] cAcc=[%g %g %g] hrow=[%g %g %g]\n",
                    (int)C,
                    (int)u.cOff.GetValue(0u), (int)u.cOff.GetValue(1u), (int)u.cOff.GetValue(2u),
                    (int)u.cMy.GetValue(0u), (int)u.cMy.GetValue(1u), (int)u.cMy.GetValue(2u),
                    (int)u.cTot.GetValue(0u), (int)u.cTot.GetValue(1u),
                    (double)(float)u.cAcc.GetValue(0u), (double)(float)u.cAcc.GetValue(1u), (double)(float)u.cAcc.GetValue(2u),
                    (double)(float)u.hrow.GetValue(0u), (double)(float)u.hrow.GetValue(1u), (double)(float)u.hrow.GetValue(2u));
            fflush(stderr);
        }
    }
'''
PA = 'RadiusCsrPrefixVec<DD>(u, u.cAcc, u.hrow, u.cOff, u.cMy, u.cTot, C);'
print('prefix anchors=%d' % src.count(PA))
src = src.replace(PA, PA + '\n' + PRE)

CHK = r'''
        {   // ==== [v2278 DBG] 阶段探针（@LBL@）====
            const int32_t z0 = (int32_t)u.cMy.GetValue(0u);
            const int32_t z1 = (int32_t)u.cOff.GetValue(0u);
            const int32_t z2 = (int32_t)u.qMy.GetValue(0u);
            if (z0 < 0 || z1 < 0 || z2 < 0) {
                fprintf(stderr, "CHK[@LBL@] st=%ld cOff=%d cMy=%d qMy=%d C=%d\n",
                        (int)st, (int)z1, (int)z0, (int)z2, (int)C);
                fflush(stderr);
            }
        }
'''
SL = 'for (int64_t st = p0; st < p1; st += (int64_t)RadiusCsrUB<DD>::pblk) {'
LP = 'RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.x, st, len);'
print('slab anchors=%d loadpt anchors=%d' % (src.count(SL), src.count(LP)))
src = src.replace(SL, SL + '\n' + CHK.replace('@LBL@','slab-top'))
src = src.replace(LP, LP + '\n' + CHK.replace('@LBL@','after-load'))
io.open(tu, 'w', encoding='utf-8', newline='\n').write(src)
exe2 = os.path.join(c6.OUTD, '_%s_dbg2.exe' % PKG)
p = subprocess.run([ab.GXX, '-O1', '-g', '-std=c++17', '-w', '-pthread', '-o', exe2, tu],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
print('编译 rc=%d' % p.returncode)
if p.returncode != 0:
    print((p.stderr or '')[-3000:]); sys.exit(2)
name = 'dbg-k%d-m%d' % (K, M)
c = ab.case_of(name, N, M, 2, K, 6.000, ign=False, dtype='f32',
               seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7, bx=1, by=1)[1]
out = os.path.join(c6.OUTD, 'dbg2_k%d_m%d.txt' % (K, M))
ab.REF.dump_case(c, ab.CASE)
q = subprocess.run([exe2, ab.CASE, out, '1', '40', '0', '0', '0'],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
print('run rc=0x%08X' % (q.returncode & 0xFFFFFFFF))
for ln in (q.stderr or '').split('\n'):
    if 'DBG' in ln:
        print(ln)
