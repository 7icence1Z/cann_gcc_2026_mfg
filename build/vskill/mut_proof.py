# -*- coding: utf-8 -*-
"""v2569-qvsvec 变异自证：只在本脚本内存里改字节，落盘 -> 跑门② -> 还原 -> 验 md5。
用法: python -X utf8 -B build/vskill/mut_proof.py
"""
import io
import os
import subprocess
import sys
import hashlib

K = os.path.join('ops', 'radius', 'v2569-qvsvec', 'op_kernel', 'radius.cpp')
G2 = [sys.executable, '-X', 'utf8', '-B',
      os.path.join('build', 'uslean2', 'harness_uslean32.py'),
      'v2569-qvsvec', '--bns=40']
ORIG_MD5 = '4e90e5c9a4b6af032a6493b93b0eccad'


def rd():
    return io.open(K, 'r', encoding='utf-8', newline='').read()


def wr(t):
    with io.open(K, 'w', encoding='utf-8', newline='') as f:
        f.write(t)


def md5():
    return hashlib.md5(io.open(K, 'rb').read()).hexdigest()


def g2(tag):
    p = subprocess.run(G2, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = p.stdout.decode('utf-8', 'replace')
    lines = [l for l in out.split('\n') if l.strip()]
    fails = [l for l in lines if ('FAIL' in l or 'DIFF' in l)]
    res = [l for l in lines if l.startswith('RESULT') or l.startswith('用例')]
    print('--- 门② %s (exit=%d) ---' % (tag, p.returncode))
    print('\n'.join(res[-3:]))
    print('  红格数 = %d' % len(fails))
    for l in fails[:6]:
        print('   ', l.strip()[:150])
    print()
    return len(fails)


MUTS = [
    ('M1  RadiusSmallDirect 的 y 标量取指错维（yb+1 -> yb，fp16 与 fp32 各一行）',
     [('yy1[t] = rawYf.GetValue(yb + 1u);', 'yy1[t] = rawYf.GetValue(yb);'),
      ('yy1[t] = rawY.GetValue(yb + 1u);', 'yy1[t] = rawY.GetValue(yb);')]),
    ('M2  RadiusGridScan 的逐命中标量取下标错步长（DD*4 -> DD*4+1，4 处同源拷贝全改）',
     [('sel.GetValue((uint32_t)r) / (int32_t)(DD * 4)',
       'sel.GetValue((uint32_t)r) / (int32_t)(DD * 4 + 1)')]),
]


def main():
    base = rd()
    print('原 md5 = %s  (期望 %s)  %s\n' % (md5(), ORIG_MD5, 'MATCH' if md5() == ORIG_MD5 else 'MISMATCH'))
    print('基线门②（未改）：')
    g2('baseline')
    rows = []
    for name, pairs in MUTS:
        t = base
        ok = True
        for a, b in pairs:
            n = t.count(a)
            if n < 1:
                print('!! 锚点出现 %d 次，跳过: %r' % (n, a[:60]))
                ok = False
                break
            t = t.replace(a, b)
            print('   锚点 %r ... 命中 %d 处' % (a[:56], n))
        if not ok:
            continue
        wr(t)
        n = g2(name)
        wr(base)
        rows.append((name, n))
        assert md5() == ORIG_MD5, '还原失败! %s' % md5()
    print('=== 汇总 ===')
    for name, n in rows:
        print('%-70s 红格 %d  %s' % (name[:70], n, 'RED(有区分力)' if n else 'GREEN(零覆盖!)'))
    print('\n最终 md5 = %s  %s' % (md5(), 'MATCH' if md5() == ORIG_MD5 else 'MISMATCH'))


if __name__ == '__main__':
    main()
