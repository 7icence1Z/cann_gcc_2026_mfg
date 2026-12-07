# -*- coding: utf-8 -*-
"""v562 补充读数：`fx1` 的 S/B 复现性（10 组交替配对）+ `fx4` 的 B 失败复现（3 组）。

为什么还要这一发：主 sweep 里 `fx1` 的四臂全落在 15.8~17.7 µs（S 不再是最慢的那个），
与 `route_v561` 那一轮的 `S=23.78` 差 7 µs；而 `fx4`（m=75 K=4 n=256 D=3）上本包出现
48/600 mismatch 且 6 个 pair 的 OUTBIN 各不相同 ⇒ 要么是核内 bug，要么是测量/落盘问题，
必须分辨（0 额度，只花机器的几分钟）。

用法：python -B build/route_v562/run_repro.py all
"""
import importlib.util
import re
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))

_spec = importlib.util.spec_from_file_location(
    "ra", str(ROOT / "build" / "route_v552" / "run_ab.py"))
ra = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ra)

R = ra.R
D = R + "/route_v562b"
VROOT = R + "/variants"
DRV = R + "/a2/driver2w"
NPUSH = R + "/bin/npu.sh"
TK = "/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64"
SRC = R + "/route_v562"   # fixture 复用主 sweep 生成的那三档，保证同数据

SWEEP = r"""#!/bin/bash
set +e
D=%(D)s
SRC=%(SRC)s
DRV=%(DRV)s
VROOT=%(VROOT)s
TK=%(TK)s
mkdir -p $D
rm -f $D/rp.done
source %(NPUSH)s
npu_acquire v562rp || { echo "==NPU_TIMEOUT==" ; touch $D/rp.done ; exit 9 ; }
trap 'npu_release ; touch $D/rp.done' EXIT
npu_fp
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
BASE_LP=$LD_LIBRARY_PATH

# fx1 复现性：10 组交替配对，只看 B(v562) 与 S(v373)
for pair in 1 2 3 4 5 6 7 8 9 10 ; do
  for arm in B S ; do
    case $arm in
      B) VV=v562-barepar ;;
      S) VV=v373-ntab ;;
    esac
    I=$VROOT/$VV/install
    echo "@@ p=$pair f=1 arm=$arm v=$VV"
    env OUTBIN=$D/o_1_${arm}_${pair}.bin \
      LD_LIBRARY_PATH=$I/vendors/customize/op_api/lib:$TK:$BASE_LP \
      ASCEND_CUSTOM_OPP_PATH=$I/vendors/customize \
      $DRV 1 8 8 2 100.0 20 $SRC/fx1 fp32 > $D/raw.txt 2>&1
    grep -E 'VARIANT|LIB aclnn|WALLMS|RUN rc|TIMING' $D/raw.txt
    echo "  drc=$? lines=$(wc -l < $D/raw.txt)"
  done
done

# fx4 的 B 失败复现：3 组，逐组留 OUTBIN 以便本地逐槽比对
for pair in 1 2 3 ; do
  I=$VROOT/v562-barepar/install
  echo "@@ p=$pair f=4 arm=B v=v562-barepar"
  env OUTBIN=$D/o_4_B_${pair}.bin \
    LD_LIBRARY_PATH=$I/vendors/customize/op_api/lib:$TK:$BASE_LP \
    ASCEND_CUSTOM_OPP_PATH=$I/vendors/customize \
    $DRV 75 4 256 3 0.75 20 $SRC/fx4 fp32 > $D/raw.txt 2>&1
  grep -E 'VARIANT|WALLMS|RUN rc|TIMING' $D/raw.txt
done

# 对照：同 fixture 的 S 臂（老路）也留一份，确认 fixture 本身没坏
for pair in 1 ; do
  I=$VROOT/v373-ntab/install
  echo "@@ p=$pair f=4 arm=S v=v373-ntab"
  env OUTBIN=$D/o_4_S_${pair}.bin \
    LD_LIBRARY_PATH=$I/vendors/customize/op_api/lib:$TK:$BASE_LP \
    ASCEND_CUSTOM_OPP_PATH=$I/vendors/customize \
    $DRV 75 4 256 3 0.75 20 $SRC/fx4 fp32 > $D/raw.txt 2>&1
  grep -E 'VARIANT|WALLMS|RUN rc|TIMING' $D/raw.txt
done
echo "===== end ====="
""" % {"D": D, "SRC": SRC, "DRV": DRV, "VROOT": VROOT, "TK": TK, "NPUSH": NPUSH}


def main(argv):
    stages = argv[1:] or ["all"]
    if "upload" in stages or "all" in stages:
        with ra.lock.held("v562rp-up"):
            ra.ensure_scripts()
            ra.put_text(SWEEP, R + "/scripts/_v562_rp.sh")
            ra.put_text("#!/bin/bash\nmkdir -p %s\nls -d %s\n" % (D, D),
                        R + "/scripts/_v562_rp_mk.sh")
            ra.run("bash %s/scripts/_v562_rp_mk.sh" % R, timeout=120)
            r = ra.run("bash %s/scripts/_v562_detach.sh %s/scripts/_v562_rp.sh %s/rp.log"
                       % (R, R, D), timeout=200)
        print((r.get("out") or "")[-200:], flush=True)
        if "DETACHED" not in (r.get("out") or ""):
            return 1
    if "sweep" in stages or "all" in stages:
        # ⚠️ 远端 `/run` 的 body 不许含 `;`（CloudWAF 418）⇒ 轮询逻辑必须落在脚本里
        poll = ("#!/bin/bash\nif [ -f %s/rp.done ] ; then echo DONE ; else echo RUNNING ; fi\n"
                "tail -3 %s/rp.log 2>/dev/null | tr '\\n' '|'\necho\n" % (D, D))
        with ra.lock.held("v562rp-poll-sh"):
            ra.put_text(poll, R + "/scripts/_v562_rp_poll.sh")
        t0 = time.time()
        while time.time() - t0 < 2400:
            with ra.lock.held("v562rp-poll"):
                rr = ra.run("bash %s/scripts/_v562_rp_poll.sh" % R, timeout=120, echo=False)
            out = (rr.get("out") or "")
            if out.startswith("DONE"):
                print("[rp] DONE (%.0fs)" % (time.time() - t0), flush=True)
                break
            print("[rp] %.0fs" % (time.time() - t0), flush=True)
            time.sleep(20)
    if "fetch" in stages or "all" in stages:
        import _devlab
        outdir = ROOT / "build" / "route_v562b"
        outdir.mkdir(parents=True, exist_ok=True)
        with ra.lock.held("v562rp-get"):
            n = _devlab.get(D + "/rp.log", str(outdir / "rp.log"))
            print("rp.log %s B" % n, flush=True)
            for name in ("o_4_B_1.bin", "o_4_B_2.bin", "o_4_B_3.bin", "o_4_S_1.bin"):
                try:
                    _devlab.get(D + "/" + name, str(outdir / name))
                except Exception as exc:  # noqa: BLE001
                    print("get %s 失败 %s" % (name, str(exc)[:120]), flush=True)
            for name in ("fx4/ref.bin", "fx4/x.bin", "fx4/y.bin", "fx4/ptrx.bin",
                         "fx4/ptry.bin", "fx4/r.txt"):
                try:
                    _devlab.get(SRC + "/" + name, str(outdir / ("fx4_" + Path(name).name)))
                except Exception as exc:  # noqa: BLE001
                    print("get %s 失败 %s" % (name, str(exc)[:120]), flush=True)
    if "report" in stages or "all" in stages:
        p = ROOT / "build" / "route_v562b" / "rp.log"
        txt = p.read_text(encoding="utf-8", errors="replace")
        cur = None
        evt = {}
        run = {}
        for line in txt.splitlines():
            m = re.match(r"@@ p=(\d+) f=(\d+) arm=(\w+)", line)
            if m:
                cur = (int(m.group(2)), int(m.group(1)), m.group(3))
                continue
            m = re.search(r"TIMING n=\d+ kernel_us median=([\d.]+)", line)
            if m and cur:
                evt.setdefault((cur[0], cur[2]), []).append(float(m.group(1)))
                continue
            m = re.search(r"RUN rc=(-?\d+) verify=(\S+) mismatches=(\d+)/(\d+)", line)
            if m and cur:
                run.setdefault((cur[0], cur[2]), []).append(
                    (m.group(2), int(m.group(3)), int(m.group(4))))
        def med(xs):
            s = sorted(xs); n = len(s)
            return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])
        lines = []
        for k in sorted(evt):
            lines.append("fx%d %s  n=%d  evt_med=%.3f  min=%.3f max=%.3f  verify=%s"
                         % (k[0], k[1], len(evt[k]), med(evt[k]), min(evt[k]), max(evt[k]),
                            ",".join("%s/%d" % (v[0], v[1]) for v in run.get(k, []))))
        for p_i in range(1, 11):
            a = evt.get((1, "B"), [])
            b = evt.get((1, "S"), [])
            if len(a) >= p_i and len(b) >= p_i:
                lines.append("  p=%2d  S−B = %+7.3f  (B=%.2f S=%.2f)"
                             % (p_i, b[p_i - 1] - a[p_i - 1], a[p_i - 1], b[p_i - 1]))
        ds = [b[i] - a[i] for i in range(min(len(a), len(b)))]
        if ds:
            lines.append("  ⇒ fx1 S−B med=%+0.3f  符号 +%d/%d"
                         % (med(ds), sum(1 for x in ds if x > 0),
                            sum(1 for x in ds if x < 0)))
        text = "\n".join(lines)
        print(text, flush=True)
        (ROOT / "build" / "route_v562b" / "rp_table.txt").write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
