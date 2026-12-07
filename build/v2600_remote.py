# -*- coding: utf-8 -*-
"""[v2600] 逐 fixture、逐次 /run（tries=1）驱动远端 A/B，避免客户端重试造成并发上下文。

用法: python -X utf8 -B build/v2600_remote.py <mode> <start> <count>
  mode=all : 60 格全矩阵（m,K,n,r 笛卡尔）
  mode=r01 : 仅 r=0.1 子集（20 格，第二遍复测）
已有 `build/v2600_ab_rounds.log` 里出现过的 (mode,m,K,n,r,rd) 会跳过（可断点续跑）。
"""
import importlib.util
import io
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, 'v2600_ab_rounds.log')

spec = importlib.util.spec_from_file_location('dev', os.path.join(HERE, 'devlab9502.py'))
dev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dev)


def call(cmd, timeout=180):
    try:
        r = dev._req('/run', 'POST', {'cmd': cmd, 'timeout': timeout,
                                      'cwd': '/workspace/run_9502'},
                     timeout=(20, timeout + 20), tries=1)
        return 0, (r.get('out') or '') + (r.get('err') or '')
    except SystemExit as e:
        return 1, str(e)
    except BaseException as e:  # noqa: BLE001
        return 1, '%s: %s' % (type(e).__name__, e)


def done_keys():
    keys = set()
    if not os.path.exists(LOG):
        return keys
    for ln in io.open(LOG, encoding='utf-8', errors='replace'):
        if not ln.startswith('RD'):
            continue
        d = {}
        for it in ln.split():
            kv = it.split('=', 1)
            if len(kv) == 2:
                d[kv[0]] = kv[1]
        keys.add((d.get('RD'), d.get('m'), d.get('K'), d.get('n'), d.get('r'), d.get('tag')))
    return keys


def main(mode, start, count):
    if mode == 'all':
        fx = [(m, k, n, r) for m in (2048, 4096) for k in (32, 16)
              for n in (512, 1024, 1536, 2048, 4096) for r in ('0.1', '0.126', '2.0')]
        rd = '1'
    elif mode == 'big':
        fx = [(m, k, n, r) for m in (2048, 4096) for k in (32, 16)
              for n in (1024, 1536, 2048, 4096) for r in ('0.1', '0.126', '2.0')]
        rd = '1'
    else:
        fx = [(m, k, n, '0.1') for m in (2048, 4096) for k in (32, 16)
              for n in (512, 1024, 1536, 2048, 4096)]
        rd = '2'
    keys = done_keys()
    todo = [x for x in fx if (rd, str(x[0]), str(x[1]), str(x[2]), x[3], 'v2600c6c') not in keys]
    todo = todo[start:start + count]
    print('todo=%d of %d (mode=%s)' % (len(todo), len(fx), mode))
    with io.open(LOG, 'a', encoding='utf-8', newline='\n') as f:
        for (m, k, n, r) in todo:
            cmd = 'bash /workspace/run_9502/c6_pair.sh %d %d %d %s %s' % (m, k, n, r, rd)
            t0 = time.time()
            rc, out = call(cmd)
            lines = [l for l in out.split('\n') if l.startswith('RD')]
            for l in lines:
                f.write(l + '\n')
                print(l)
            f.write('-- pair m=%d K=%d n=%d r=%s rc=%d lines=%d wall=%.1fs\n' %
                    (m, k, n, r, rc, len(lines), time.time() - t0))
            f.flush()
            if rc != 0 or len(lines) != 2:
                print('PAIR FAIL m=%d K=%d n=%d r=%s rc=%d out=%s' %
                      (m, k, n, r, rc, out.strip()[-300:]))
    print('REMOTE DONE mode=%s start=%d count=%d' % (mode, start, count))


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
