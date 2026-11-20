"""回答 lead 的问题：casediff / hostsim 的 sim stub 会怎么对待 v202 新加的 `a.r`。

A 段（语义）：把 v202 的 CORE 抽出来，`RadiusCoreArgs a;` 之后**不写任何字段**，
   直接打印 `a.r` / `a.seg` / `a.r2` 的初值 —— 验证 NSDMI（默认成员初始化器）是否生效。
   （`a.r2` 没有 NSDMI ⇒ 是未初始化的不确定值，打印它只为说明"没写就是垃圾"。）

B 段（行为）：造一个 `r = 1e-30`、点全部重合（`same_points=True`）的用例，
   用 `radius_hostsim.py --io-case` 跑真 kernel，看它有没有输出命中。
   - 若输出全 `(-1,-1)` ⇒ stub 没写 `a.r`（= 0）⇒ 门控退化成 `r2 > 0` ⇒ **v202 的第三处修改在本地不可见**。
   - 若输出有命中 ⇒ stub 真的把 `r` 传进去了。
   对照：`tools/radius_ref.py` 的参考实现门控就是 `r > 0`（L321），所以它一定会输出命中。
"""
import importlib.util
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v202-faithful', 'op_kernel', 'radius.cpp')
WORK = os.path.join(ROOT, 'build', 'shapemeter', '_ar_stub')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


hs = load(HOSTSIM, 'radius_hostsim_mod')
ref = load(os.path.join(ROOT, 'tools', 'radius_ref.py'), 'radius_ref_mod')

os.makedirs(WORK, exist_ok=True)
core = hs.extract_core(KERNEL)
print('== A 段：`RadiusCoreArgs a;` 之后不写任何字段，看 NSDMI 初值')

probe_src = os.path.join(WORK, 'probe_ar.cpp')
probe_exe = os.path.join(WORK, 'probe_ar.exe')
with open(probe_src, 'w', encoding='utf-8', newline='\n') as fh:
    fh.write(hs.PRELUDE + core)
    fh.write('''
#include <cstdio>
int main() {
    RadiusCoreArgs a;          // ← 与 radius_hostsim.py:326 / casediff 的驱动写法**逐字相同**
    std::printf("a.r        = %g\\n", (double)a.r);
    std::printf("a.seg      = %d\\n", (int)a.seg);
    std::printf("a.r2       = %g   ← 没有 NSDMI，未初始化（每次可能不同）\\n", (double)a.r2);
    RadiusCoreArgs b{};
    std::printf("value-init b.r2 = %g   ← `RadiusCoreArgs b{}` 才会把 r2 清零\\n", (double)b.r2);
    return 0;
}
''')
p = subprocess.run(['g++', '-O0', '-std=c++17', '-w', '-o', probe_exe, probe_src],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    print('编译失败：\n' + (p.stderr or '')[:3000])
    raise SystemExit(1)
p = subprocess.run([probe_exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
print((p.stdout or '').rstrip())

print()
print('== B 段：r = 1e-30 + 全重合点，io 模式跑真 kernel')
case = ref.gen_case(seed=20201, n=8, m=8, d=2, bx=2, by=2, k=3, r=1e-30, same_points=True)
cp = os.path.join(WORK, 'case_rtiny.txt')
ref.dump_case(case, cp)
op = os.path.join(WORK, 'out_rtiny.txt')
env = dict(os.environ)
env.update({'RADIUS_SEG': '1', 'RADIUS_BXMODE': '1', 'RADIUS_POLICY': 'suffixlocal',
            'PYTHONIOENCODING': 'utf-8'})
p = subprocess.run([sys.executable, HOSTSIM, '--kernel', KERNEL, '--io-case', cp,
                    '--io-out', op, '--io-bn', '1'],
                   capture_output=True, text=True, encoding='utf-8', errors='replace',
                   env=env, cwd=ROOT)
if not os.path.exists(op):
    print('io 模式没产出，hostsim 输出：\n' + (p.stdout or '')[-2500:] + (p.stderr or '')[-2500:])
    raise SystemExit(1)

got = ref.load_out(op)
want_r_gt_0 = ref.golden(case, 'closed-attr-global-scan')     # 参考实现：门控 r > 0
import numpy as np
want_r2_gt_0 = np.full_like(want_r_gt_0, -1)                  # 门控 r2 > 0 ⇒ 全 (-1,-1)

print('  用例：n=%d m=%d bx=%d by=%d k=%d r=%g  same_points=True（每查询都有 d2==0 的重合点）'
      % (len(case.x), len(case.y), len(case.ptr_x) - 1, len(case.ptr_y) - 1, case.k, case.r))
print('  命中槽数（参考实现，门控 r>0）        = %d' % int((want_r_gt_0[0] != -1).sum()))
print('  v202 kernel 实际输出命中槽数          = %d' % int((got[0] != -1).sum()))
print('  kernel == 参考(r>0 门控) ? %s' % bool(np.array_equal(got, want_r_gt_0)))
print('  kernel == 全空(r2>0 门控) ? %s   ← True 即证明 stub 没写 a.r' % bool(np.array_equal(got, want_r2_gt_0)))
print()
print('  kernel 输出 o0 前 8 槽 = %s' % got[0][:8].tolist())
print('  kernel 输出 o1 前 8 槽 = %s' % got[1][:8].tolist())
print('  参考    o0 前 8 槽 = %s' % want_r_gt_0[0][:8].tolist())
print('  参考    o1 前 8 槽 = %s' % want_r_gt_0[1][:8].tolist())
