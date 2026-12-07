# -*- coding: utf-8 -*-
"""v2396-histrep 生成器：阶段 2 两条标量直方图的**复跑探针**（仪器包，不是优化包）。

做法：把「点直方图」与「查询直方图」两段**逐字再跑一遍**，累计写进一张丢弃表 `scr`；
真实 `u.cAcc / u.qAcc / cidP / gPH / gQH` 一个字节都不动 ⇒ 输出逐位相同 ⇒ 8/8 Pass 仍然成立。
于是判题机上的 Δµs 就是这两段直方图的**边际价**（加法可交换，与相位切分无关）。

唯一变量：+1 遍点直方图 + 1 遍查询直方图（`DD == 2` 才开；DD==3 的 UB 尾部无富余，直接跳过）。

用法： python -X utf8 -B build/v2396_build.py [build|check]
"""
import hashlib
import io
import os
import shutil
import subprocess
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2396-histrep')
KREL = os.path.join('op_kernel', 'radius.cpp')
KEEP = [
    os.path.join('op_kernel', 'radius.cpp'),
    os.path.join('op_kernel', 'radius_tiling.h'),
    os.path.join('op_kernel', 'tiling_key_radius.h'),
    os.path.join('op_host', 'radius.cpp'),
]

GUARD = '''    // ===== [v2396] 复跑探针：把上面这段直方图**整段再跑一遍**，累计只写丢弃表 `scr` =====
    //   目的：量「%s」在真机上的边际价。真实 `u.cAcc/u.qAcc/cidP` 一字不动 ⇒ 输出逐位相同。
    //   `scr` 落在 `u.ppz` 的 [5*pblk, 5*pblk + C) 段落 —— DD==2 时该窗口是死区
    //   （`ppz` 只在 DD==3 被读写，RadiusCsrUB L3648-3649 / v2386 NOTES §2-C 已核），
    //   且整段仍在 `ppz` 自身的 pcap 之内 ⇒ 连形式上的越界都没有。
    {  // [v2396] 探针作用域：两处插入同名局部量，靠块作用域隔离
    const bool repOK = (DD == 2) && ((int32_t)(%s) + C <= (int32_t)RadiusCsrUB<DD>::pcap);
    if (repOK) {
        LocalTensor<float> scr = u.ppz[(uint32_t)(%s)];
        Duplicate(scr, 0.0f, (uint32_t)C);
        PipeBarrier<PIPE_V>();
        for (int64_t rs = %s; rs < %s; rs += (int64_t)RadiusCsrUB<DD>::pblk) {
            const int64_t rr = %s - rs;
            const int32_t rl = (int32_t)(rr < (int64_t)RadiusCsrUB<DD>::pblk ? rr : (int64_t)RadiusCsrUB<DD>::pblk);
            RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, %s, rs, rl);
            PipeBarrier<PIPE_V>();
            RadiusCsrCidInt<DD>(u, u.raw, cidTab, gmn, iv, gn, rl, gx, gy);
            PipeBarrier<PIPE_ALL>();
            for (int32_t t = 0; t < rl; ++t) {
                const int32_t cid = u.cidA.GetValue((uint32_t)t);
                scr.SetValue((uint32_t)cid, scr.GetValue((uint32_t)cid) + 1.0f);
            }
        }
        PipeBarrier<PIPE_ALL>();
        // scr 到此丢弃（不参与任何后续计算）
    }
    }
'''

OLD_P = '''    }
    PipeBarrier<PIPE_ALL>();
    DataCopyPad(gPH[(uint32_t)(a.bid * C)], u.cAcc, {1u, (uint32_t)(C * 4), 0u, 0u, 0u});'''
NEW_P = '''    }
''' + (GUARD % ('点直方图（p0..p1）', '5 * RadiusCsrUB<DD>::pblk',
              '5 * RadiusCsrUB<DD>::pblk',
              'p0', 'p1', 'p1', 'a.x')) + '''    PipeBarrier<PIPE_ALL>();
    DataCopyPad(gPH[(uint32_t)(a.bid * C)], u.cAcc, {1u, (uint32_t)(C * 4), 0u, 0u, 0u});'''

OLD_Q = '''    }
    PipeBarrier<PIPE_ALL>();
    DataCopyPad(gQH[(uint32_t)(a.bid * C)], u.qAcc, {1u, (uint32_t)(C * 4), 0u, 0u, 0u});'''
NEW_Q = '''    }
''' + (GUARD % ('查询直方图（q0..q1）', '5 * RadiusCsrUB<DD>::pblk',
              '5 * RadiusCsrUB<DD>::pblk',
              'q0', 'q1', 'q1', 'a.y')) + '''    PipeBarrier<PIPE_ALL>();
    DataCopyPad(gQH[(uint32_t)(a.bid * C)], u.qAcc, {1u, (uint32_t)(C * 4), 0u, 0u, 0u});'''

EDITS = [('P', OLD_P, NEW_P), ('Q', OLD_Q, NEW_Q)]


def md5(b):
    return hashlib.md5(b).hexdigest()


def build():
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
    s = io.open(os.path.join(PKG, KREL), encoding='utf-8', newline='').read()
    print('  kernel 行数 %d（父包 %d）' % (s.count('\n'),
                                          io.open(os.path.join(BASE, KREL), encoding='utf-8', newline='').read().count('\n')))


if __name__ == '__main__':
    act = sys.argv[1] if len(sys.argv) > 1 else 'build'
    if act == 'build':
        build()
        report()
    elif act == 'check':
        r = subprocess.run([sys.executable, '-X', 'utf8', '-B',
                            os.path.join(ROOT, 'build', 'laneprobe.py'), 'v2396-histrep'],
                           cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
        for ln in (r.stdout or '').split('\n'):
            if ln.startswith('c4-') or ln.startswith('c6-') or '[LOCAL COUNT]' in ln:
                print(ln)
