# -*- coding: utf-8 -*-
"""v562-barepar 真机 sweep —— 「极简骨架 + 并行轴装回来」的配对读数。

主读数（lead 2026-11-22 18:1x 定死）：**同一 fixture 的 `S(v373) − B'(v562)`**。
  ≥ 6 µs  ⇒ 立刻报 lead，他发判题；
  3~6 µs  ⇒ 报数，等 `scratch-floor` 合流；
  < 3 µs   ⇒ 那 8.4 µs 在保住并行后自己消失了 ⇒ 线关闭，写清原因。

三档 fixture（全部单批、fp32、可 verify）：
  fx1  m=1   K=8   n=8    D=2 r=100  ⇒ blockDim=1   ，1 核 × 1 查询（与 v561 逐字节同路径，一致性锚）
  fx2  m=20  K=16  n=1024 D=2 r=0.5  ⇒ blockDim=20  ，20 核 × 1 查询（c2/c8 的单批代理）
  fx3  m=75  K=32  n=256  D=3 r=0.75 ⇒ blockDim=40  ，每核 1~2 查询（c1 的 `m·K=2400` 代理）

四臂：A `v554-b0ret`（极简入口即 return）/ V `v552-minuse`（极简入口+老标量扫）/ B `v562-barepar`（本包）/ S `v373-ntab`（老路全路由）。

用法：python -B build/route_v562/run_par.py all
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

_spec = importlib.util.spec_from_file_location(
    "ra", str(ROOT / "build" / "route_v552" / "run_ab.py"))
ra = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ra)

R = ra.R
D = R + "/route_v562"
VROOT = R + "/variants"
DRV = R + "/a2/driver2w"
GEN = R + "/a2/gen_a2.py"
NPUSH = R + "/bin/npu.sh"
TK = "/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64"

PRESET = ["v373-ntab", "v552-minuse", "v553-a0ret", "v554-b0ret"]
TO_BUILD = ["v562-barepar"]
REPS = 20
PAIRS = 6
ARMS = ["A", "V", "B", "S"]
FIX = 5

DETACH_SH = r"""#!/bin/bash
S=$1
L=$2
rm -f $L %(D)s/par.done
setsid -f bash $S > $L 2>&1 < /dev/null
sleep 4
ls -l $L
echo DETACHED
""" % {"D": D}

POLL_SH = r"""#!/bin/bash
W=%(D)s
if [ -f $W/par.done ] ; then echo DONE ; else echo RUNNING ; fi
tail -4 $W/par.log 2>/dev/null | tr '\n' '|'
echo
""" % {"D": D}

SWEEP = r"""#!/bin/bash
# v562-barepar 真机 sweep: 3 fixtures x 4 arms x 6 pairs x 20 reps（device event）。
# 由 build/route_v562/run_par.py 生成，勿手改。
set +e
D=%(D)s
DRV=%(DRV)s
GEN=%(GEN)s
VROOT=%(VROOT)s
TK=%(TK)s
mkdir -p $D
rm -f $D/par.done
source %(NPUSH)s
if [ -f $D/STOP ] ; then echo "STOP requested" ; touch $D/par.done ; exit 0 ; fi

echo "===== fixtures ====="
mkdir -p $D/fx1 $D/fx2 $D/fx3 $D/fx4 $D/fx5
for spec in "fx1 1 8 8 2" "fx2 20 16 1024 2" "fx3 75 32 4096 3" "fx4 75 4 256 3" "fx5 75 8 1024 3" ; do
  set -- $spec
  NAM=$1 ; MM=$2 ; KK=$3 ; NN=$4 ; DD=$5
  if [ ! -f $D/$NAM/ref.bin ] ; then
    python3 $GEN $D/$NAM $MM $KK $NN $DD B || echo "FIXTURE FAIL $NAM (跳过该档)"
  fi
done
ls -l $D/fx1 $D/fx2 $D/fx3 $D/fx4 $D/fx5 2>/dev/null | head -40

npu_acquire v562par || { echo "==NPU_TIMEOUT==" ; touch $D/par.done ; exit 9 ; }
trap 'npu_release ; touch $D/par.done' EXIT
npu_fp
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
BASE_LP=$LD_LIBRARY_PATH

echo "===== arms (install identity) ====="
for v in v373-ntab v552-minuse v553-a0ret v554-b0ret v562-barepar ; do
  echo "  $v md5=$(cut -d' ' -f1 $VROOT/$v/MD5.txt 2>/dev/null) opapi=$(ls $VROOT/$v/install/vendors/customize/op_api/lib 2>/dev/null | tr '\n' ',') impl=$(ls $VROOT/$v/install/vendors/customize/op_impl 2>/dev/null | tr '\n' ',')"
done

for pair in 1 2 3 4 5 6 ; do
  for f in 1 2 3 4 5 ; do
    case $f in
      1) MX=1  ; KX=8  ; NX=8    ; DX=2 ; F=fx1 ; RA=100.0 ;;
      2) MX=20 ; KX=16 ; NX=1024 ; DX=2 ; F=fx2 ; RA=0.5   ;;
      3) MX=75 ; KX=32 ; NX=4096 ; DX=3 ; F=fx3 ; RA=0.75  ;;
      4) MX=75 ; KX=4  ; NX=256  ; DX=3 ; F=fx4 ; RA=0.75  ;;
      5) MX=75 ; KX=8  ; NX=1024 ; DX=3 ; F=fx5 ; RA=0.6   ;;
    esac
    [ -f $D/$F/ref.bin ] || { echo "@@ skip f=$f (no fixture)" ; continue ; }
    for arm in A V B S ; do
      case $arm in
        A) if [ $f = 3 ] ; then VV=v553-a0ret ; else VV=v554-b0ret ; fi ;;
        V) VV=v552-minuse ;;
        B) VV=v562-barepar ;;
        S) VV=v373-ntab ;;
      esac
      I=$VROOT/$VV/install
      MD=$(cut -d' ' -f1 $VROOT/$VV/MD5.txt 2>/dev/null)
      echo "@@ p=$pair f=$f arm=$arm v=$VV md5=$MD"
      # ① 库路径真布局 = $I/vendors/customize/op_api/lib（少一段就静默 rc=127）。
      # ② 每臂同时切 LD_LIBRARY_PATH（host API）与 ASCEND_CUSTOM_OPP_PATH（内核 impl 根）。
      # ③ 先落盘再 grep，才能记 rc 与行数。
      env VAR_NAME=$arm VAR_MD5=$MD OUTBIN=$D/o_${f}_${arm}_${pair}.bin \
        LD_LIBRARY_PATH=$I/vendors/customize/op_api/lib:$TK:$BASE_LP \
        ASCEND_CUSTOM_OPP_PATH=$I/vendors/customize \
        $DRV $MX $KX $NX $DX $RA 20 $D/$F fp32 > $D/raw.txt 2>&1
      RC=$?
      grep -E 'VARIANT|LIB aclnn|WALLMS|RUN rc|TIMING' $D/raw.txt
      echo "  drc=$RC lines=$(wc -l < $D/raw.txt)"
      [ $RC -ne 0 ] && head -3 $D/raw.txt | sed 's/^/  !! /'
    done
  done
done

echo "===== outbin md5 ====="
for f in 1 2 3 4 5 ; do
  for arm in A V B S ; do
    for p in 1 2 3 4 5 6 ; do
      [ -f $D/o_${f}_${arm}_${p}.bin ] && echo "  f=$f arm=$arm p=$p $(md5sum $D/o_${f}_${arm}_${p}.bin | cut -c1-32)"
    done
  done
done
echo "===== end ====="
""" % {"D": D, "DRV": DRV, "GEN": GEN, "VROOT": VROOT, "TK": TK, "NPUSH": NPUSH}


def upload():
    for name in TO_BUILD:
        print("\n===== upload %s" % name, flush=True)
        p = subprocess.run([sys.executable, "-B",
                            str(ROOT / "build" / "devlab" / "harness" / "h60_upload.py"), name],
                           cwd=str(ROOT), capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        print("\n".join((p.stdout or "").strip().splitlines()[-3:]), flush=True)
        if p.returncode != 0:
            print("UPLOAD FAILED %s rc=%d %s\n%s"
                  % (name, p.returncode, (p.stderr or "")[-600:], (p.stdout or "")[-800:]),
                  flush=True)
            return False
    with ra.lock.held("v562-scripts"):
        ra.ensure_scripts()
        ra.put_text(DETACH_SH, R + "/scripts/_v562_detach.sh")
        ra.put_text(POLL_SH, R + "/scripts/_v562_poll.sh")
    return True


def precheck():
    sh = r"""#!/bin/bash
set +e
VROOT=/workspace/dsh/variants
for v in v373-ntab v552-minuse v553-a0ret v554-b0ret ; do
  A=$(ls $VROOT/$v/install/vendors/customize/op_api/lib 2>/dev/null | wc -l)
  P=$(ls -d $VROOT/$v/install/vendors/customize/op_impl 2>/dev/null | wc -l)
  S=$(ls $VROOT/$v/install/vendors/customize/bin/set_env.bash 2>/dev/null | wc -l)
  echo "  $v opapi_libs=$A op_impl=$P set_env=$S"
done
"""
    with ra.lock.held("v562-precheck"):
        ra.put_text(sh, R + "/scripts/_v562_pre.sh")
        r = ra.run("bash %s/scripts/_v562_pre.sh" % R, timeout=120)
    out = (r.get("out") or "")
    print(out, flush=True)
    if any("opapi_libs=0" in ln for ln in out.splitlines()):
        print("!! install 不全，先补", flush=True)
        return False
    return True


def stage_build():
    ok = True
    for name in TO_BUILD:
        ok = ra.build_one(name) and ok
    for name in TO_BUILD:
        ok = ra.poll_one(name) and ok
    return ok


def stage_install():
    ok = True
    for name in TO_BUILD:
        ok = ra.install_one(name) and ok
    return ok


def stage_sweep():
    with ra.lock.held("v562-sweep-upload"):
        ra.put_text(SWEEP, R + "/scripts/_v562_par.sh")
        ra.put_text("#!/bin/bash\nmkdir -p %s\nls -d %s\n" % (D, D),
                    R + "/scripts/_v562_mkdir.sh")
        ra.run("bash %s/scripts/_v562_mkdir.sh" % R, timeout=120)
        r = ra.run("bash %s/scripts/_v562_detach.sh %s/scripts/_v562_par.sh %s/par.log"
                   % (R, R, D), timeout=200)
    out = (r.get("out") or "")
    print(out[-300:], flush=True)
    if "DETACHED" not in out:
        return False
    t0 = time.time()
    while time.time() - t0 < 5400:
        with ra.lock.held("v562-sweep-poll"):
            r = ra.run("bash %s/scripts/_v562_poll.sh" % R, timeout=120, echo=False)
        out = (r.get("out") or "")
        if out.startswith("DONE"):
            print("[sweep] DONE (%.0fs)" % (time.time() - t0), flush=True)
            return True
        print("[sweep] %.0fs %s" % (time.time() - t0, out.strip()[-160:]), flush=True)
        time.sleep(30)
    print("[sweep] TIMEOUT", flush=True)
    return False


def fetch_log():
    import _devlab
    dst = ROOT / "build" / "route_v562" / "par.log"
    with ra.lock.held("v562-fetch"):
        try:
            n = _devlab.get(D + "/par.log", str(dst))
        except Exception as exc:  # noqa: BLE001
            print("get par.log 失败: %s" % str(exc)[:300], flush=True)
            return False
    print("par.log %s B" % n, flush=True)
    return True


def report():
    p = ROOT / "build" / "route_v562" / "par.log"
    if not p.exists():
        print("缺 par.log（先 fetch）")
        return 1
    txt = p.read_text(encoding="utf-8", errors="replace")
    evt = {}
    wall = {}
    run = {}
    obin = {}
    cur = None
    for line in txt.splitlines():
        m = re.match(r"@@ p=(\d+) f=(\d+) arm=(\w+) v=(\S+)", line)
        if m:
            cur = (int(m.group(2)), int(m.group(1)), m.group(3))
            continue
        m = re.search(r"TIMING n=\d+ kernel_us median=([\d.]+)", line)
        if m and cur:
            evt.setdefault((cur[0], cur[2]), []).append(float(m.group(1)))
            continue
        m = re.search(r"per_rep_us=([\d.]+)", line)
        if m and cur:
            wall.setdefault((cur[0], cur[2]), []).append(float(m.group(1)))
            continue
        m = re.search(r"RUN rc=(-?\d+) verify=(\S+) mismatches=(\d+)/(\d+)", line)
        if m and cur:
            run.setdefault((cur[0], cur[2]), []).append(
                (m.group(2), int(m.group(3)), int(m.group(4))))
            continue
        m = re.match(r"\s+f=(\d) arm=(\w) p=(\d) ([0-9a-f]{32})", line)
        if m:
            obin.setdefault((int(m.group(1)), m.group(2)), set()).add(m.group(4))

    def med(xs):
        s = sorted(xs)
        n = len(s)
        return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])

    out = []
    out.append("fx  arm  n   evt_med  wall_med  verify")
    for f in range(1, FIX + 1):
        for arm in ARMS:
            k = (f, arm)
            if k not in evt:
                out.append("%-3d %-4s %2d %8s %9s  %s" % (f, arm, 0, "nan", "nan", "MISSING"))
                continue
            vs = run.get(k, [])
            ok = all(x[0] == "PASS" for x in vs)
            out.append("%-3d %-4s %2d %8.3f %9.3f  %s/%d"
                       % (f, arm, len(evt[k]), med(evt[k]), med(wall[k]),
                          "PASS" if ok else "FAIL", len(vs)))
    out.append("")
    out.append("== 配对差（同 pair 内相减再取中位数）==")
    for f in range(1, FIX + 1):
        for a, b in (("S", "B"), ("S", "A"), ("B", "V"), ("B", "A"), ("S", "V")):
            ds = []
            for p in range(1, PAIRS + 1):
                ka, kb = (f, a), (f, b)
                if ka in evt and kb in evt and len(evt[ka]) >= p and len(evt[kb]) >= p:
                    ds.append(evt[ka][p - 1] - evt[kb][p - 1])
            if not ds:
                continue
            d = med(ds)
            pos = sum(1 for x in ds if x > 0)
            out.append("  fx%d %s−%s  med=%+8.3f  符号 +%d/%d  %s"
                       % (f, a, b, d, pos, len(ds) - pos,
                          " ".join("%+.2f" % x for x in ds)))
    out.append("")
    out.append("== OUTBIN 指纹（同臂 6 个 pair 应逐字节相同）==")
    for k in sorted(obin):
        hs = sorted(obin[k])
        out.append("  fx%d %s 唯一值=%d %s" % (k[0], k[1], len(hs), hs[0][:16]))
    text = "\n".join(out)
    print(text, flush=True)
    (ROOT / "build" / "route_v562" / "par_table.txt").write_text(text + "\n", encoding="utf-8")
    return 0


def main(argv):
    stages = (argv[1:] or ["all"])
    if "all" in stages:
        stages = ["upload", "build", "install", "sweep", "fetch", "report"]
    for st in stages:
        print("[run_par] stage=%s at %s" % (st, time.strftime("%H:%M:%S")), flush=True)
        if st == "upload":
            ok = upload()
        elif st == "precheck":
            ok = precheck()
        elif st == "build":
            ok = stage_build()
        elif st == "install":
            ok = stage_install()
        elif st == "sweep":
            ok = stage_sweep()
        elif st == "fetch":
            ok = fetch_log()
        elif st == "report":
            return report()
        else:
            print("unknown stage %s" % st)
            return 2
        if not ok:
            print("[run_par] stage %s FAILED" % st, flush=True)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
