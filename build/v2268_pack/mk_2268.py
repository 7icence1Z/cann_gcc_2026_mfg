# -*- coding: utf-8 -*-
"""生成 v2268 的两个取证脚本（都不改冻结区）：
  ab_2268.py    = build/v2267_soa/ab_2267.py 换目标包名（基线仍是 v2265）
  route_2268.py = 复用 build/v2266_probe/route_probe.py 的插桩与用例，把「本包」换成 v2268
"""
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.join(ROOT, 'build', 'v2268_pack')

# ---------- ① ab_2268.py ----------
src = io.open(os.path.join(ROOT, 'build', 'v2267_soa', 'ab_2267.py'), encoding='utf-8', newline='').read()
t = src.replace('v2267-c4-soa', 'v2268-c2rev-c4soa').replace('v2267', 'v2268').replace('V2267', 'V2268')
t = t.replace("'v2268_soa'", "'v2268_pack'")
assert "run_all('v2268-c2rev-c4soa'" in t and 'v2267' not in t.lower(), t.lower().count('v2267')
assert 'v2268_pack' in t
io.open(os.path.join(HERE, 'ab_2268.py'), 'w', encoding='utf-8', newline='\n').write(t)
print('ab_2268.py  %d B' % len(t.encode('utf-8')))

# ---------- ② route_2268.py ----------
ROUTE = r'''# -*- coding: utf-8 -*-
"""v2268-c2rev-c4soa 的路由/语义取证：直接复用 `build/v2266_probe/route_probe.py` 的全部插桩。

判据（lead 指定）：
  * `c2thin` 行：`thin_rej == thin_ent`（每一个进薄核的形状都在入口闸被拒 ⇒ `segA` 确已关掉）、
                 `runseg == bn`（每核一次进 `RadiusRunSegVec`）、golden OK；
  * 对照行 v2265：`thin_ok > 0 ∧ runseg == 0`（segA 原式把 c2 吃进薄机身）；
  * 两版输出**逐字节相同**（segA 只改路由，不改语义）。
"""
import importlib.util
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
_spec = importlib.util.spec_from_file_location(
    'route_probe_2266', os.path.join(ROOT, 'build', 'v2266_probe', 'route_probe.py'))
rp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rp)

TARGET = 'v2268-c2rev-c4soa'
CTRL = 'v2265-c5-postS-ign'


def main():
    path = os.path.join(ROOT, 'build', 'v2268_pack', '_route_2268.txt')
    out = io.open(path, 'w', encoding='utf-8', newline='\n')
    out.write('=' * 104 + '\n')
    out.write('[v2268 = v2266 ∘ v2267] 驱动已显式实例化 `RadiusRunRange<DD, FP16, **true**>`（= 真机 µs 四格）\n')
    out.write('  计数器：thin_ent / thin_rej（入口闸拒）/ thin_ok（薄机身真跑）/ runseg（RadiusRunSegVec）\n')
    out.write('=' * 104 + '\n')
    a, b, cdt = {}, {}, [0.0]
    try:
        out.write('---- 对照：%s（segA 原式）----\n' % CTRL)
        rp.one_pkg(CTRL, out, a, cdt)
        out.write('---- 本包：%s（segA = false + v2267 的 c4 SoA）----\n' % TARGET)
        rp.one_pkg(TARGET, out, b, cdt)
        out.write('-' * 104 + '\n')
        same = diff = 0
        for k in a:
            if a[k] is None or b.get(k) is None:
                out.write('  %-22s b%-2d  X 缺输出\n' % (k[0], k[1]))
                diff += 1
            elif a[k] == b[k]:
                same += 1
            else:
                out.write('  %-22s b%-2d  X 两版输出不同\n' % (k[0], k[1]))
                diff += 1
        out.write('两版输出逐字节比对: 相同 %d / 不同 %d（共 %d 组）\n' % (same, diff, len(a)))
        out.write('总编译 %.2f s\n' % cdt[0])
    finally:
        out.close()
    sys.stdout.write(io.open(path, encoding='utf-8').read())


if __name__ == '__main__':
    main()
'''
io.open(os.path.join(HERE, 'route_2268.py'), 'w', encoding='utf-8', newline='\n').write(ROUTE)
print('route_2268.py  %d B' % len(ROUTE.encode('utf-8')))
