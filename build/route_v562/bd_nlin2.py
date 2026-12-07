# -*- coding: utf-8 -*-
"""**同一会话内**交错跑 `n=512` 与 `n=1024`（同二进制、同 B、同夹具族），
把「扫描项 ns/点」与「n→0 截距」量出来 —— 跨会话比 `min` 会被双峰尾巴骗（本轮已踩）。

12 次 driver（4 夹具 × 3 轮，交错），把会话级漂移摊到两档上。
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
LOCAL_FX = ROOT / "build" / "route_bd" / "fx"

# (tag, 夹具目录, m, K, n, D, bx, by, r, dtype, B)
RUNS = [
    ("c1n512", "c1n2k_fp32", 75, 32, 512, 3, 1, 1, "0.123093", "fp32", 48),
    ("c1n1k", "c1_fp32", 75, 32, 1024, 3, 1, 1, "0.097699", "fp32", 48),
    ("c2n512", "c2n2k_fp32", 20, 16, 512, 2, 2, 1, "0.049868", "fp32", 20),
    ("c2n1k", "c2_fp32", 20, 16, 1024, 2, 2, 1, "0.035262", "fp32", 20),
]
ROUNDS = 3

SWEEP = r"""#!/bin/bash
set +e
D=%(D)s
TK=%(TK)s
I=%(I)s
source %(NPUSH)s
REG=$D/nlin2.txt
: > $REG
npu_acquire vnlin2 || { echo "==NPU_TIMEOUT==" ; touch $D/nlin2.done ; exit 9 ; }
trap 'npu_release ; touch $D/nlin2.done' EXIT
npu_fp
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
BASE_LP=$LD_LIBRARY_PATH
run1() {   # run1 <tag> <m> <K> <n> <Dd> <r> <dir> <dtype> <rdim>
  echo "@@ tag=$1" >> $REG
  env RDIM=${9} OUTBIN=$D/x_$1.bin \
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
        for tag, dirname, m, k, n, dd, bx, by, rr, dt, b in RUNS:
            lines.append("run1 %s_r%d %d %d %d %d %s $D/fx/%s %s %d"
                         % (tag, rnd, m, k, n, dd, rr, dirname, dt, b))
    script = SWEEP % {"D": D, "TK": TK, "I": I, "NPUSH": NPUSH, "DRV": DRV,
                      "LINES": "\n".join(lines)}
    with ra.lock.held("nlin2"):
        ra.put_text(script, R + "/scripts/_nlin2.sh")
        print(ra.run("bash %s/scripts/_v552_detach.sh %s %s/scripts/_nlin2.sh %s/nlin2.log"
                     % (R, D, R, D), timeout=200).get("out", "")[-200:], flush=True)
        import _devlab
        for _ in range(60):
            time.sleep(5)
            r = _devlab.sh("ls %s/nlin2.done 2>/dev/null\n grep -c '^@@' %s/nlin2.txt 2>/dev/null" % (D, D))
            o = (r.get("out") or "").strip().splitlines()
            done = any("nlin2.done" in x for x in o)
            print("  %s | %s" % ("DONE" if done else "RUN",
                                 [x for x in o if x.isdigit()] or ["0"]), flush=True)
            if done:
                break
        n = _devlab.get(D + "/nlin2.txt", str(ROOT / "build" / "route_bd" / "nlin2.txt"))
        print("nlin2.txt %s B" % n, flush=True)

    txt = (ROOT / "build" / "route_bd" / "nlin2.txt").read_text(encoding="utf-8", errors="replace")
    evt, tag = {}, None
    for line in txt.splitlines():
        m = re.search(r"@@ tag=(\S+)", line)
        if m:
            tag = m.group(1)
            continue
        m = re.search(r"TIMING n=\d+ kernel_us median=([\d.]+) min=([\d.]+)", line)
        if m and tag:
            evt.setdefault(tag, []).append((float(m.group(1)), float(m.group(2))))
            tag = None
        if "verify=FAIL" in line:
            print("  !! %s" % line.strip(), flush=True)

    print("\n== 同会话交错：n=512 vs n=1024（同二进制 / 同 B）==")
    print("%-8s %6s %8s %8s %8s %9s %9s" % ("tag", "n", "min µs", "med µs", "三轮 min", "截距 µs", "ns/点"))
    for base, m, b in (("c1", 75, 48), ("c2", 20, 20)):
        vals = {}
        for n, tag0 in ((512, "512"), (1024, "1k")):
            tag = "%sn%s" % (base, tag0)
            ws = []
            for r in range(1, ROUNDS + 1):
                ws += evt.get("%s_r%d" % (tag, r), [])
            if not ws:
                print("%-8s 无读数" % tag)
                continue
            mn = min(x[1] for x in ws)
            md = min(x[0] for x in ws)
            vals[n] = mn
            print("%-8s %6d %8.3f %8.3f   %s" % (tag, n, mn, md,
                                                " ".join("%.2f" % x[1] for x in ws)))
        if len(vals) == 2:
            slope = (vals[1024] - vals[512]) / 512.0
            inter = vals[512] - slope * 512
            print("   ⇒ %s: 截距 %.3f µs，斜率 %.2f ns/点（m=%d B=%d ⇒ 每核 %d 条）"
                  % (base, inter, slope * 1000, m, b, -(-m // b)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
