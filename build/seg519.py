#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""519 例：旧驱动(seg=0) vs 新驱动(seg=1) 的读数对照，并把差异归因。

背景（agent lead 与我在源码里各自复核过）：
    `tools/radius_hostsim.py` 的 run_kernel() 以前**从不设置 args_.seg**，
    而 v21/v22/v25 的 "ign 用例走批内窗" 全挂在 seg 上 ⇒ 旧读数里 ign 分支一次都没跑。
    本脚本用同一份 519 例，把两档读数并排打出来。

用法：python build/seg519.py [--log build/seg519.txt]
"""
import argparse
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PY = sys.executable

# (变体, RADIUS_SEG, RADIUS_POLICY, 这一档想证明什么)
RUNS = [
    ('ops/radius/v12', '0', 'spec', '历史读数（旧驱动 + 旧 ref）'),
    ('ops/radius/v12', '0', 'full', 'v12 真实语义（全量窗 + ign 剔除）'),
    ('ops/radius/v22', '0', 'spec', 'v22 在旧驱动下的读数'),
    ('ops/radius/v22', '1', 'v22', 'v22 真实语义（ign 切批 + 不剔除）'),
    ('ops/radius/v25', '0', 'spec', 'v25 在旧驱动下的读数（=历史 64）'),
    ('ops/radius/v25', '1', 'v25', 'v25 真实语义（ign 切批，x/y 同指针才剔除）'),
    ('ops/radius/v25', '1', 'v22', '对照：本模拟器造不出 x==y ⇒ 与 v22 档应完全同结果'),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--log', default=os.path.join(HERE, 'seg519.txt'))
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(errors='replace')
    except Exception:
        pass
    lines = ['== 519 例读数对照（生成: python build/seg519.py）==\n']
    for vdir, seg, pol, why in RUNS:
        env = dict(os.environ)
        env['PYTHONIOENCODING'] = 'utf-8'
        env['RADIUS_SEG'] = seg
        env['RADIUS_POLICY'] = pol
        p = subprocess.run([PY, 'tools/radius_hostsim.py', '--all',
                            '--kernel', vdir + '/op_kernel/radius.cpp'],
                           cwd=ROOT, capture_output=True, text=True,
                           encoding='utf-8', errors='replace', env=env)
        out = (p.stdout or '') + (p.stderr or '')
        m = re.search(r'(\d+)\s*用例,\s*(\d+)\s*处不一致', out)
        cases, fails = (int(m.group(1)), int(m.group(2))) if m else (0, -1)
        canary = out.count('CANARY')
        tags = sorted(set(re.findall(r'FAIL\[([^\]]+)\]', out)))
        lines.append('%-6s seg=%s policy=%-4s -> %d/%d 不一致, CANARY=%d  (%s)'
                     % (os.path.basename(vdir), seg, pol, fails, cases, canary, why))
        if fails:
            lines.append('        失配用例标签: %s' % (', '.join(tags) if tags else '(无 FAIL 行)'))
        if p.returncode != 0 and fails < 0:
            lines.append('        !! 运行失败, 尾部输出: %s' % out[-600:].replace('\n', ' | '))
        sys.stdout.write(lines[-1] + '\n')
        if len(lines) >= 2 and fails:
            sys.stdout.write(lines[-1] + '\n')
    text = '\n'.join(lines) + '\n'
    with open(a.log, 'w', encoding='utf-8') as f:
        f.write(text)
    print('\n' + text)
    print('已写入 %s' % a.log)
    return 0


if __name__ == '__main__':
    sys.exit(main())
