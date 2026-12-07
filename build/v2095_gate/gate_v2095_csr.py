# -*- coding: utf-8 -*-
# =====================================================================
# [v2095-combo-qbt-us4] CSR 34 例 × 40 线程门禁 —— **薄 wrapper**
#   只读复用 `build/v2091_gate/gate_v2091_csr.py`（它再只读复用 v2072 / v2071 / v2056 的 patch 链），
#   本文件只做三件事：
#     1. 被测包换成 `ops/radius/v2095-combo-qbt-us4`（`KER` 一起换）
#     2. 所有产物（`_run_matrix.py` / `_out/` / `_tu_prefix.*`）落 `build/v2095_gate/`，
#        `build/v2091_gate/`、`build/v2072_gate/`、`build/v2071_gate/` 一个字节不写
#     3. 判据一字不改：34 例 ASSERT 全保留（`A==B` 逐字节 / `ok=40` / `nqsum==m` / `unw=0` /
#        `viol=0` / `pfx=80` / `max_q==ceil(m/40)`），外加 v2091 的 `nb>=8` 真触发断言
#        （`nb8>0` 的 10 例 + 全部 hit 例 `nbmax<=16`）—— 后者正是 T2 这条变量的执行证据。
#
# 用法：python -X utf8 -B build/v2095_gate/gate_v2095_csr.py
# 退出码 0 = 全过。
# =====================================================================
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))

sys.path.insert(0, HERE)


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


G = _load(os.path.join(ROOT, 'build', 'v2091_gate', 'gate_v2091_csr.py'), 'g2091')
import pathlib
G.OUT = pathlib.Path(HERE)
G.OUT.mkdir(parents=True, exist_ok=True)
G.PKG = 'v2095-combo-qbt-us4'
G.KER = G.ROOT / 'ops' / 'radius' / G.PKG / 'op_kernel' / 'radius.cpp'

_orig_load_v2071 = G.load_v2071


def load_v2071():
    """同 v2091 的版本，只把 OUTD 指到 build/v2095_gate/_out。"""
    spec = importlib.util.spec_from_file_location(
        "g2071", str(G.ROOT / "build/v2071_gate/gate_v2071_csr.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.OUT = G.OUT
    m.PKG = G.PKG
    m.KER = G.KER
    m.OUTD = "os.path.join(ROOT, 'build', 'v2095_gate', '_out')"
    return m


G.load_v2071 = load_v2071

if __name__ == '__main__':
    print('[v2095 wrapper] PKG = %s' % G.PKG)
    print('[v2095 wrapper] KER = %s' % os.path.relpath(str(G.KER), ROOT))
    sys.exit(G.main())
