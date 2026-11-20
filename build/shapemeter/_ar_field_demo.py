"""任务④的正向演示：给 sim stub 加上"可选字段表"之后，`a.r` 到底有没有被填上。

三件事：
  A. 文本层：`radius_ref.STUB_FIELDS` + `casediff.inject_optional_fields()` 对两个 kernel 的效果
     —— v202 的结构体有 `float r;` ⇒ 注入 `a.r = c.r;`；v115 没有 ⇒ **驱动文本逐字节不变**（默认行为零改动）。
  B. 行为层（before）：照旧（不注入）编译 v202 的 IO 驱动，跑 `r = 1e-30` 的全重合点用例
     —— 预期全 `(-1,-1)`（`a.r == 0` ⇒ 门控退化成 `r2 > 0`，而 `r2 = 1e-60` 下溢成 0）。
  C. 行为层（after）：同一份 kernel、只把驱动换成注入版 ⇒ 预期 **等于参考实现**（门控 `r > 0`，有命中）。

B→C 的差别就是"stub 忘了填 `a.r`"这一件事造成的行为差，也就是本地 5 个工具此前**看不见** v202 第三处修改的原因。
"""
import importlib.util
import os
import subprocess
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORK = os.path.join(ROOT, 'build', 'shapemeter', '_ar_field')
K202 = os.path.join(ROOT, 'ops', 'radius', 'v202-faithful', 'op_kernel', 'radius.cpp')
K115 = os.path.join(ROOT, 'ops', 'radius', 'v115-suffixlocal', 'op_kernel', 'radius.cpp')


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


hs = load(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), 'hs_mod')
ref = load(os.path.join(ROOT, 'tools', 'radius_ref.py'), 'ref_mod')
cdmod = load(os.path.join(ROOT, 'build', 'shapemeter', 'casediff.py'), 'casediff_mod')


def subst(drv):
    return (drv.replace('__G_SEG__', '1')
               .replace('__G_POLICY__', '0')
               .replace('__G_CAPR__', '456')
               .replace('__SEG_ASSIGN__', 'a.seg = c.ign;'))


def build_io(core, drv, tag):
    os.makedirs(WORK, exist_ok=True)
    src = os.path.join(WORK, 'io_%s.cpp' % tag)
    exe = os.path.join(WORK, 'io_%s.exe' % tag)
    cut = drv.index('int main(')
    text = hs.PRELUDE + hs.HELPER + hs.HALF_REF + core + drv[:cut] + hs.IO_MAIN
    with open(src, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    p = subprocess.run(['g++', '-O1', '-std=c++17', '-w', '-DRADIUS_IOMODE', '-o', exe, src],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print('编译失败 %s:\n%s' % (tag, (p.stderr or '')[:3000]))
        raise SystemExit(1)
    return exe


print('== A 段：可选字段表对两个 kernel 的文本效果')
drv_raw = subst(hs.DRIVER)
rows = []
for tag, kernel in (('v202', K202), ('v115', K115)):
    core = hs.extract_core(kernel)
    drv, injected = cdmod.inject_optional_fields(core, drv_raw)
    rows.append((tag, drv, injected))
    print('  %-5s 结构体有 float r ? %-5s   注入：%s   驱动文本是否与原始相同：%s'
          % (tag, 'yes' if ref.re.search(ref.STUB_FIELDS[0][1], core) else 'no',
             '、'.join(injected) if injected else '无',
             '相同（零改动）' if drv == drv_raw else '已改'))
assert rows[1][1] == drv_raw, 'v115 的驱动被改了 ⇒ 默认行为不再等价'
print('  ⇒ 老 kernel 的驱动逐字节不变；新 kernel 自动补 `a.r = c.r;`')

print()
print('== B/C 段：r = 1e-30 + 全重合点，注入前 / 注入后（同一份 v202 kernel）')
case = ref.gen_case(seed=20201, n=8, m=8, d=2, bx=2, by=2, k=3, r=1e-30, same_points=True)
os.makedirs(WORK, exist_ok=True)
cp = os.path.join(WORK, 'case_rtiny.txt')
ref.dump_case(case, cp)
want = ref.golden(case, 'closed-attr-global-scan')          # 参考实现门控 r > 0
print('  用例：n=%d m=%d bx=%d by=%d k=%d r=%g same_points=True'
      % (len(case.x), len(case.y), len(case.ptr_x) - 1, len(case.ptr_y) - 1, case.k, case.r))
print('  参考实现（门控 r>0）命中槽数 = %d' % int((want[0] != -1).sum()))

for tag, drv in (('before', drv_raw), ('after', rows[0][1])):
    exe = build_io(hs.extract_core(K202), drv, tag)
    op = os.path.join(WORK, 'out_%s.txt' % tag)
    p = subprocess.run([exe, cp, op, '1'], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if not os.path.exists(op):
        print('  运行失败 %s: %s' % (tag, (p.stderr or '')[-800:]))
        raise SystemExit(1)
    got = ref.load_out(op)
    hits = int((got[0] != -1).sum())
    print('  [%-6s] 命中槽数 = %-3d  == 参考 ? %-5s  == 全空 ? %s'
          % (tag, hits, bool(np.array_equal(got, want)), bool(np.array_equal(got, np.full_like(want, -1)))))

ok = True
exe_b = build_io(hs.extract_core(K202), drv_raw, 'b2')
exe_a = build_io(hs.extract_core(K202), rows[0][1], 'a2')


def run(exe, tag):
    op = os.path.join(WORK, 'verdict_%s.txt' % tag)
    subprocess.run([exe, cp, op, '1'], capture_output=True, text=True, encoding='utf-8', errors='replace')
    return ref.load_out(op)


g_before, g_after = run(exe_b, 'b'), run(exe_a, 'a')
want_empty = np.full_like(want, -1)
ok = (rows[1][1] == drv_raw
      and bool(np.array_equal(g_before, want_empty))
      and bool(np.array_equal(g_after, want)))
print()
print('RESULT: %s' % ('PASS 注入前 = 全空（a.r 没填）、注入后 = 参考实现（a.r 填了）'
                     if ok else 'FAIL 见上'))
sys.exit(0 if ok else 1)
