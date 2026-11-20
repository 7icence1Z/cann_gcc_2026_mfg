# -*- coding: utf-8 -*-
"""跑六个探针变体（+ v22 基线）的本地对拍，抽汇总行、记 md5，写 build/grid/readings.json。"""
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LOGS = os.path.join(ROOT, 'build', 'grid', 'logs')
HOSTSIM = os.path.join(ROOT, 'build', 'grid', 'hostsim.py')
VARIANTS = ['v22', 'v24', 'v26', 'v27', 'v28', 'v29', 'v30', 'v31', 'v32', 'v33']


def main():
    os.makedirs(LOGS, exist_ok=True)
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUTF8'] = '1'
    rj = os.path.join(ROOT, 'build', 'grid', 'readings.json')
    out = json.load(open(rj, encoding='utf-8')) if os.path.exists(rj) else {}
    todo = sys.argv[1:] or VARIANTS
    for v in todo:
        kpath = os.path.join(ROOT, 'ops', 'radius', v, 'op_kernel', 'radius.cpp')
        md5 = hashlib.md5(open(kpath, 'rb').read()).hexdigest()
        p = subprocess.run([sys.executable, HOSTSIM, '--all', '--kernel', kpath],
                           capture_output=True, text=True, encoding='utf-8',
                           errors='replace', env=env)
        raw = (p.stdout or '') + (p.stderr or '')
        open(os.path.join(LOGS, 'hostsim_%s.log' % v), 'w', encoding='utf-8', newline='\n').write(raw)
        m = re.search(r'(\d+)\s*用例,\s*(\d+)\s*处不一致', raw)
        h = re.search(r'fp16 位变换:\s*(\d+)/65536 不一致', raw)
        sample = re.search(r'(PASS|FAIL) 题面样例', raw)
        canary = 'CANARY' in raw
        row = {
            'md5': md5,
            'kernel_bytes': os.path.getsize(kpath),
            'cases': int(m.group(1)) if m else None,
            'fails': int(m.group(2)) if m else None,
            'fp16_bad': int(h.group(1)) if h else None,
            'sample': sample.group(1) if sample else None,
            'canary': canary,
            'rc': p.returncode,
        }
        out[v] = row
        print('%-4s md5=%s cases=%s fails=%s fp16=%s sample=%s canary=%s rc=%s'
              % (v, md5[:8], row['cases'], row['fails'], row['fp16_bad'],
                 row['sample'], row['canary'], row['rc']))
    with open(os.path.join(ROOT, 'build', 'grid', 'readings.json'), 'w',
              encoding='utf-8', newline='\n') as f:
        json.dump(out, f, ensure_ascii=False, indent=2, sort_keys=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
