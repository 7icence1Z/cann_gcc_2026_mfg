# -*- coding: utf-8 -*-
"""V1 零回归：tools/radius_hostsim.py（官方本地对拍器）跑 v216-rzero 与 v115-suffixlocal。

只写 build/check_rzero/ 下的文件。hostsim 自己会在 build/ 根目录生成
radius_sim.cpp/.exe 与 radius_half.cpp/.exe 两个中间产物；本脚本先把已存在的
同名文件备份到 build/check_rzero/_bak/，跑完再恢复，保证 build/check_rzero/ 之外
一个字节都不变（并在报告里给出恢复前后 md5）。
"""
import hashlib
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'build', 'check_rzero')
BAK = os.path.join(OUT, '_bak')
BUILD = os.path.join(ROOT, 'build')

K216 = os.path.join(ROOT, 'ops', 'radius', 'v216-rzero', 'op_kernel', 'radius.cpp')
K115 = os.path.join(ROOT, 'ops', 'radius', 'v115-suffixlocal', 'op_kernel', 'radius.cpp')

SCRATCH = ('radius_sim.cpp', 'radius_sim.exe', 'radius_half.cpp', 'radius_half.exe')


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 16), b''):
            h.update(b)
    return h.hexdigest()


def snap():
    return {n: (md5(os.path.join(BUILD, n)) if os.path.exists(os.path.join(BUILD, n)) else None)
            for n in SCRATCH}


def run_one(tag, kernel):
    p = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'radius_hostsim.py'),
                        '--all', '--kernel', kernel],
                       cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    fn = os.path.join(OUT, 'V1_hostsim_%s.txt' % tag)
    with open(fn, 'w', encoding='utf-8', newline='\n') as f:
        f.write('$ python tools/radius_hostsim.py --all --kernel %s\n' % os.path.relpath(kernel, ROOT).replace('\\', '/'))
        f.write('returncode = %d\n' % p.returncode)
        f.write('---- stdout ----\n' + (p.stdout or '') + '\n---- stderr ----\n' + (p.stderr or ''))
    return p, fn


def main():
    before = snap()
    p216, f216 = run_one('v216-rzero', K216)
    p115, f115 = run_one('v115-suffixlocal', K115)
    after = snap()

    # 恢复 build/ 根目录下被 hostsim 覆盖/删除的中间产物
    restored = []
    for n in SCRATCH:
        cur = os.path.join(BUILD, n)
        bak = os.path.join(BAK, n)
        if os.path.exists(bak):
            shutil.copyfile(bak, cur)
            restored.append(n)
        elif os.path.exists(cur) and before[n] is None:
            os.remove(cur)
            restored.append(n + '(removed)')
    final = snap()

    raw216 = open(os.path.join(OUT, 'V1_hostsim_v216-rzero.txt'), 'rb').read()
    raw115 = open(os.path.join(OUT, 'V1_hostsim_v115-suffixlocal.txt'), 'rb').read()
    # 去掉第一行（命令里的 kernel 路径不同）再比
    def body(b):
        i = b.find(b'returncode')
        return b[i:]
    same = body(raw216) == body(raw115)

    print('rc216=%d rc115=%d' % (p216.returncode, p115.returncode))
    print('kernel md5 v216=%s v115=%s same=%s'
          % (md5(K216), md5(K115), md5(K216) == md5(K115)))
    print('hostsim 输出（去首行路径后）逐字节相同: %s' % same)
    for tag, t in (('v216', p216.stdout), ('v115', p115.stdout)):
        for ln in t.splitlines():
            if '用例' in ln and '不一致' in ln:
                print('%s 汇总: %s' % (tag, ln.strip()))
    print('scratch before:', before)
    print('scratch restored:', restored)
    print('scratch final:', final)
    print('scratch 与 before 一致:', final == before)
    return 0 if (same and p216.returncode == p115.returncode) else 1


if __name__ == '__main__':
    sys.exit(main())
