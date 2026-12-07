# -*- coding: utf-8 -*-
"""v551-segwide 的两份**负控制**（改坏一个关键量 ⇒ 对拍台必须变红）。

为什么需要两份：本包的唯一变量是"搬运次数"，它有**两个面**，各自都能被改坏，而只有一个能红就说明另一边是死码。
  N1 = 把**整块一次搬**的 `blockLen` 减半（`cpw.blockLen` 的 `* 4u` → `* 2u`）：
       原面只装进 `[0,n/2)`，其余是上一轮的残留 ⇒
       预期：n <= 4096 的格**全红**（整块路），n > 4096 的格**全绿**（它们根本不碰 `vwide`）。
  N2 = 把**逐块路**的 `blockLen` 减半（`cpp.blockLen` 的 `* 4u` → `* 2u`，只影响 `RadiusSegRange` 的 else 支）：
       预期：n > 4096 的格**全红**（fail-open 支），n <= 4096 的格**全绿**（整块路不读它）。
两份都跑 `_suite_seg.py`（8 格，全 n<=4096）与 `_suite_wide.py`（13 格，含 4096/4097 边界）。
跑完 `finally` 重新生成包并核 md5/字节数，保证留下的还是干净的那一份。

（试过但**作废**的一种 N1：把 `vwide` 的起点挪 `DD*4` 字节。它对 A==B 是**恒等**——
 `DataCopyPad` 的落点和 `Gather` 的读点都由同一个 `LocalTensor` 导出，整体平移不改变任何相对偏移。
 这条记在 NOTES §4 里当反例：**负控制必须破坏"对应关系"，只平移基址破坏不了。**）

用法：python -X utf8 -B build\\_neg_v551.py
"""
import io
import os
import re
import subprocess
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
PKG = 'v551-segwide'
K = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
MD5 = 'FF5774B6ABF4EB3689DA3DED1D16DEA2'
BYTES = 159358

SEG_CASES = ['seg-n512-d2-k16', 'seg-n1024-d2-k16', 'seg-n2500-d2-k16', 'seg-n1024-d3-k16',
             'seg-n1024-f16-k16', 'seg-n512-k4-dense', 'seg-by4-n1024-k8', 'seg-ign-n1024']
WIDE_LE = ['wide-n4096-d2-k16']
WIDE_GT = ['wide-n4097-d2-k16', 'wide-n6000-d2-k16', 'wide-n8192-d2-k8', 'wide-n5000-d3-k16']
# 两格对"坐标被改坏"结构性不敏感，只能不判（不是放水，理由写在打印里）：
#   fp16 格本来就不进向量支；dense 格 r=12/half=4 ⇒ 云内任意两点都命中 ⇒ 输出只由扫描序决定。
SKIP_SEG = {'seg-n1024-f16-k16': 'fp16 不进向量支', 'seg-n512-k4-dense': '全点命中 ⇒ 对坐标损坏不敏感'}

N1_A = 'cpw.blockLen = (uint32_t)(n * DD) * 4u;'
N1_B = 'cpw.blockLen = (uint32_t)(n * DD) * 2u;'
N2_A = 'cpp.blockLen = (uint32_t)(valid * DD) * 4u;'
N2_B = 'cpp.blockLen = (uint32_t)(valid * DD) * 2u;'


def gen():
    p = subprocess.run([sys.executable, '-X', 'utf8', '-B', os.path.join('build', '_mk_v551.py')],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('重新生成失败:\n' + (p.stdout or '') + (p.stderr or ''))
    return p.stdout


def md5f():
    import hashlib
    return hashlib.md5(io.open(K, 'rb').read()).hexdigest().upper(), os.path.getsize(K)


def run(suite):
    p = subprocess.run([sys.executable, '-X', 'utf8', '-B', os.path.join('build', suite), PKG],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    return p.stdout + (p.stderr or ''), p.returncode


def cell(out, name, tag=None):
    pat = r'^\s+%s\s+%sA==B: (True|False)' % (
        re.escape(name), (re.escape(tag) + r'\s+') if tag else '')
    mm = re.search(pat, out, re.M)
    return None if mm is None else (mm.group(1) == 'True')


def patch(a, b, tag):
    t = io.open(K, encoding='utf-8', newline='').read()
    n = t.count(a)
    assert n == 1, ('锚点不唯一: %s count=%d' % (tag, n))
    io.open(K, 'w', encoding='utf-8', newline='').write(t.replace(a, b))


def report(tag, segout, wideout, want_seg, want_le, want_gt):
    rows, bad, skip = [], 0, 0
    for nm in SEG_CASES:
        if nm in SKIP_SEG:
            rows.append(('_suite_seg/%s' % nm, cell(segout, nm), None))
            skip += 1
            continue
        ok = cell(segout, nm)
        rows.append(('_suite_seg/%s' % nm, ok, want_seg))
        bad += (ok is not want_seg)
    for nm in WIDE_LE:
        ok = cell(wideout, nm, 'v313')
        rows.append(('_suite_wide/%s' % nm, ok, want_le))
        bad += (ok is not want_le)
    for nm in WIDE_GT:
        ok = cell(wideout, nm, 'v313')
        rows.append(('_suite_wide/%s' % nm, ok, want_gt))
        bad += (ok is not want_gt)
    print('  %-28s %-8s %-8s %s' % ('格（v313 入口）', 'A==B', '期望', '判'))
    for nm, ok, want in rows:
        print('  %-28s %-8s %-8s %s' % (nm, ok, '-' if want is None else want,
                                        '不判' if want is None else ('OK' if ok is want else '**不符**')))
    print('  %s: %s (%d 处不符, %d 格不判)' % (tag, 'PASS' if bad == 0 else 'FAIL', bad, skip))
    return bad


def main():
    md5, nb = md5f()
    assert (md5, nb) == (MD5, BYTES), ('起点不对，先重生成', md5, nb)
    total = 0
    try:
        for tag, a, b, ws, wle, wgt in [
                ('N1 整块 DMA 的 blockLen 减半', N1_A, N1_B, False, False, True),
                ('N2 逐块路 blockLen 减半', N2_A, N2_B, True, True, False)]:
            print('== %s ==' % tag)
            gen()
            patch(a, b, tag)
            segout, _ = run('_suite_seg.py')
            wideout, _ = run('_suite_wide.py')
            nmis = report(tag, segout, wideout, ws, wle, wgt)
            sealed = ('RESULT: FAIL' in segout) if not ws else ('RESULT: PASS' in segout)
            print('  _suite_seg 整体 RESULT 与期望一致: %s' % sealed)
            total += nmis + (0 if sealed else 1)
            print('')
    finally:
        gen()
        md5, nb = md5f()
        print('恢复后: md5=%s bytes=%d  %s' % (
            md5, nb, 'OK' if (md5, nb) == (MD5, BYTES) else '**不一致**'))
        assert (md5, nb) == (MD5, BYTES)
    print('NEG RESULT: %s' % ('PASS' if total == 0 else 'FAIL'))
    return 0 if total == 0 else 1


sys.exit(main())
