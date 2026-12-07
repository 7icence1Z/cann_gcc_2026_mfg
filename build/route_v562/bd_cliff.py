# -*- coding: utf-8 -*-
"""波数悬崖扫：`B ∈ {24…48}` 逐档，**ms/数十 µs 级形状**（m=75, n=4096, D=3），
找 `ceil(B/N)` 从 1 跳到 2 的那一档 ⇒ 物理 AIV 核数 `N = 悬崖位置 − 1`。

形状选择理由：单块工作量 ≈ 4 点电荷 ⇒ B=48 时约 45 µs，跨断层是 ~1.5×（≈20 µs），
远大于本机 ms 级 ±0.3% 的仪器噪声 ⇒ 有没有悬崖一眼可见。
若 24…48 全程平滑 ⇒ `N ≥ 48`（本机 `GetCoreNumAiv()=48`、`npu-smi` 报 **910B2**）。
"""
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
I = R + "/variants/v580-bdknob/install"
LOCAL_FX = ROOT / "build" / "route_bd" / "fx"
NAME = "cliff_m75n4k"
BS = [24, 32, 36, 38, 40, 41, 42, 44, 46, 48]
ROUNDS = 3
M, K, NPT, DD, BX, BY, DT = 75, 32, 4096, 3, 1, 1, "fp32"

SWEEP = r"""#!/bin/bash
set +e
D=%(D)s
TK=%(TK)s
I=%(I)s
source %(NPUSH)s
REG=$D/cliff.txt
: > $REG
npu_acquire vcliff || { echo "==NPU_TIMEOUT==" ; touch $D/cliff.done ; exit 9 ; }
trap 'npu_release ; touch $D/cliff.done' EXIT
npu_fp
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
BASE_LP=$LD_LIBRARY_PATH
run1() {   # run1 <tag> <m> <K> <n> <Dd> <r> <dir> <dtype> <rdim>
  echo "@@ tag=$1" >> $REG
  env RDIM=${9} OUTBIN=$D/z_$1.bin \
    LD_LIBRARY_PATH=$I/vendors/customize/op_api/lib:$TK:$BASE_LP \
    ASCEND_CUSTOM_OPP_PATH=$I/vendors/customize \
    %(DRV)s $2 $3 $4 $5 $6 20 $7 $8 > $D/tmp.txt 2>&1
  grep -E 'TIMING|RUN rc' $D/tmp.txt >> $REG
}
%(LINES)s
echo "===== end =====" >> $REG
"""


def gen():
    """夹具**在远端生成**（远端有 python3.12 + numpy）：`x.bin` 这类纯二进制过网关时
    会确定性地被回 HTTP 500（网关按内容拦，不按大小），而文本脚本从没失败过。"""
    out = LOCAL_FX / NAME
    if not (out / "meta.txt").exists():
        subprocess.run([sys.executable, "-X", "utf8", "-B",
                        str(ROOT / "build" / "_v549ab" / "gen_fx2.py"), str(out),
                        str(M), str(K), str(NPT), str(DD), str(BX), str(BY), DT],
                       check=True)
    return (out / "meta.txt").read_text(encoding="utf-8").split()[6]


def gen_remote():
    """把 `gen_fx2.py` 当文本传上去，远端自己造夹具并回 `r`。"""
    body = (ROOT / "build" / "_v549ab" / "gen_fx2.py").read_text(encoding="utf-8")
    ra.put_text(body, R + "/scripts/_genfx.py")
    cmd = ("python3 %s/scripts/_genfx.py %s/fx/%s %d %d %d %d %d %d %s 2>&1"
           % (R, D, NAME, M, K, NPT, DD, BX, BY, DT))
    r = ra.run(cmd, timeout=300)
    print((r.get("out") or "")[-500:], flush=True)
    r2 = ra.run("cat %s/fx/%s/meta.txt" % (D, NAME))
    meta = (r2.get("out") or "").split()
    return meta[6] if len(meta) > 6 else None


def push_one():
    spec = importlib.util.spec_from_file_location("bp", str(ROOT / "build" / "route_v562" / "bd_push2.py"))
    bp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bp)
    return bp.main(["-", NAME])


def parse(txt):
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
    return evt


def main():
    gen()                      # 本地也造一份（只为拿 `r` 做交叉核对，不上传）
    rr = gen_remote()          # 远端真用的那份
    if not rr:
        print("远端造夹具失败", flush=True)
        return 1
    print("r(remote)=%s" % rr, flush=True)
    lines = []
    for rnd in range(1, ROUNDS + 1):
        for b in BS:
            lines.append("run1 b%d_r%d %d %d %d %d %s $D/fx/%s %s %d"
                         % (b, rnd, M, K, NPT, DD, rr, NAME, DT, b))
    script = SWEEP % {"D": D, "TK": TK, "I": I, "NPUSH": NPUSH, "DRV": DRV,
                      "LINES": "\n".join(lines)}
    with ra.lock.held("cliff"):
        ra.put_text(script, R + "/scripts/_cliff.sh")
        print(ra.run("bash %s/scripts/_v552_detach.sh %s %s/scripts/_cliff.sh %s/cliff.log"
                     % (R, D, R, D), timeout=200).get("out", "")[-200:], flush=True)
        import _devlab
        for _ in range(72):
            time.sleep(5)
            r = _devlab.sh("ls %s/cliff.done 2>/dev/null\n grep -c '^@@' %s/cliff.txt 2>/dev/null" % (D, D))
            o = (r.get("out") or "").strip().splitlines()
            done = any("cliff.done" in x for x in o)
            print("  %s | %s" % ("DONE" if done else "RUN",
                                 [x for x in o if x.isdigit()] or ["0"]), flush=True)
            if done:
                break
        n = _devlab.get(D + "/cliff.txt", str(ROOT / "build" / "route_bd" / "cliff.txt"))
        print("cliff.txt %s B" % n, flush=True)
    evt = parse((ROOT / "build" / "route_bd" / "cliff.txt").read_text(encoding="utf-8", errors="replace"))
    print("\n== 悬崖扫：m=%d n=%d D=%d %s，min/med µs ==" % (M, NPT, DD, DT))
    print("%5s %10s %10s %10s %8s %s" % ("B", "min", "med", "Δmin", "比前档", "三轮 min"))
    prev = None
    for b in BS:
        ws = []
        for r in range(1, ROUNDS + 1):
            ws += evt.get("b%d_r%d" % (b, r), [])
        if not ws:
            print("%5d  无读数" % b)
            continue
        mn = min(x[1] for x in ws)
        md = min(x[0] for x in ws)
        d = "" if prev is None else "%+.3f" % (mn - prev)
        ratio = "" if not prev else "%.3f×" % (mn / prev)
        print("%5d %10.3f %10.3f %10s %8s   %s"
              % (b, mn, md, d, ratio, " ".join("%.2f" % x[1] for x in ws)))
        prev = mn
    return 0


if __name__ == "__main__":
    sys.exit(main())
