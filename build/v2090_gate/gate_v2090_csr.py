#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""34-case 40-thread CSR gate for ops/radius/v2090-f3-s24-scalar.

Verifies, inside `RadiusGlobalCSR`:
  * F3  Stage-2/4 格号 `cid` 向量合成 + 一次 CAST_TRUNC（4 处）
  * F4  Stage-6 主循环：逐行 `u.dd` 标量读整批提出向量写循环
  * K1  删除 `PipeBarrier<PIPE_ALL>` + `syncAll()  // #1b`
  * K2  Stage-5 非光环装池：按 `(y0,z0)` 行 run 合并连续 DMA
against the **same file's** 出厂标量链 (A column = golden) across all 34 40-thread cases.

Reuses the frozen `build/v2072_gate/gate_v2072_csr.py` as a module (read-only), only
overriding OUT / PKG / KER / OUTD and the `--parent` of the prefire step.

Usage: python -X utf8 -B build/v2090_gate/gate_v2090_csr.py
"""
import importlib.util
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "build" / "v2090_gate"
OUT.mkdir(parents=True, exist_ok=True)
PKG = "v2090-f3-s24-scalar"
KER = ROOT / "ops" / "radius" / PKG / "op_kernel" / "radius.cpp"
PARENT = "v2072-t11-combo"


def load_v2072():
    spec = importlib.util.spec_from_file_location(
        "g2072", str(ROOT / "build/v2072_gate/gate_v2072_csr.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.OUT = OUT
    m.PKG = PKG
    m.KER = KER
    m.PARENT = PARENT
    orig_load = m.load_v2071

    def patched_load():
        g = orig_load()
        g.OUT = OUT
        g.PKG = PKG
        g.KER = KER
        g.OUTD = "os.path.join(ROOT, 'build', 'v2090_gate', '_csr_out')"
        return g

    m.load_v2071 = patched_load

    # ---- step_prefire: v2072 的版本硬编码 --parent=ops/radius/v2071-c6-c3-base ----
    def step_prefire():
        print("\n================ [1/3] prefire check (%s <- parent %s) ================"
              % (PKG, PARENT), flush=True)
        r = subprocess.run([sys.executable, "-X", "utf8", "-B", "build/_prefire_check.py",
                            "ops/radius/%s" % PKG, "--parent=ops/radius/%s" % PARENT],
                           cwd=str(ROOT))
        if r.returncode != 0:
            raise SystemExit("prefire check FAILED (rc=%d)" % r.returncode)
        return 0

    m.step_prefire = step_prefire
    return m


def main():
    m = load_v2072()
    return m.main()


if __name__ == "__main__":
    sys.exit(main())
