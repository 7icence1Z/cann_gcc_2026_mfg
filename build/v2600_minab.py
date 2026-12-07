# -*- coding: utf-8 -*-
"""[v2600] 精简 A/B：每 /run 只跑 1 个 fixture（base→cand），tries=1，绝不产生重试副本。

用法: python -X utf8 -B build/v2600_minab.py [start] [count]
写 build/v2600_minab.log，已有行跳过（可续跑）。每个 driver 远端 15 s 超时。
"""
import importlib.util
import io
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, 'v2600_minab.log')
spec = importlib.util.spec_from_file_location('dev', os.path.join(HERE, 'devlab9502.py'))
dev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dev)

FX = [(2048, 32, 1536, '0.1'), (2048, 32, 1536, '2.0'),
      (2048, 32, 2048, '0.1'), (2048, 32, 2048, '2.0'),
      (2048, 32, 4096, '0.1'), (2048, 32, 4096, '2.0'),
      (2048, 16, 2048, '0.1'), (2048, 16, 2048, '2.0'),
      (2048, 16, 4096, '0.1'), (2048, 16, 4096, '2.0')]


def done():
    s = set()
    if os.path.exists(LOG):
        for ln in io.open(LOG, encoding='utf-8', errors='replace'):
            if ln.startswith('RD'):
                d = dict(x.split('=', 1) for x in ln.split() if '=' in x)
                # 只把 base+cand 都到齐的算完成（以 cand 行为准）
                if d.get('tag') == 'v2600c6c':
                    s.add((d['m'], d['K'], d['n'], d['r']))
    return s


def call(cmd, timeout=30):
    try:
        r = dev._req('/run', 'POST', {'cmd': cmd, 'timeout': timeout,
                                      'cwd': '/workspace/run_9502'},
                     timeout=(15, timeout + 15), tries=1)
        return 0, (r.get('out') or '') + (r.get('err') or '')
    except BaseException as e:  # noqa: BLE001
        return 1, '%s: %s' % (type(e).__name__, e)


def main(start, count):
    d = done()
    todo = [x for x in FX if (str(x[0]), str(x[1]), str(x[2]), x[3]) not in d]
    todo = todo[start:start + count]
    print('todo=%d' % len(todo))
    with io.open(LOG, 'a', encoding='utf-8', newline='\n') as f:
        for (m, k, n, r) in todo:
            cmd = 'bash /workspace/run_9502/c6_pair.sh %d %d %d %s 1' % (m, k, n, r)
            t0 = time.time()
            rc, out = call(cmd)
            lines = [l for l in out.split('\n') if l.startswith('RD')]
            for l in lines:
                f.write(l + '\n')
                print(l)
            f.write('-- pair m=%d K=%d n=%d r=%s rc=%d lines=%d wall=%.1fs\n' %
                    (m, k, n, r, rc, len(lines), time.time() - t0))
            f.flush()
            if len(lines) != 2:
                print('PAIR INCOMPLETE m=%d K=%d n=%d r=%s rc=%d %s' %
                      (m, k, n, r, rc, out.strip()[-200:]))
    print('MINAB DONE')


if __name__ == '__main__':
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 0,
         int(sys.argv[2]) if len(sys.argv) > 2 else 10)
