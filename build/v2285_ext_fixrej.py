# -*- coding: utf-8 -*-
"""修正 v2285_ext_b40.py 里 `-rej` 分支的生效顺序（原来被判据行覆盖）。"""
import io

P = r'D:\cann_gcc_2026_mfg\build\v2285_ext_b40.py'
t = io.open(P, encoding='utf-8').read()
old = """        if name.endswith('-rej'):   # 容量闸合法拒绝：0 核进 CSR 臂，golden 由回落路径给出
            good = bool(ok) and nc == 0
        # 行直写臂（kDir=40）才要求 RowScal 一次都不跑；对照组（kDir=0）本来就走标量写，RS>0 合法
        rs_ok = (rsx == 0) if want == 40 else True
        good = bool(ok) and nc == 40 and nk == want and allstb0 and sumnq == m and s6 == 0 and gw == 0 and rs_ok"""
new = """        if name.endswith('-rej'):
            # 形状门外：0 核进 CSR 臂是**预期**（准入门 L4217-4224），golden 由回落路径给出
            good = bool(ok) and nc == 0
        else:
            # 行直写臂（kDir=40）才要求 RowScal 一次都不跑；对照组（kDir=0）本来就走标量写，RS>0 合法
            rs_ok = (rsx == 0) if want == 40 else True
            good = (bool(ok) and nc == 40 and nk == want and allstb0 and sumnq == m
                    and s6 == 0 and gw == 0 and rs_ok)"""
print('hit =', t.count(old))
assert t.count(old) == 1
t = t.replace(old, new)
out = t.encode('utf-8')
assert b'\r\n' not in out
open(P, 'wb').write(out)
print('RESULT: OK')
