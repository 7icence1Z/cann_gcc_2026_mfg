# -*- coding: utf-8 -*-
"""本地把 v31/v32/v33 的新模板函数**真正实例化**并编译一遍。

为什么需要：hostsim 只抽 `[CORE-BEGIN]..[CORE-END]` 之间的代码。这三档的新函数虽然定义在 CORE 段内，
但调用点在 `Process()`（CORE 段外）⇒ 本地编译**不会实例化**它们，SDK 侧才发现模板错误就晚了。
做法：把这些函数的调用注入到 `RadiusRunRange` 开头（`if (a.seg)` 分支里，本地 seg 恒 false ⇒ 运行时不会执行），
再用 hostsim 编译同一个 kernel，只要能出汇总行就说明新函数**实例化通过、没有越界哨兵**。
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GRID = os.path.join(ROOT, 'build', 'grid')
HOSTSIM = os.path.join(GRID, 'hostsim.py')
INST = os.path.join(GRID, 'inst')

ANCHOR = """template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
"""
FUNC = {'v31': 'RadiusRunBatchDrivenV31', 'v32': 'RadiusRunCompact',
        'v33': 'RadiusRunBatchDrivenV33'}


def main():
    os.makedirs(INST, exist_ok=True)
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    rc = 0
    for v, fn in sorted(FUNC.items()):
        src = open(os.path.join(ROOT, 'ops', 'radius', v, 'op_kernel', 'radius.cpp'),
                   encoding='utf-8').read()
        assert src.count(ANCHOR) == 1, v
        injected = src.replace(ANCHOR, ANCHOR + """    // [inst-check] 只为实例化，本地 seg 恒 false，运行期不会进来
    if (a.seg) { %s<DD, FP16>(a); return; }
""" % fn, 1)
        p = os.path.join(INST, '%s_inst.cpp' % v)
        open(p, 'w', encoding='utf-8', newline='\n').write(injected)
        r = subprocess.run([sys.executable, HOSTSIM, '--all', '--kernel', p],
                           capture_output=True, text=True, encoding='utf-8',
                           errors='replace', env=env)
        raw = (r.stdout or '') + (r.stderr or '')
        open(os.path.join(GRID, 'logs', 'inst_%s.log' % v), 'w', encoding='utf-8',
             newline='\n').write(raw)
        ok = bool(re.search(r'(\d+) 用例, (\d+) 处不一致', raw))
        err = '' if ok else raw[-600:]
        print('%s 实例化 %s: %s %s' % (v, fn, 'OK' if ok else 'FAIL', err))
        rc |= 0 if ok else 1
    return rc


if __name__ == '__main__':
    sys.exit(main())
