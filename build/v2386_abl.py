# -*- coding: utf-8 -*-
"""v2386 · c4 逐原语预算消融驱动器（新建脚本；不改任何既有脚本/既有包）。

每个消融 = 把 ops/radius/v2386-c4aos/op_kernel/radius.cpp 从基线包 v2335-us4-fma 重拷，
做**单处**运行时假守卫替换（行数不变，避免行号漂移），跑 build/laneprobe.py，打印逐原语预算表。
用法：
    python -X utf8 -B build/v2386_abl.py <name>     # 单发
    python -X utf8 -B build/v2386_abl.py all        # 依次全跑
    python -X utf8 -B build/v2386_abl.py restore    # 恢复基线逐字节
"""
import hashlib
import io
import os
import re
import subprocess
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2386-c4aos')
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
KREL = os.path.join('op_kernel', 'radius.cpp')


def G(cond, body):
    return 'if (%s) { %s }' % (cond, body)


ABL = {
    # ① 距离链：每 (查询块, 平面) 一条 Adds（L5153）
    'chain_adds': ('Adds(tgt[ts * as], src, -y, al);',
                   G('al == 0u', 'Adds(tgt[ts * as], src, -y, al);')),
    # ② 距离链：批级 Mul（L5156）
    'chain_mul': ('Mul(tgt, tgt, tgt, (uint32_t)w);',
                  G('w == 0', 'Mul(tgt, tgt, tgt, (uint32_t)w);')),
    # ③ 距离链：批级 Add 累加（L5158）
    'chain_acc': ('if (d) { Add(dB, dB, tgt, (uint32_t)w); PipeBarrier<PIPE_V>(); }',
                  'if (d && w == 0) { Add(dB, dB, tgt, (uint32_t)w); PipeBarrier<PIPE_V>(); }'),
    # ④ 批数探针（L5213 CompareScalar，每批一条）
    'batch_cmp': ('CompareScalar(u.msk, dB, a.r2, CMPMODE::LE, (uint32_t)w);',
                  G('w == 0', 'CompareScalar(u.msk, dB, a.r2, CMPMODE::LE, (uint32_t)w);')),
    # ⑤ 整池排序臂（L5105）
    'pool_sort': ('if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }',
                  'if (spOK && (!useHalo) && al == 0u) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }'),
    # ⑥ 阶段 3 shHist：点直方图的 40 次 Adds（L4602）
    'sh_padds': ('Adds(dstPre, u.cAcc, 0.0f, (uint32_t)sLen);',
                 G('sLen == 0', 'Adds(dstPre, u.cAcc, 0.0f, (uint32_t)sLen);')),
    # ⑦ 阶段 3 shHist：点直方图的 40 次 Add（L4604）
    'sh_padd': ('Add(u.cAcc, u.cAcc, srcRow, (uint32_t)sLen);',
                G('sLen == 0', 'Add(u.cAcc, u.cAcc, srcRow, (uint32_t)sLen);')),
    # ⑧ 阶段 3 shHist：查询直方图的 40 次 Adds（L4623）
    'sh_qadds': ('Adds(dstPre, u.qAcc, 0.0f, (uint32_t)sLen);',
                 G('sLen == 0', 'Adds(dstPre, u.qAcc, 0.0f, (uint32_t)sLen);')),
    # ⑨ 阶段 3 shHist：查询直方图的 40 次 Add（L4625）
    'sh_qadd': ('Add(u.qAcc, u.qAcc, srcRow, (uint32_t)sLen);',
                G('sLen == 0', 'Add(u.qAcc, u.qAcc, srcRow, (uint32_t)sLen);')),
    # ⑩ 阶段 3 shHist 回写：每核 40+40 次单行 DataCopyPad（L4611/L4631）
    'sh_wb1': ('DataCopyPad(gPH[(uint32_t)(r * C + c0)], u.hblk[(uint32_t)((40 + r) * sLen)],',
               G('sLen == 0', 'DataCopyPad(gPH[(uint32_t)(r * C + c0)], u.hblk[(uint32_t)((40 + r) * sLen)],')),
    # ⑪ 阶段 6 向量化 out[0] 填充（L5568/5589/5596/5603）
    'p6_slot': ('Adds(u.ppx[(uint32_t)(r2 * kk8)], u.ppx[0u], 0.0f, (uint32_t)kk8);',
                G('kk8 == 0', 'Adds(u.ppx[(uint32_t)(r2 * kk8)], u.ppx[0u], 0.0f, (uint32_t)kk8);')),
    'p6_cnt': ('Adds(u.ppz, u.raw, (float)(int32_t)(q0 + tb), nb8);',
               G('nb8 == 0', 'Adds(u.ppz, u.raw, (float)(int32_t)(q0 + tb), nb8);')),
    'p6_add': ('Adds(u.ppy, u.ppy, 1.0f, totN);',
               G('totN == 0u', 'Adds(u.ppy, u.ppy, 1.0f, totN);')),
    'p6_tmp': ('Adds(u.ppz, u.tmp, 1.0f, totN);',
               G('totN == 0u', 'Adds(u.ppz, u.tmp, 1.0f, totN);')),
    # ⑫ 每格 int32 视图拷贝（L4774 / L4843）
    'cell_my': ('Adds(cAccI, u.cMy, (int32_t)0, (uint32_t)C);',
                G('C == 0', 'Adds(cAccI, u.cMy, (int32_t)0, (uint32_t)C);')),
    'cell_qmy': ('if (myf) { Adds(qAccI, u.qMy, (int32_t)0, (uint32_t)C); }',
                 'if (myf && C == 0) { Adds(qAccI, u.qMy, (int32_t)0, (uint32_t)C); }'),
    # ⑬ ppz 投毒（DD==2 死写，L5002）
    'poison_z': ('Duplicate(u.ppz, POISON, al);',
                 G('al == 0u', 'Duplicate(u.ppz, POISON, al);')),
    # ⑭ spOK 臂逐查询 GatherMask（3 行；L5226-5228）
    'gmsk': ('''GatherMask(ddI[(uint32_t)(tq * as)], u.ppj.template ReinterpretCast<int32_t>(),
                                       u.msk.template ReinterpretCast<uint32_t>()[(uint32_t)((tq * as) / 32)],
                                       true, (uint32_t)al, {1, 1, 0, 0}, nhv[tq]);''',
             '''if (al == 0u) { GatherMask(ddI[(uint32_t)(tq * as)], u.ppj.template ReinterpretCast<int32_t>(),
                                       u.msk.template ReinterpretCast<uint32_t>()[(uint32_t)((tq * as) / 32)],
                                       true, (uint32_t)al, {1, 1, 0, 0}, nhv[tq]); }'''),
    # ⑮ spOK 臂逐查询 Cast（L5239）
    'cast': ('Cast(rw, u.dd[(uint32_t)(tq * as)], RoundMode::CAST_NONE, (uint32_t)nc8);',
             'Cast(rw, u.dd[(uint32_t)(tq * as)], RoundMode::CAST_NONE, (uint32_t)(nc8 * 0));'),
}


SHIP_MD5 = '720d11fa469f78440bbb2ff76f33a318'   # v2386-c4aos 交付态 kernel 的 md5


def restore(force=False):
    # [2026-12-04] 交付后保护：包内文件已不是本脚本的消融基点时，默认**拒绝覆盖**，
    #   否则一次 python -B build/v2386_abl.py restore 就会把交付态抹成父包。
    b = io.open(os.path.join(BASE, KREL), 'rb').read()
    cur = io.open(os.path.join(PKG, KREL), 'rb').read()
    if (not force) and hashlib.md5(cur).hexdigest() != hashlib.md5(b).hexdigest():
        raise SystemExit(
            '!! refuse to overwrite %s\n'
            '   current kernel is neither the parent package nor the shipped state.\n'
            '   use build/v2386_bisect.py ship to rebuild the deliverable.' % PKG)
    with io.open(os.path.join(PKG, KREL), 'wb') as f:
        f.write(b)
    return b


def patch(name):
    old, new = ABL[name]
    b = restore()
    txt = b.decode('utf-8')
    cnt = txt.count(old)
    if cnt != 1:
        print('!! %s 命中 %d 次（需恰好 1 次）' % (name, cnt))
        return False
    out = txt.replace(old, new).encode('utf-8')
    assert b.count(b'\r\n') == 0 and out.count(b'\r\n') == 0
    with io.open(os.path.join(PKG, KREL), 'wb') as f:
        f.write(out)
    print('[patched] %s  (%d -> %d B)' % (name, len(b), len(out)))
    return True


KEEP = ('c4-n24025', 'Adds ', 'Add  ', 'Duplicate', 'GatherMask', 'Gather ',
        'MrgSort', 'Mul ', 'Muls', 'Sub ', 'Maxs', 'Mins', 'Sort32x4',
        'CmpScalar', 'Cast ', '逐原语', 'LOCAL COUNT', '每核 lane', '每核 get',
        '每核 DataCopyPad', '总计', '每核 ')


def run(tag):
    r = subprocess.run([sys.executable, '-X', 'utf8', '-B',
                        os.path.join(ROOT, 'build', 'laneprobe.py'), 'v2386-c4aos'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8',
                       errors='replace')
    print('===== [%s] =====' % tag)
    for ln in (r.stdout or '').split('\n'):
        if any(t in ln for t in KEEP):
            print(ln.rstrip())
    if r.returncode != 0:
        print('!! exit', r.returncode, (r.stderr or '')[-600:])


if __name__ == '__main__':
    which = sys.argv[1] if len(sys.argv) > 1 else 'restore'
    if which == 'restore':
        restore()
        print('[restored] baseline bytes')
    elif which == 'all':
        for nm in sys.argv[2:] or list(ABL):
            if patch(nm):
                run(nm)
        restore()
        print('[restored] baseline bytes')
    else:
        if patch(which):
            run(which)
