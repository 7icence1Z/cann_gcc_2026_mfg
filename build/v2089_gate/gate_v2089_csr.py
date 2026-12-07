#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""34-case 40-thread CSR gate for ops/radius/v2089-t17-combo.

Verifies K1 (SyncAll #1b removal) + K2 (row-run contiguous DMA pool assembly)
in RadiusGlobalCSR against parent v2072-t11-combo across all 34 40-thread cases.
"""
import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "build" / "v2089_gate"
OUT.mkdir(parents=True, exist_ok=True)
PKG = "v2089-t17-combo"
KER = ROOT / "ops" / "radius" / PKG / "op_kernel" / "radius.cpp"
PARENT = "v2072-t11-combo"


def main():
    spec = importlib.util.spec_from_file_location(
        "g2072", str(ROOT / "build/v2072_gate/gate_v2072_csr.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.OUT = OUT
    m.PKG = PKG
    m.KER = KER
    m.PARENT = PARENT
    # Redirect load_v2071 to use v2089-t17-combo
    orig_load = m.load_v2071

    def patched_load():
        g = orig_load()
        g.OUT = OUT
        g.PKG = PKG
        g.KER = KER
        g.OUTD = "os.path.join(ROOT, 'build', 'v2089_gate', '_csr_out')"
        return g

    m.load_v2071 = patched_load
    return m.main()


if __name__ == "__main__":
    sys.exit(main())
