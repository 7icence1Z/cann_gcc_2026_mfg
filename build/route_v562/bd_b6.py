# -*- coding: utf-8 -*-
"""补 `c1/c7` 的 `B=6`（和 `B=3`）档 —— `ubdeep` 的 `v581` 拟合要 {48,24,12,6} 这套格点。

同会话、同二进制（`v580-bdknob`）、三轮、交错，输出 `min`。
"""
import importlib.util
import re
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))

_spec = importlib.util.spec_from_file_location("ra", str(ROOT / "build" / "route_v552" / "run_ab.py"))
ra = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ra)

R = ra.R
D = R + "/route_bd"
DRV = R + "/a2/driver2w"
NPUSH = R + "/bin/npu.sh"
TK = "/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64"
I = R + "/variants/v580-bdknob/install"

# (cell, 夹具目录, m, K, n, D, bx, by, r, dtype, [B...])
CELLS = [
    ("c1", "c1_fp32", 75, 32, 1024, 3, 1, 1, "0.097699", "fp32", [3, 6]),
    ("c7", "c7_fp16", 75, 32, 1024, 3, 1, 1, "0.097699", "fp16", [3, 6]),
]
ROUNDS = 3

SWEEP = r"""#!/bin/bash
set +e
D=%(D)s
TK=%(TK)s
I=%(I)s
source %(NPUSH)s
REG=$D/b6.txt
: > $REG
npu_acquire vb6 || { echo "==NPU_TIMEOUT==" ; touch $D/b6.done ; exit 9 ; }
trap 'npu_release ; touch $D/b6.done' EXIT
npu_fp
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
BASE_LP=$LD_LIBRARY_PATH
run1() {   # run1 <tag> <m> <K> <n> <Dd> <r> <dir> <dtype> <rdim>
  echo "@@ tag=$1" >> $REG
  env RDIM=${9} OUTBIN=$D/y_$1.bin \
    LD_LIBRARY_PATH=$I/vendors/customize/op_api/lib:$TK:$BASE_LP \
    ASCEND_CUSTOM_OPP_PATH=$I/vendors/customize \
    %(DRV)s $2 $3 $4 $5 $6 20 $7 $8 > $D/tmp.txt 2>&1
  grep -E 'TIMING|RUN rc' $D/tmp.txt >> $REG
}
%(LINES)s
echo "===== end =====" >> $REG
"""


def main():
    lines = []
    for rnd in range(1, ROUNDS + 1):
        for cell, dirname, m, k, n, dd, bx, by, rr, dt, bs in CELLS:
            for b in bs:
                lines.append("run1 %s_r%d_B%d %d %d %d %d %s $D/fx/%s %s %d"
                             % (cell, rnd, b, m, k, n, dd, rr, dirname, dt, b))
    script = SWEEP % {"D": D, "TK": TK, "I": I, "NPUSH": NPUSH, "DRV": DRV,
                      "LINES": "\n".join(lines)}
    with ra.lock.held("b6"):
        ra.put_text(script, R + "/scripts/_b6.sh")
        print(ra.run("bash %s/scripts/_v552_detach.sh %s %s/scripts/_b6.sh %s/b6.log"
                     % (R, D, R, D), timeout=200).get("out", "")[-200:], flush=True)
        import _devlab
        for _ in range(60):
            time.sleep(5)
            r = _devlab.sh("ls %s/b6.done 2>/dev/null\n grep -c '^@@' %s/b6.txt 2>/dev/null" % (D, D))
            o = (r.get("out") or "").strip().splitlines()
            done = any("b6.done" in x for x in o)
            print("  %s | %s" % ("DONE" if done else "RUN",
                                 [x for x in o if x.isdigit()] or ["0"]), flush=True)
            if done:
                break
        n = _devlab.get(D + "/b6.txt", str(ROOT / "build" / "route_bd" / "b6.txt"))
        print("b6.txt %s B" % n, flush=True)

    txt = (ROOT / "build" / "route_bd" / "b6.txt").read_text(encoding="utf-8", errors="replace")
    evt, tag = {}, None
    for line in txt.splitlines():
        m = re.search(r"@@ tag=(\S+)", line)
        if m:
            tag = m.group(1)
            continue
        if "verify=FAIL" in line:
            print("  !! %s" % line.strip(), flush=True)
        m = re.search(r"TIMING n=\d+ kernel_us median=([\d.]+) min=([\d.]+)", line)
        if m and tag:
            evt.setdefault(tag, []).append((float(m.group(1)), float(m.group(2))))
            tag = None
    print("\n%-14s %8s %8s %s" % ("tag", "min µs", "med µs", "三轮 min"))
    for cell, *_rest in CELLS:
        for b in _rest[-1]:
            ws = []
            for r in range(1, ROUNDS + 1):
                ws += evt.get("%s_r%d_B%d" % (cell, r, b), [])
            if ws:
                print("%-14s %8.3f %8.3f   %s"
                      % ("%s_B%d" % (cell, b), min(x[1] for x in ws), min(x[0] for x in ws),
                         " ".join("%.2f" % x[1] for x in ws)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
