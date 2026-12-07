# -*- coding: utf-8 -*-
"""「一条查询的固定段」：**同一个二进制**在两个 `n` 上测同一形状，用斜率/截距把
`每查询固定段` 与 `扫描项（ns/点）` 分开 —— 不借别的包的读数。

6 次 driver（约 40 s 机器时间）：
  * c1 (m=75 K=32 D=3 fp32) @ B=48：n = 1024（复用 `curve.csv`）/ 2048（新跑）
  * c2 (m=20 K=16 D=2 bx=2 fp32) @ B=20：n = 1024（复用）/ 2048（新跑）

     slope = (W(2048) − W(1024)) / 1024        [µs/点，全核并行口径]
     fixed = c2(1024) − slope * 1024           [µs/查询]，c2 取 `curve.csv` 的拟合值
"""
import csv
import importlib.util
import re
import subprocess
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
LOCAL_FX = ROOT / "build" / "route_bd" / "fx"
I = R + "/variants/v580-bdknob/install"

# (cell, m, K, n, D, bx, by, dtype, B, 夹具目录名)
NEW = [("c1", 75, 32, 512, 3, 1, 1, "fp32", 48, "c1n2k_fp32"),
       ("c2", 20, 16, 512, 2, 2, 1, "fp32", 20, "c2n2k_fp32")]
ROUNDS = 3

SWEEP = r"""#!/bin/bash
set +e
D=%(D)s
TK=%(TK)s
I=%(I)s
source %(NPUSH)s
REG=$D/nlin.txt
: > $REG
npu_acquire vnlin || { echo "==NPU_TIMEOUT==" ; touch $D/nlin.done ; exit 9 ; }
trap 'npu_release ; touch $D/nlin.done' EXIT
npu_fp
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
BASE_LP=$LD_LIBRARY_PATH
run1() {   # run1 <tag> <m> <K> <n> <Dd> <r> <dir> <dtype> <rdim>
  echo "@@ tag=$1" >> $REG
  env RDIM=${9} OUTBIN=$D/n_$1.bin \
    LD_LIBRARY_PATH=$I/vendors/customize/op_api/lib:$TK:$BASE_LP \
    ASCEND_CUSTOM_OPP_PATH=$I/vendors/customize \
    %(DRV)s $2 $3 $4 $5 $6 20 $7 $8 > $D/tmp.txt 2>&1
  grep -E 'TIMING|RUN rc' $D/tmp.txt >> $REG
}
%(LINES)s
echo "===== end =====" >> $REG
"""


def gen_new():
    rv = {}
    for cell, m, k, n, dd, bx, by, dt, _b, nm in NEW:
        out = LOCAL_FX / nm
        if not (out / "ref.bin").exists() or not (out / "meta.txt").exists():
            subprocess.run([sys.executable, "-X", "utf8", "-B",
                            str(ROOT / "build" / "_v549ab" / "gen_fx2.py"),
                            str(out), str(m), str(k), str(n), str(dd), str(bx), str(by), dt],
                           check=True, capture_output=True)
        meta = (out / "meta.txt").read_text(encoding="utf-8").split()
        rv[nm] = meta[6]
    return rv


def push():
    spec = importlib.util.spec_from_file_location("bp", str(ROOT / "build" / "route_v562" / "bd_push2.py"))
    bp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bp)
    return bp.main(["-"] + [nm for *_x, nm in NEW])


def parse(txt):
    out, tag = {}, None
    for line in txt.splitlines():
        m = re.search(r"@@ tag=(\S+)", line)
        if m:
            tag = m.group(1)
            continue
        m = re.search(r"TIMING n=\d+ kernel_us median=([\d.]+) min=([\d.]+)", line)
        if m and tag:
            out.setdefault(tag, []).append((float(m.group(1)), float(m.group(2))))
            tag = None
    return out


def main():
    rv = gen_new()
    print("r:", rv, flush=True)
    if push() != 0:
        print("push FAIL", flush=True)
        return 1
    lines = []
    for rnd in range(1, ROUNDS + 1):
        for cell, m, k, n, dd, bx, by, dt, b, nm in NEW:
            lines.append("run1 %s_r%d %d %d %d %d %s $D/fx/%s %s %d"
                         % (cell, rnd, m, k, n, dd, rv[nm], nm, dt, b))
    script = SWEEP % {"D": D, "TK": TK, "I": I, "NPUSH": NPUSH, "DRV": DRV,
                      "LINES": "\n".join(lines)}
    with ra.lock.held("nlin"):
        ra.put_text(script, R + "/scripts/_nlin.sh")
        print(ra.run("bash %s/scripts/_v552_detach.sh %s %s/scripts/_nlin.sh %s/nlin.log"
                     % (R, D, R, D), timeout=200).get("out", "")[-300:], flush=True)
        import _devlab
        for _ in range(60):
            time.sleep(5)
            r = _devlab.sh("ls %s/nlin.done 2>/dev/null\n grep -c '^@@' %s/nlin.txt 2>/dev/null" % (D, D))
            o = (r.get("out") or "").strip().splitlines()
            done = any("nlin.done" in x for x in o)
            cnt = [x for x in o if x.isdigit()]
            print("  %s | %s" % ("DONE" if done else "RUN", cnt[0] if cnt else "0"), flush=True)
            if done:
                break
        n = _devlab.get(D + "/nlin.txt", str(ROOT / "build" / "route_bd" / "nlin.txt"))
        print("nlin.txt %s B" % n, flush=True)

    txt = (ROOT / "build" / "route_bd" / "nlin.txt").read_text(encoding="utf-8", errors="replace")
    evt = parse(txt)
    curve = {}
    with (ROOT / "build" / "route_bd" / "curve.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            curve[(row["cell"], int(row["B"]))] = (float(row["W"]), int(row["m"]))
    print("\n== n 斜率（同一二进制、同一 B）==")
    print("%-3s %4s %5s %8s %8s %9s %9s" % ("格", "m", "B", "W(1024)", "W(hi)", "slope ns/点", "每查询固定 µs"))
    for cell, m, k, n, dd, bx, by, dt, b, nm in NEW:
        ws = evt.get("%s_r1" % cell, []) + evt.get("%s_r2" % cell, []) + evt.get("%s_r3" % cell, [])
        if not ws:
            print("%-3s  无读数" % cell)
            continue
        w_hi = min(x[1] for x in ws)
        w1024 = curve[(cell, b)][0]
        dn = n - 1024
        slope = (w_hi - w1024) / float(dn)
        # c2/查询 来自 curve.csv 拟合（REPORT.md §2）：固定段 = 每查询总 − 斜率×n
        c2q = {"c1": 1.186, "c2": 0.838}[cell]
        fixed = c2q - slope * 1024
        print("%-3s %4d %5d %8.3f %8.3f %9.3f %9.3f   (n=%d)"
              % (cell, m, b, w1024, w_hi, slope * 1000, fixed, n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
