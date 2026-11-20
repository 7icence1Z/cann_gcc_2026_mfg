# -*- coding: utf-8 -*-
"""私有 IO 驱动包装：复用 tools/radius_hostsim.py 的 --io-case 通路，但把
BUILD 目录换成私有路径（build/_v221_io/<tag>），避开并发 agent 共享的
build/radius_io.exe（纪律 8.3：共享"固定临时文件名"会静默串味）。

用法（每次一个子进程，避免 hostsim 的 DRIVER 模板被二次替换）：
    python build/_v221_io.py <kernel.cpp> <builddir> <case.txt> <out.txt> [bn]
"""
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    if len(sys.argv) < 5:
        print(__doc__)
        return 2
    kernel, builddir, case, out = (os.path.abspath(x) for x in sys.argv[1:5])
    bn = sys.argv[5] if len(sys.argv) > 5 else '1'
    os.makedirs(builddir, exist_ok=True)
    spec = importlib.util.spec_from_file_location(
        'radius_hostsim_priv', os.path.join(ROOT, 'tools', 'radius_hostsim.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.BUILD = builddir          # 私有编译/可执行目录
    mod.KERNEL = kernel
    sys.modules['radius_hostsim_priv'] = mod
    sys.argv = [os.path.join(ROOT, 'tools', 'radius_hostsim.py'),
                '--kernel', kernel, '--io-case', case, '--io-out', out,
                '--io-bn', bn, '--keep']
    return mod.main()


if __name__ == '__main__':
    sys.exit(main())
