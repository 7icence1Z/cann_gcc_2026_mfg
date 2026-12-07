# -*- coding: utf-8 -*-
"""Create ops/radius/v970-tplkt from v870-slim-mech.

Unique variable: op_kernel/tiling_key_radius.h gets
    ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY)
inside the single ASCENDC_TPL_ARGS_SEL entry -- i.e. the kernel type is declared
through the channel that is *effective* under Tiling-template programming.
Nothing else changes (kernel .cpp byte-identical, host byte-identical).
"""
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(r"D:\cann_gcc_2026_mfg")
SRC = ROOT / "ops" / "radius" / "v870-slim-mech"
DST = ROOT / "ops" / "radius" / "v970-tplkt"

OLD = (
    "ASCENDC_TPL_SEL(\n"
    "    ASCENDC_TPL_ARGS_SEL(\n"
    "        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),\n"
    "    ),\n"
    ");"
)
NEW = (
    "ASCENDC_TPL_SEL(\n"
    "    ASCENDC_TPL_ARGS_SEL(\n"
    "        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),\n"
    "        ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),\n"
    "    ),\n"
    ");"
)


def md5(p: Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest().upper()


def main() -> int:
    if DST.exists():
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    hdr = DST / "op_kernel" / "tiling_key_radius.h"
    txt = hdr.read_bytes().decode("utf-8")
    assert "\r" not in txt, "header has CR"
    assert txt.count(OLD) == 1, "anchor not unique"
    txt = txt.replace(OLD, NEW)
    hdr.write_bytes(txt.encode("utf-8"))

    # ---- invariants ----
    for rel in ("op_kernel/radius.cpp", "op_host/radius.cpp", "op_kernel/radius_tiling.h"):
        a, b = SRC / rel, DST / rel
        assert md5(a) == md5(b), "changed unexpectedly: " + rel
    total = 0
    for p in sorted(DST.rglob("*")):
        if p.is_file():
            data = p.read_bytes()
            assert b"\r" not in data, "CR found in " + p.name
            total += len(data)
            print("%7d  %s  %s" % (len(data), md5(p), p.relative_to(DST)))
    print("TOTAL_BYTES %d" % total)
    print("HEADER:")
    sys.stdout.write(hdr.read_bytes().decode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
