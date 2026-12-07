#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""40-thread CSR gate for ops/radius/v2086-c3-roww  (T15-B 复盘用).

为什么另建这一道：
  * `_suite_vec.py` 对本血统**编不过**（实测 v2072 与 v2086 报同一批缺失符号
    `MrgSort/MrgSortSrcList`、`Cast<float,int32_t>`）⇒ 那道 29 用例门对本血统无覆盖力。
  * 仓里既有的 c3 门（`build/v2071_gate/gate_v2071_c3.py` → `_run_v2071.py`）**把臂写死了**：
    L220 `RadiusRunRange<2,true,false,false>`（USE_CSR=0）⇒ 它测的是 grid 臂，
    而判题机 c3 的 host 判定是 `csr_shaped=1 ⇒ USE_CSR=1`（host L64-105）。
  * 本门禁直接驱动 `RadiusGlobalCSR<2,true>`（c3 真实臂）与 `RadiusRunRange<2,true>`（oracle），
    40 线程真同步，逐字节对拍；并**追加 10 个判题口径的 c3 形状用例**
    （n=16384 / m=1500 / k=64 / fp16 / r 按 h=37 反解），覆盖 k ∈ {32,64,96,128}、
    n ∈ {4096,8192,16384,20480}、fp16/fp32、ignSame、与 D=3 邻档。

用法： python -X utf8 -B build/v2086_gate/gate_v2086_csr.py
"""
import importlib.util
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "build" / "v2086_gate"
OUT.mkdir(parents=True, exist_ok=True)
PKG = "v2086-c3-roww"
KER = ROOT / "ops" / "radius" / PKG / "op_kernel" / "radius.cpp"
OUTD = "os.path.join(ROOT, 'build', 'v2086_gate', '_out')"

_ANCHOR = "    ('kW-k25-nofit',         4096,  4096,  2, 25,  0.126, 0,  0,  0,  0, 0),  # staging 放不进 o0"
_NEW = _ANCHOR + "\n" + (
    "    # ================= [v2086] 判题 c3 真实形状（h=37.42 由 NHS/m 反解，k=64 见普查）=====\n"
    "    ('t15-c3-f16-k64',      16384,  1500,  2, 64,  0.054, 1,  0,  0,  0, 1),  # 判题 c3 本体\n"
    "    ('t15-c3-f16-k96',      16384,  1500,  2, 96,  0.054, 1,  0,  0,  0, 1),  # 永不填满\n"
    "    ('t15-c3-f16-k128',     16384,  1500,  2, 128, 0.054, 1,  0,  0,  0, 1),  # 行仅 29% 实\n"
    "    ('t15-c3-f16-k32',      16384,  1500,  2, 32,  0.054, 1,  0,  0,  0, 1),  # h>k ⇒ 会填满\n"
    "    ('t15-c3-f32-k64',      16384,  1500,  2, 64,  0.054, 0,  0,  0,  0, 1),  # 同形状 fp32\n"
    "    ('t15-c3-f16-k64-same', 16384,  1500,  2, 64,  0.054, 1,  0,  1,  0, 1),  # 同点集\n"
    "    ('t15-c3-f16-k64-ign',  16384,  1500,  2, 64,  0.054, 1,  1,  1,  0, 1),  # ignSame 罚项\n"
    "    ('t15-c3-n4096-f16',     4096,  1500,  2, 64,  0.107, 1,  0,  0,  0, 1),  # n 下界邻档\n"
    "    ('t15-c3-n20480-f16',   20480,  1024,  2, 64,  0.048, 1,  0,  0,  0, 1),  # n 上邻档 + m 下界\n"
    "    ('t15-c3-m4096-f16',     8192,  4096,  2, 64,  0.076, 1,  0,  0,  0, 1),  # 大 m（扇入摊薄侧）\n"
    "    ('t15-c3-d3-f16-k64',   16384,  1500,  3, 64,  0.070, 1,  0,  0,  0, 1),  # D=3 邻档\n"
)


def load_v2072():
    spec = importlib.util.spec_from_file_location(
        "g2072csr", str(ROOT / "build" / "v2072_gate" / "gate_v2072_csr.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main():
    m = load_v2072()
    m.PKG = PKG
    m.KER = KER
    m.OUT = OUT
    m.EXTRA_CASES = m.EXTRA_CASES + [(_ANCHOR, _NEW)]

    def load_v2071():
        spec = importlib.util.spec_from_file_location(
            "g2071csr", str(ROOT / "build" / "v2071_gate" / "gate_v2071_csr.py"))
        g = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(g)
        g.OUT = OUT
        g.PKG = PKG
        g.KER = KER
        g.OUTD = OUTD
        return g

    m.load_v2071 = load_v2071
    m.step_prefire = lambda: _prefire()
    rc = m.run_case_matrix()
    print("\n%s  (%s)" % ("GATE PASSED" if rc == 0 else "GATE FAILED rc=%d" % rc, PKG))
    return rc


def _prefire():
    print("================ [1/3] prefire check (%s) ================" % PKG, flush=True)
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", "build/_prefire_check.py",
                        "--parent=ops/radius/v2072-t11-combo", "ops/radius/%s" % PKG],
                       cwd=str(ROOT))
    if r.returncode != 0:
        raise SystemExit("prefire FAILED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
