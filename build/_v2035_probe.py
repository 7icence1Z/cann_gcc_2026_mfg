# -*- coding: utf-8 -*-
"""机制覆盖证明（**不碰交付包**）：临时造一份探针副本 `ops/radius/v9999-probe-norot/`，
   把新臂里唯一一处"轮转量"参数 `rb` 换成 `-1`（= 不轮转 = 退回恒等序），跑**同一套** 69 用例，
   跑完立即删除该临时目录（`ops/radius/` 里不留任何新包）。

   判读：若 c2 形状真进过新臂，T 列读数**必然**与 REF 不同（报不一致 = 证据）；
         若与正式包逐字节相同，则说明新臂在这些用例里**从未生效**，"全绿"没有覆盖力。
"""
import io
import os
import shutil
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2035-us4-body')
NAME = 'v9999-probe-norot'
DST = os.path.join(ROOT, 'ops', 'radius', NAME)
OLD = 'RadiusSmallDirect<DD, FP16>(ax, s, s + t, a0, b0, a1, b1, true, rb)'
NEW = 'RadiusSmallDirect<DD, FP16>(ax, s, s + t, a0, b0, a1, b1, true, -1)'


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    try:
        k = os.path.join(DST, 'op_kernel', 'radius.cpp')
        b = open(k, 'rb').read()
        assert b.count(b'\r\n') == 0
        s = b.decode('utf-8')
        assert s.count(OLD) == 1, s.count(OLD)
        io.open(k, 'w', encoding='utf-8', newline='\n').write(s.replace(OLD, NEW))
        print('探针包:', DST, '（跑完即删）')
        r = subprocess.run([sys.executable, '-X', 'utf8', '-B',
                            os.path.join(ROOT, 'build', 'v2035_us4_body', 'suite_us4_sort.py'), NAME],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        lines = [l for l in (r.stdout or '').split('\n')
                 if ('REF==B==T' in l and 'False' in l) or 'RESULT:' in l or '编译 OK' in l]
        print('\n'.join(lines[-45:]))
        print('--- stderr tail ---')
        print('\n'.join((r.stderr or '').split('\n')[-5:]))
        print('probe exit:', r.returncode)
    finally:
        shutil.rmtree(DST, ignore_errors=True)
        print('已删除临时包:', not os.path.isdir(DST))


main()
