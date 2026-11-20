# -*- coding: utf-8 -*-
"""[v224] 私有 hostsim 包装器：把 BUILD 目录改到 RADIUS_PRIVATE_BUILD。

目的：`tools/radius_hostsim.py` 把 BUILD 硬编码成 `<repo>/build`，于是 `radius_io.exe`
是**全仓共享**的一个文件；多个 agent 并发跑包时会互相覆盖（AGENTS.md §8.3 的"串味"）。
这里不改 tools/，只在 import 之后把模块级 BUILD 换成私有目录，再调它的 main()。
"""
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRIV = os.environ['RADIUS_PRIVATE_BUILD']

spec = importlib.util.spec_from_file_location(
    'radius_hostsim', os.path.join(ROOT, 'tools', 'radius_hostsim.py'))
hs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hs)
hs.BUILD = PRIV
os.makedirs(PRIV, exist_ok=True)
sys.exit(hs.main())
