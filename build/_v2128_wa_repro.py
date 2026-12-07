# -*- coding: utf-8 -*-
"""build/_v2128_wa_repro.py —— 定位 v2128 判题 c2 `Wrong Answer` 的根因（只读，不提交）。

假设：`v2123` 的 `multiB` 薄路径把 x 的**整张点表**（`nvu = n`）按环序 `[rb,n) ++ [0,rb)` 扫完，
即允许**跨 batch 配对**；而题面 §04 L310 明令「禁止跨 batch 配对」、L254 的剔除/配对口径也是
按同一 x 批。`build/v2123_v2124_verify.py` 里的 "golden" 把同一个环序两段扫描**照抄**了一遍
（L155–172：`pass 0 = [xb0, n)`、`pass 1 = [0, xb0)`），所以它与内核同错 ⇒ 本地 29/29 全绿也发现不了。

做法：把该 golden 改成**题面口径**（只扫本批 `[px[xbi], px[xbi+1])`），其余不动，重跑同一批用例。
预期：`bx > 1` 的用例开始 FAIL（跨批多出的命中挤掉本批尾部），`bx == 1`（c8 档）仍 PASS。
"""
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build'))

import importlib.util


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


v23 = _load('_v23r', 'build/v2123_v2124_verify.py')
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2128-t33-c2segrot-csr2'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(ROOT, 'build', 'v2128_wa_repro_out', PKG)
os.makedirs(OUTD, exist_ok=True)

drv = v23.DRV_US4
o1 = "        const int64_t xb0 = seg ? px[(size_t)xbi] : 0;"
o2 = "                const int64_t jhi = (pass == 0) ? n : xb0;"
if drv.count(o1) != 1 or drv.count(o2) != 1:
    raise SystemExit('anchor miss: %d / %d' % (drv.count(o1), drv.count(o2)))
drv = drv.replace(o1, o1 + "\n        const int64_t xb1 = seg ? px[(size_t)xbi + 1] : n;")
drv = drv.replace(o2, "                const int64_t jhi = (pass == 0) ? xb1 : 0;")
# 说明：pass1 变成空区间（jlo=0, jhi=0），即只扫本批；seg=false 时 xb1=n，与原来等价。

exe = v23.compile_tu('us4_spec_golden', True, drv, KERNEL, OUTD)
print('\n--- 用「题面口径」golden（只扫本 x 批）重跑 us4 29 例 ---')
r = __import__('subprocess').run([exe], cwd=OUTD, capture_output=True)
txt = (r.stdout + r.stderr).decode('utf-8', 'replace')
print(txt)
lines = [l for l in txt.split('\n') if l.startswith('US4 ')]
bad = [l for l in lines if 'FAIL' in l]
print('=' * 78)
print('题面口径 golden：%d 例中 %d 例不一致' % (len(lines), len(bad)))
for l in bad:
    print('  ' + l)
