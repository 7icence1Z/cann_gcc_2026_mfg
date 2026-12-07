# -*- coding: utf-8 -*-
import hashlib, io, os, re
ROOT = os.path.abspath('.')
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2104-combo-c3c6-csr')
NEW = os.path.join(ROOT, 'ops', 'radius', 'v2106-csr-runmerge-firstk')
F = ['op_kernel/radius.cpp', 'op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
print('=== 4 上传文件 base vs new ===')
for f in F:
    a = open(os.path.join(BASE, f), 'rb').read()
    b = open(os.path.join(NEW, f), 'rb').read()
    print('%-30s base %7dB %s | new %7dB %s | %s'
          % (f, len(a), hashlib.md5(a).hexdigest()[:12], len(b), hashlib.md5(b).hexdigest()[:12],
             'SAME' if a == b else 'DIFF'))
L = io.open(os.path.join(ROOT, 'build', 'v2106_gate', '_gate.log'), encoding='utf-16').read().split('\n')
tr = tc = n = 0
ratios = []
tail = 0
for ln in L:
    m = re.search(r'rm_runs=(\d+) rm_cells=(\d+) \(merge ([\d.]+)x\)\s+fk_q=(\d+) fk_done=(\d+) fk_tail=(\d+)', ln)
    if not m:
        continue
    r_, c_, mg = int(m.group(1)), int(m.group(2)), float(m.group(3))
    tail += int(m.group(6))
    if r_ == 0:
        continue
    tr += r_; tc += c_; n += 1; ratios.append(mg)
ratios.sort()
print('CSR 命中用例数 = %d ; 总 runs=%d 总 cells=%d ; 全体 merge=%.3fx ; 单例 min=%.2fx 中位=%.2fx max=%.2fx ; 尾段回退查询合计=%d'
      % (n, tr, tc, tc / tr, ratios[0], ratios[len(ratios) // 2], ratios[-1], tail))
