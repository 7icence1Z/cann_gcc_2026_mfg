# -*- coding: utf-8 -*-
"""[v2037] 给 `build/_suite_vec.py` 补上**排序族 shim**，然后跑它的 29 个语义用例。

为什么需要：`build/research/2dtile/shim2dt.h` 里**没有** `Sort32 / MrgSort / Cast(float<-int32)`
（AGENTS「仪器现状」明写"无排序模型"）⇒ 任何含 `RadiusSortPool` 的包在 B 列都**编译不过**。
实测这不是本包的问题：基线 `v2032b-csr-sortpool-fix`（判题机 8/8 Pass、现行纪录）
在本机同样 `编译失败: ..._B`。⇒ 本脚本把 v1932 那版**真机跑过**的排序桩（升到 6 参 `MrgSort`）
并进 shim，让 29 个用例真的能跑起来。

注意：`_suite_vec.py` 最后一行是**无条件** `sys.exit(main())`（不是 `if __name__`）⇒ 不能 import，
必须读源码、砍掉那一行、再 exec 进新模块。

用法：python -X utf8 -B build/v2037_c3/suite_stub.py v2037-c3-fast
"""
import importlib.util
import io
import os
import sys
import types

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _load_head(name, path, drop=('sys.exit(main())',)):
    src = io.open(path, encoding='utf-8', newline='').read()
    for d in drop:
        assert d in src, (path, d)
        src = src.replace(d, 'pass  # [suite_stub] 由调用方执行 main()')
    mod = types.ModuleType(name)
    mod.__file__ = path
    sys.modules[name] = mod
    exec(compile(src, path, 'exec'), mod.__dict__)
    return mod


def main():
    pkg = sys.argv[1] if len(sys.argv) > 1 else 'v2037-c3-fast'
    tv = _load('tv2037', os.path.join(HERE, 'test_v2037.py'))
    tc = tv.load_base()                       # 拿到**升级成 6 参**的 SORT_STUB
    suite = _load_head('suite_vec', os.path.join(ROOT, 'build', '_suite_vec.py'))
    shim = io.open(suite.ab.SHIM, encoding='utf-8', newline='').read()
    merged = os.path.join(HERE, '_shim_sort.h')
    with io.open(merged, 'w', encoding='utf-8', newline='\n') as f:
        f.write(shim + '\n' + tc.SORT_STUB)
    suite.ab.SHIM = merged                     # compose() 在调用时才读 ab.SHIM ⇒ 生效
    suite.PKG = pkg
    suite.KERNEL = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    assert os.path.isfile(suite.KERNEL), suite.KERNEL
    print('  [stub] 排序族已并进 shim（6 参 MrgSort） ⇒ %s (%d B)'
          % (merged, os.path.getsize(merged)))
    return suite.main()


if __name__ == '__main__':
    sys.exit(main())
