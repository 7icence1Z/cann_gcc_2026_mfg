#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""34-case 40-thread CSR gate for ops/radius/v2078-t13-combo."""
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "build" / "v2078_gate"
OUT.mkdir(parents=True, exist_ok=True)
PKG = "v2078-t13-combo"
KER = ROOT / "ops" / "radius" / PKG / "op_kernel" / "radius.cpp"


def main():
    spec = importlib.util.spec_from_file_location(
        "g2072", str(ROOT / "build/v2072_gate/gate_v2072_csr.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.OUT = OUT
    m.PKG = PKG
    m.KER = KER
    orig_load = m.load_v2071

    def patched_load():
        g = orig_load()
        g.OUT = OUT
        g.PKG = PKG
        g.KER = KER
        g.OUTD = "os.path.join(ROOT, 'build', 'v2078_gate', '_out')"
        return g

    m.load_v2071 = patched_load
    m.main()


if __name__ == "__main__":
    main()
