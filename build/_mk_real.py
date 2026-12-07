# -*- coding: utf-8 -*-
"""判题真形状下的 v2382 机制验证：c4 (n=24025 m=7585 k=64) / c6 (n=5184 m=15232 k=17|31)。
复用 build/v2324_bn40.py 的全部插桩（QB batch/nbsum/nb8/gm/cast/qsum），只换 CASES。
用法：python -B build/real_shape_bn40.py <包名>
"""
import io, os, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))

SRC = io.open(os.path.join(ROOT, 'build', 'v2324_bn40.py'), encoding='utf-8').read()
# 只替换 CASES 段，其余（插桩/编译/对比逻辑）逐字复用
old_cases = SRC[SRC.index('CASES = ['):SRC.index('\n\n\ndef main():')]
new_cases = '''CASES = [
    # 判题 c4 真形状：m=7585（v2337 m 表），n=24025（v2372）
    ('c4-n24025-m7585-k64-f32',        24025,  7585, 2, 64, 6.0, 'f32', 0, False),
    ('c4-n24025-m7585-k64-f32-ign',    24025,  7585, 2, 64, 6.0, 'f32', 1, True),
    # 判题 c6 候选形状：m=15232，n 两档（k=17 奇数档 / k=31）
    ('c6-n5184-m15232-k17-f32',         5184, 15232, 2, 17, 6.0, 'f32', 0, False),
    ('c6-n4096-m15232-k31-f32',         4096, 15232, 2, 31, 6.0, 'f32', 0, False),
]'''
SRC = SRC.replace(old_cases, new_cases)
SRC = SRC.replace("[v2324_bn40]", "[real_shape_bn40]")
SRC = SRC.replace("sys.argv[1] if len(sys.argv) > 1 else 'v2324-csr-qbatch'",
                  "sys.argv[1] if len(sys.argv) > 1 else 'v2335-us4-fma'")
io.open(os.path.join(ROOT, 'build', 'real_shape_bn40.py'), 'w', encoding='utf-8', newline='\n').write(SRC)
print('written build/real_shape_bn40.py  %d B' % len(SRC))
exec(compile(SRC, 'real_shape_bn40.py', 'exec'), {'__name__': '__main__', '__file__': os.path.join(ROOT, 'build', 'real_shape_bn40.py')})
