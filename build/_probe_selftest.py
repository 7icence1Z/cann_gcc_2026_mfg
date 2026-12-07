# -*- coding: utf-8 -*-
"""门禁自检：往 v2335 的 µs 路径注入一个已知语义 bug，看 nqbug_probe 能不能抓到。

## 为什么必须做这件事

规则（本项目血的教训）：**一个抓不到 bug 的门禁比没有门禁更糟。**
`v2356` 那一发浪费掉，根因就是 `run_suite.py` 只编译 `extract_core` 的输出、
且 `drv.cpp` 用 `SMALL_US=false` 默认 ⇒ **`RadiusSmallDirect` 一次都没被实例化** ⇒
一个语义坏掉的包可以 34/34 PASS 出门。

`build/nqbug_probe.py` 号称补上了这个洞。**在被焊进发炮流程之前，必须先证明它区分得开。**

## 注入的 bug

`ops/radius/v2335-us4-fma/op_kernel/radius.cpp` L2665：

```cpp
CompareScalar(mk8, d2, a.r2, CMPMODE::LE, (uint32_t)tl);
```

改成 `a.r2 * 0.5f` ⇒ 半径减半 ⇒ 命中集变小 ⇒ 任何正确对拍都必须报差异。
**这是纯语义 bug，不改任何控制流，不越界、不崩**，所以"抓不到"只可能是门禁覆盖不到。

## 结果解释

- `nqbug_probe` 报出差异 ⇒ **它能区分，可以焊进 fire_pkg.py 当阻塞步**。
- `nqbug_probe` 全绿 ⇒ **它对该路径仍是零覆盖**，不许焊，只能当辅助。
"""
import io
import os
import shutil
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
TMPNAME = 'v998-probe-selftest'
TMP = os.path.join(ROOT, 'ops', 'radius', TMPNAME)

OLD = 'CompareScalar(mk8, d2, a.r2, CMPMODE::LE, (uint32_t)tl);'
NEW = 'CompareScalar(mk8, d2, a.r2 * 0.5f, CMPMODE::LE, (uint32_t)tl);'


def run(pkg, extra):
    env = dict(os.environ)
    env['PYTHONUTF8'] = '1'
    env['PYTHONIOENCODING'] = 'utf-8'
    p = subprocess.run([sys.executable, '-X', 'utf8', '-B',
                        os.path.join(ROOT, 'build', 'nqbug_probe.py'), pkg] + extra,
                       cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env=env)
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def main():
    if os.path.isdir(TMP):
        shutil.rmtree(TMP)
    shutil.copytree(SRC, TMP)
    try:
        hp = os.path.join(TMP, 'op_kernel', 'radius.cpp')
        t = io.open(hp, encoding='utf-8', newline='').read()
        if t.count(OLD) != 1:
            sys.exit('锚点命中 %d 次（期望 1），拒绝注入' % t.count(OLD))
        io.open(hp, 'w', encoding='utf-8', newline='\n').write(t.replace(OLD, NEW))
        print('[inject] L2665  a.r2 -> a.r2 * 0.5f')

        rc, out = run(TMPNAME, ['--full'])
        tail = [l for l in out.split('\n') if l.strip()][-16:]
        print('\n'.join(tail))
        bad = ('RESULT: 全绿' in out) or (rc == 0 and 'FAIL' not in out)
        print('')
        print('=' * 100)
        if bad:
            print('[VERDICT] ❌ 门禁抓不到这个 bug —— 不许焊进 fire_pkg.py')
            print('          （退出码 %d；判据：出现 "RESULT: 全绿" 或整体无 FAIL）' % rc)
        else:
            print('[VERDICT] ✅ 门禁抓到了这个 bug（退出码 %d）—— 可以焊进 fire_pkg.py 当阻塞步' % rc)
        print('=' * 100)
        return 0 if bad else 1
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
        print('[cleanup] 已删除 %s' % TMPNAME)


if __name__ == '__main__':
    sys.exit(main())
