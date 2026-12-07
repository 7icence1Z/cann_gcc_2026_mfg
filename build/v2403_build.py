# -*- coding: utf-8 -*-
"""v2403-recheckrep 生成器：精确复核**距离链**的复跑探针（PASS 型仪器，不是优化包）。

做法：把 `RadiusGlobalCSR` 里「逐查询批的距离链」`for (d...) { Adds x nb; Mul; (Add) }`
**原封不动再跑一遍**，紧贴在真链**之前**；真链随后把 [0, w) 逐 lane 覆写
⇒ 真实 `dB/tB/u.msk/GatherMask 结果/pCN/out` 一个字节都不动 ⇒ 34/34 逐字节相同。

于是判题机上的 Δµs 就是这段距离链（含它自己的 5 道 PIPE_V）的**边际价**。

唯一变量：+1 遍距离链（`DD == 2` 与 `DD == 3` 都走，`al` 由父包自己算）。

为什么不用死表（`u.ppz` 的 DD==2 死区）：死窗口只有 6 144 B = 1 536 float，
而本链的落点宽度 `w = nb * as` 最大 = `pcap` = 4 096 float ⇒ 死表装不下，
只能给小 `w` 的格量、大 `w` 的格静默漏测。复跑覆写版**不需要任何新缓冲**。

用法： python -X utf8 -B build/v2403_build.py [build|check]
"""
import hashlib
import io
import os
import shutil
import subprocess
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2403-recheckrep')
KREL = os.path.join('op_kernel', 'radius.cpp')
KEEP = [
    os.path.join('op_kernel', 'radius.cpp'),
    os.path.join('op_kernel', 'radius_tiling.h'),
    os.path.join('op_kernel', 'tiling_key_radius.h'),
    os.path.join('op_host', 'radius.cpp'),
]

# 插入点：批体内、距离链第一行之前（`w` 已定义）
OLD = '''                    const int32_t w = nb * as;
                    for (int32_t d = 0; d < DD; ++d) {
                        auto src = (d == 0) ? u.ppx : ((d == 1) ? u.ppy : u.ppz);
'''

REP = '''                    // ===== [v2403 · ALPRICE] `al` 路线价目探针：距离链**原封不动复跑一遍** =====
                    //   仪器，不是优化：紧随其后的真链是 [0, w) 的**最后写者**（`Mul` 覆盖满 w），
                    //   所以真实 `dB/tB` 的每个被消费 lane 都由真链重算 ⇒ 输出逐位不变。
                    //   ⇒ 不需要死表、不需要任何新缓冲 ⇒ 没有新的越界面。
                    //   口径：量的是「距离链 + 它自己的 5 道 PIPE_V」，不是纯算术。
                    {
                        for (int32_t dp = 0; dp < DD; ++dp) {
                            auto srcp = (dp == 0) ? u.ppx : ((dp == 1) ? u.ppy : u.ppz);
                            auto tgtp = (dp == 0) ? dB : tB;
                            for (int32_t tsp = 0; tsp < nb; ++tsp) {
                                const float yp = u.qcb.GetValue(
                                    (uint32_t)(dp * RadiusCsrUB<DD>::qblk + q + tsp));
                                Adds(tgtp[tsp * as], srcp, -yp, al);
                            }
                            PipeBarrier<PIPE_V>();
                            Mul(tgtp, tgtp, tgtp, (uint32_t)w);
                            PipeBarrier<PIPE_V>();
                            if (dp) { Add(dB, dB, tgtp, (uint32_t)w); PipeBarrier<PIPE_V>(); }
                        }
                    }
'''

NEW = '''                    const int32_t w = nb * as;
''' + REP + '''                    for (int32_t d = 0; d < DD; ++d) {
                        auto src = (d == 0) ? u.ppx : ((d == 1) ? u.ppy : u.ppz);
'''

EDITS = [('DIST', OLD, NEW)]


def md5(b):
    return hashlib.md5(b).hexdigest()


def build():
    # NOTES.md 由 build/v2403_notes.py 生成 ⇒ build 不该把它删掉（幂等重建时先留住）
    keep_notes = None
    npath = os.path.join(PKG, 'NOTES.md')
    if os.path.isfile(npath):
        keep_notes = io.open(npath, 'rb').read()
    if os.path.isdir(PKG):
        shutil.rmtree(PKG)
    for rel in KEEP:
        os.makedirs(os.path.join(PKG, os.path.dirname(rel)), exist_ok=True)
        shutil.copyfile(os.path.join(BASE, rel), os.path.join(PKG, rel))
    src = io.open(os.path.join(BASE, KREL), encoding='utf-8', newline='').read()
    assert src.count('\r') == 0
    for key, old, new in EDITS:
        n = src.count(old)
        assert n == 1, 'hunk %s hits %d times' % (key, n)
        src = src.replace(old, new)
    out = os.path.join(PKG, KREL)
    io.open(out, 'w', encoding='utf-8', newline='').write(src)
    b = io.open(out, 'rb').read()
    assert b.count(b'\r\n') == 0 and b[:3] != b'\xef\xbb\xbf' and b'\xef\xbf\xbd' not in b
    assert hashlib.md5(b).hexdigest() == '7063eb1ced004a81fafcb344262a9783', 'kernel md5 漂了'
    if keep_notes is not None:
        io.open(npath, 'wb').write(keep_notes)
    print('built %s' % out)


def report():
    tot = 0
    for rel in KEEP:
        b = io.open(os.path.join(PKG, rel), 'rb').read()
        tot += len(b)
        bb = io.open(os.path.join(BASE, rel), 'rb').read()
        print('  %-30s %7d B  %s  %s' % (rel.replace(os.sep, '/'), len(b), md5(b),
                                         '=base' if b == bb else 'CHANGED'))
    print('  4 文件合计 %d B (<%d)' % (tot, 390 * 1024))
    ks = io.open(os.path.join(PKG, KREL), encoding='utf-8', newline='').read()
    bs = io.open(os.path.join(BASE, KREL), encoding='utf-8', newline='').read()
    print('  kernel 行数 %d（父包 %d，+%d）' % (ks.count('\n'), bs.count('\n'),
                                               ks.count('\n') - bs.count('\n')))
    print('  CRLF=%d  BOM=%s  FFFD=%d' % (ks.count('\r\n'), ks[:1] == '\ufeff', ks.count('\ufffd')))


if __name__ == '__main__':
    act = sys.argv[1] if len(sys.argv) > 1 else 'build'
    if act == 'build':
        build()
        report()
    elif act == 'check':
        r = subprocess.run([sys.executable, '-X', 'utf8', '-B',
                            os.path.join(ROOT, 'build', 'laneprobe.py'), 'v2403-recheckrep'],
                           cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
        for ln in (r.stdout or '').split('\n'):
            if ln.startswith('c4-') or ln.startswith('c6-') or '[LOCAL COUNT]' in ln:
                print(ln)
