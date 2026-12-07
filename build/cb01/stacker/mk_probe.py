# -*- coding: utf-8 -*-
"""Generate instrumented probe copies of v1410-stack2's kernel (build-only, never shipped).

Two probes:
  probe/p_merged.cpp  -- merged kernel + counters for the two mechanisms' gates
  probe/p_negctl.cpp  -- merged kernel with the qprefetch write-side index forced back to
                         `local` (negative control: `d*512+local` instead of `d*512+found`)

Counters (printed by probe.py as `STAT k=v`):
  QTRY/QACC   RadiusQueryCells calls (attempted / accepted the cells arm)
  QRANGE      sum of (qs1-qs0) over accepted calls  = queries the cells arm owns
  QMAXQ       max per-core query count
  QROWS       RadiusCellRows window calls;  QBIG = windows whose size > 512
  QGRP        RadiusCellGroup calls;        QGRPUB = those with ubQ true
  SUMNQ       sum of nq over all Group calls  (must equal QRANGE)
  QMAXSIZE    max celSize seen;  QMINNQ = min nq seen
  PREISSUE    usprep prefetch issued;  PREFIRE = first-iteration skip actually taken
"""
import sys
from pathlib import Path

SRC = Path("ops/radius/v1410-stack2/op_kernel/radius.cpp")
OUT = Path("build/cb01/stacker/probe")


def load():
    return SRC.read_bytes().decode("utf-8").replace("\r\n", "\n")


def insert_after(lines, marker, code, label):
    hits = [i for i, l in enumerate(lines) if marker in l]
    if len(hits) != 1:
        raise SystemExit("marker %r for %s hits %d lines (want 1)" % (marker, label, len(hits)))
    lines.insert(hits[0] + 1, code)
    return lines


def insert_before(lines, marker, code, label):
    hits = [i for i, l in enumerate(lines) if marker in l]
    if len(hits) != 1:
        raise SystemExit("marker %r for %s hits %d lines (want 1)" % (marker, label, len(hits)))
    lines.insert(hits[0], code)
    return lines


def instrument(text):
    lines = text.split("\n")
    # --- entry / acceptance / query-range of the cells arm ---
    insert_after(lines, "const int64_t slots=a.m*a.k;", "    QTRY += 1;", "QTRY")
    insert_before(lines, "[v735] \u683c\u6570\u6309 n \u81ea\u9002\u5e94",
                  "    QACC += 1; QRANGE += (qs1-qs0); if ((qs1-qs0) > QMAXQ) { QMAXQ = qs1-qs0; }",
                  "QACC")
    # --- usprep: prefetch issued / skip fired / issued *before* the table build ---
    insert_after(lines, "preNb = pLo;", "            PREISSUE += 1;", "PREISSUE")
    insert_after(lines, "if (pre) { preNb = -1; }", "            if (pre) { PREFIRE += 1; }", "PREFIRE")
    insert_after(lines, "const uint32_t st = (uint32_t)(DD * 4);",
                 "        if (PREISSUE > 0) { ORDOK += 1; }", "ORDOK")
    # --- qprefetch: write-side capacity gate + read-side gate ---
    insert_before(lines, "    return found;",
                  "    QROWS += 1; if (found > 512) { QBIG += 1; }", "QROWS")
    insert_after(lines, "const bool ubQ = (celSize <= 512);",
                 "    QGRP += 1; if (ubQ) { QGRPUB += 1; SUMNQ_UB += nq; } SUMNQ += nq;\n"
                 "    if (celSize > QMAXSIZE) { QMAXSIZE = celSize; }\n"
                 "    if (QMINNQ < 0 || nq < QMINNQ) { QMINNQ = nq; }", "QGRP")
    return "\n".join(lines)


GLOBALS = ("static long long QTRY=0, QACC=0, QRANGE=0, QMAXQ=0, QROWS=0, QBIG=0, "
           "QGRP=0, QGRPUB=0, SUMNQ=0, QMAXSIZE=0, QMINNQ=-1, PREISSUE=0, PREFIRE=0, ORDOK=0, SUMNQ_UB=0;")

PRINTER = r'''
#include <cstdio>
static struct QRep { ~QRep() {
  fprintf(stderr,
    "STAT QTRY=%lld QACC=%lld QRANGE=%lld QMAXQ=%lld QROWS=%lld QBIG=%lld "
    "QGRP=%lld QGRPUB=%lld SUMNQ=%lld QMAXSIZE=%lld QMINNQ=%lld SUMNQ_UB=%lld "
    "PREISSUE=%lld PREFIRE=%lld ORDOK=%lld\n",
    QTRY,QACC,QRANGE,QMAXQ,QROWS,QBIG,QGRP,QGRPUB,SUMNQ,QMAXSIZE,QMINNQ,SUMNQ_UB,
    PREISSUE,PREFIRE,ORDOK); } } g_qrep;
'''


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    src = load()

    merged = instrument(src)
    (OUT / "p_merged.cpp").write_bytes(merged.encode("utf-8"))
    print("p_merged.cpp   lines=%d" % merged.count("\n"))

    # negative control: write-side slot index back to `local` (guard follows it,
    # so u.ys is never written out of range -- a well-formed but semantically wrong impl).
    old_guard = "            if (found < 512) {"
    old_idx = ("                for (int d=0; d<DD; ++d) "
               "{ u.ys.SetValue(d*512+found, u.plane(d).GetValue(local)); }")
    new_guard = "            if (local < 512) {"
    new_idx = ("                for (int d=0; d<DD; ++d) "
               "{ u.ys.SetValue(d*512+local, u.plane(d).GetValue(local)); }")
    if src.count(old_guard) != 1 or src.count(old_idx) != 1:
        raise SystemExit("negctl anchors: guard %d, idx %d (want 1/1)"
                         % (src.count(old_guard), src.count(old_idx)))
    neg = src.replace(old_guard, new_guard).replace(old_idx, new_idx)
    neg = instrument(neg)
    (OUT / "p_negctl.cpp").write_bytes(neg.encode("utf-8"))
    print("p_negctl.cpp   lines=%d" % neg.count("\n"))
    (OUT / "_globals.inc").write_bytes(GLOBALS.encode("utf-8"))
    (OUT / "_printer.inc").write_bytes(PRINTER.encode("utf-8"))


if __name__ == "__main__":
    sys.exit(main())
