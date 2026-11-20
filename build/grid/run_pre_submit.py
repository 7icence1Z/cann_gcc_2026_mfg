# -*- coding: utf-8 -*-
"""对六个变体逐个跑 pre_submit（probe 语义，基线 v22），记录日志与 RESULT。"""
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GRID = os.path.join(ROOT, 'build', 'grid')
LOGS = os.path.join(GRID, 'logs')
VARS = ['v24', 'v26', 'v27', 'v28', 'v29', 'v30']


def main():
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUTF8'] = '1'
    out = {}
    for v in (sys.argv[1:] or VARS):
        cmd = [sys.executable, 'tools/pre_submit.py', 'ops/radius/%s' % v,
               '--base', 'ops/radius/v22', '--semantics', 'probe']
        p = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True,
                           encoding='utf-8', errors='replace', env=env)
        raw = (p.stdout or '') + (p.stderr or '')
        open(os.path.join(LOGS, 'pre_submit_%s.log' % v), 'w', encoding='utf-8',
             newline='\n').write(raw)
        gates = {}
        for m in re.finditer(r'\b(OK|FAIL)\s+\[(S\d)\]\s*(.*)', raw):
            gates[m.group(2)] = (m.group(1), m.group(3).strip())
        res = re.search(r'RESULT:\s*(\S+)', raw)
        out[v] = {'rc': p.returncode, 'result': res.group(1) if res else None, 'gates': gates}
        print('%-4s RESULT=%-4s rc=%d  %s' % (v, out[v]['result'], p.returncode,
              ' | '.join('%s=%s' % (k, gates[k][0]) for k in sorted(gates))))
        if out[v]['result'] != 'PASS':
            print(raw[-2500:])
    pj = os.path.join(GRID, 'pre_submit.json')
    all_out = json.load(open(pj, encoding='utf-8')) if os.path.exists(pj) else {}
    all_out.update(out)
    with open(pj, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(all_out, f, ensure_ascii=False, indent=2, sort_keys=True)
    return 0 if all(r['result'] == 'PASS' for r in out.values()) else 1


if __name__ == '__main__':
    sys.exit(main())
