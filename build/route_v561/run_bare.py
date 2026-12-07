# -*- coding: utf-8 -*-
"""v561-bare 真机读数（lead 2026-11-22 17:0x 定的口径）。

问题：判题机 `v471`（我们 100 KB 核、读完 tiling 就 return）= **9.163 µs**，榜首 c1 = **5.313 µs**
      ⇒「9.163 是平台地板」没有证据。造一个结构最小的合法核，量它自己的 **device event**。
判据（写死，先写后测，不许临场改）：
      B ≤ 6 µs   ⇒ 地板 ≈ 5 是真的，我们多出来的部分是「结构重量」；
      6 ~ 9 µs   ⇒ 报数 + 给出「重量税 ≈ x µs」；
      B ≥ 9 µs   ⇒ 榜首不是在这条路上测的，谜团按判断题处理，不再花发。

两个 fixture（单批 fp32 D=2）：
  fx1 = m=1  K=8  n=8    r=100 ⇒ lead 点名的极小格（v561 的 blockDim 恒 1）
  fx2 = m=20 K=16 n=1024 r=0.5 ⇒ v552 的老形状 1；**只有这一格老路才真进 `RadiusGridScan`**

四条臂（同会话交替配对，6 对 × 20 reps）：
  A = 我们的结构地板：fx1 用 `v554-b0ret`（进极简入口即 return）/ fx2 用 `v553-a0ret`（GridScan 入口即 return）
  V = `v552-minuse`  老镜像 + 极简入口（结构重量 + 最小活）
  B = `v561-bare`    极简核 + 真做活（主角）
  S = `v373-ntab`    老路全活（上下文）
只读 **TIMING（device event median）**；WALLMS 只作主机侧解释。

**臂身份的内建证据**（不另行证明）：天花板臂（A）写不出正确答案 ⇒ `verify=FAIL`；
真做活的臂（V/B/S）必须 `verify=PASS`。四臂读数若"全等"而 verify 也全等 ⇒ 说明臂没切过去。
"""
import importlib.util
import os
import pathlib
import re
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.stdout.reconfigure(encoding="utf-8")
os.environ.setdefault("WR_WHO", "route")

spec = importlib.util.spec_from_file_location(
    "ra", str(ROOT / "build" / "route_v552" / "run_ab.py"))
ra = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ra)

R = ra.R
D = R + "/route_v561"
VROOT = R + "/variants"
DRV = R + "/a2/driver2w"
GEN = R + "/a2/gen_a2.py"
NPUSH = R + "/bin/npu.sh"
TK = "/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64"

# 已建好并装好的三臂（survey 2026-11-22 17:2x 实测：BUILD_RC=0 + install/vendors + MD5.txt）
PRESET = ["v373-ntab", "v552-minuse", "v553-a0ret", "v554-b0ret"]
TO_BUILD = ["v561-bare"]
REPS = 20
PAIRS = 6

DETACH_SH = r"""#!/bin/bash
# launch <script> <log> detached, prove it is alive
S=$1
L=$2
rm -f $L /workspace/dsh/route_v561/bare.done
setsid -f bash $S > $L 2>&1 < /dev/null
sleep 4
ls -l $L
echo DETACHED
"""

POLL_SH = r"""#!/bin/bash
W=/workspace/dsh/route_v561
if [ -f $W/bare.done ] ; then echo DONE ; else echo RUNNING ; fi
tail -4 $W/bare.log 2>/dev/null | tr '\n' '|'
echo
"""

SWEEP = r"""#!/bin/bash
# v561-bare 真机 sweep: 2 fixtures x 4 arms x 6 pairs x 20 reps（device event）。
# 由 build/route_v561/run_bare.py 生成，勿手改。
set +e
D=/workspace/dsh/route_v561
DRV=@DRV@
GEN=@GEN@
VROOT=@VROOT@
mkdir -p $D
rm -f $D/bare.done
source @NPUSH@
if [ -f $D/STOP ] ; then echo "STOP requested" ; touch $D/bare.done ; exit 0 ; fi

echo "===== fixtures ====="
mkdir -p $D/fx1 $D/fx2
if [ ! -f $D/fx1/ref.bin ] ; then
  python3 $GEN $D/fx1 1 8 8 2 B || { echo "FIXTURE FAIL fx1" ; touch $D/bare.done ; exit 3 ; }
fi
if [ ! -f $D/fx2/ref.bin ] ; then
  python3 $GEN $D/fx2 20 16 1024 2 B || { echo "FIXTURE FAIL fx2" ; touch $D/bare.done ; exit 3 ; }
fi
ls -l $D/fx1 $D/fx2

npu_acquire v561bare || { echo "==NPU_TIMEOUT==" ; touch $D/bare.done ; exit 9 ; }
trap 'npu_release ; touch $D/bare.done' EXIT
npu_fp
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
BASE_LP=$LD_LIBRARY_PATH

echo "===== arms (install identity) ====="
for v in v373-ntab v552-minuse v553-a0ret v554-b0ret v561-bare ; do
  echo "  $v md5=$(cut -d' ' -f1 $VROOT/$v/MD5.txt 2>/dev/null) opapi=$(ls $VROOT/$v/install/vendors/customize/op_api/lib 2>/dev/null | tr '\n' ',') impl=$(ls $VROOT/$v/install/vendors/customize/op_impl 2>/dev/null | tr '\n' ',')"
done

for pair in 1 2 3 4 5 6 ; do
  for f in 1 2 ; do
    case $f in
      1) MX=1  ; KX=8  ; NX=8    ; DX=2 ; F=fx1 ; RA=100.0 ;;
      2) MX=20 ; KX=16 ; NX=1024 ; DX=2 ; F=fx2 ; RA=0.5   ;;
    esac
    for arm in A V B S ; do
      case $arm in
        A) if [ $f = 1 ] ; then VV=v554-b0ret ; else VV=v553-a0ret ; fi ;;
        V) VV=v552-minuse ;;
        B) VV=v561-bare ;;
        S) VV=v373-ntab ;;
      esac
      I=$VROOT/$VV/install
      MD=$(cut -d' ' -f1 $VROOT/$VV/MD5.txt 2>/dev/null)
      echo "@@ p=$pair f=$f arm=$arm v=$VV md5=$MD"
      # ① 库路径：install 的真实布局是 `$I/vendors/customize/op_api/lib`
      #    （`$I/vendors/customize/bin/set_env.bash` 里就是这么写的）—— 少了 `vendors/customize`
      #    会静默 127 `libcust_opapi.so: cannot open shared object file`（2026-11-22 18:0x 踩过）。
      # ② 每臂同时切 **内核 impl** 的查找根，否则四臂会一起跑同一个已 source 的核，
      #    读数"四臂全等"却不报警。`LIB aclnnRadius from` 是 LD_LIBRARY_PATH 生效的证据，
      #    `RUN rc/verify` 是内核身份的证据（天花板臂必然 FAIL、真做活的臂必须 PASS）。
      # ③ 输出先落盘再 grep，这样才能记 rc 与行数（管道里拿不到 driver 的 rc）。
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
for f in 1 2 ; do
  for arm in A V B S ; do
    for p in 1 2 3 4 5 6 ; do
      [ -f $D/o_${f}_${arm}_${p}.bin ] && echo "  f=$f arm=$arm p=$p $(md5sum $D/o_${f}_${arm}_${p}.bin | cut -c1-32)"
    done
  done
done
echo "===== end ====="
"""


def sweep_text():
    return (SWEEP.replace("@DRV@", DRV).replace("@GEN@", GEN)
            .replace("@VROOT@", VROOT).replace("@NPUSH@", NPUSH))


def upload():
    for name in TO_BUILD:
        print("\n===== upload %s" % name, flush=True)
        p = subprocess.run([sys.executable, "-B",
                            str(ROOT / "build" / "devlab" / "harness" / "h60_upload.py"), name],
                           cwd=str(ROOT), capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        print("\n".join((p.stdout or "").strip().splitlines()[-3:]), flush=True)
        if p.returncode != 0:
            print("UPLOAD FAILED %s rc=%d %s" % (name, p.returncode, (p.stderr or "")[-600:]),
                  flush=True)
            return False
    with ra.lock.held("v561-scripts"):
        ra.ensure_scripts()
        ra.put_text(DETACH_SH, R + "/scripts/_v561_detach.sh")
        ra.put_text(POLL_SH, R + "/scripts/_v561_poll.sh")
    return True


PRECHECK_SH = r"""#!/bin/bash
set +e
VROOT=/workspace/dsh/variants
for v in v373-ntab v552-minuse v553-a0ret v554-b0ret v561-bare ; do
  A=$(ls $VROOT/$v/install/vendors/customize/op_api/lib 2>/dev/null | wc -l)
  P=$(ls -d $VROOT/$v/install/vendors/customize/op_impl 2>/dev/null | wc -l)
  S=$(ls $VROOT/$v/install/vendors/customize/bin/set_env.bash 2>/dev/null | wc -l)
  echo "  $v opapi_libs=$A op_impl=$P set_env=$S"
done
"""


def precheck():
    """确认各臂 install 都在（少了先报，不要开始 build）。"""
    with ra.lock.held("v561-precheck"):
        ra.put_text(PRECHECK_SH, R + "/scripts/_v561_pre.sh")
        r = ra.run("bash %s/scripts/_v561_pre.sh" % R, timeout=120)
    out = (r.get("out") or "")
    print(out, flush=True)
    bad = [ln for ln in out.splitlines() if "opapi_libs=0" in ln]
    if bad:
        print("!! install 不全: %s" % bad, flush=True)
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
    with ra.lock.held("v561-sweep-upload"):
        ra.put_text(sweep_text(), R + "/scripts/_v561_bare.sh")
        # ⚠️ 目标目录必须先存在：detach 脚本会 `> $L` 重定向，目录没有时 bash 直接失败、
        #    核一行都不跑（2026-11-22 17:35 踩过：日志目录不存在 ⇒ 静默挂死 22 min）。
        ra.put_text("#!/bin/bash\nmkdir -p %s\nls -d %s\n" % (D, D),
                    R + "/scripts/_v561_mkdir.sh")
        ra.run("bash %s/scripts/_v561_mkdir.sh" % R, timeout=120)
        r = ra.run("bash %s/scripts/_v561_detach.sh %s/scripts/_v561_bare.sh %s/bare.log"
                   % (R, R, D), timeout=200)
    out = (r.get("out") or "")
    print(out[-400:], flush=True)
    if "DETACHED" not in out:
        return False
    t0 = time.time()
    while time.time() - t0 < 5400:
        with ra.lock.held("v561-sweep-poll"):
            r = ra.run("bash %s/scripts/_v561_poll.sh" % R, timeout=120, echo=False)
        out = (r.get("out") or "")
        if out.startswith("DONE"):
            print("[sweep] DONE (%.0fs)" % (time.time() - t0), flush=True)
            return True
        print("[sweep] %.0fs %s" % (time.time() - t0, out.strip()[-160:]), flush=True)
        time.sleep(30)
    print("[sweep] TIMEOUT", flush=True)
    return False


def fetch_ab():
    """把远端 bare.log 拉回本地。"""
    import _devlab
    dst = ROOT / "build" / "route_v561" / "bare.log"
    with ra.lock.held("v561-fetch"):
        try:
            n = _devlab.get(D + "/bare.log", str(dst))
        except Exception as exc:  # noqa: BLE001
            print("get bare.log 失败: %s" % str(exc)[:300], flush=True)
            return False
    print("bare.log %s B" % n, flush=True)
    return True


def report():
    p = ROOT / "build" / "route_v561" / "bare.log"
    if not p.exists():
        print("缺 bare.log（先跑 fetch）")
        return 1
    txt = p.read_text(encoding="utf-8", errors="replace")
    cur = None
    data = {}
    for line in txt.splitlines():
        m = re.match(r"@@ p=(\d+) f=(\d+) arm=(\w+) v=(\S+)", line)
        if m:
            cur = (int(m.group(2)), m.group(3))
            data.setdefault(cur, {"evt": [], "wall": [], "run": [], "v": m.group(4)})
            continue
        if cur is None:
            continue
        k = data[cur]
        m = re.search(r"TIMING n=\d+ kernel_us median=([\d.]+)", line)
        if m:
            k["evt"].append(float(m.group(1)))
        m = re.search(r"per_rep_us=([\d.]+)", line)
        if m:
            k["wall"].append(float(m.group(1)))
        m = re.search(r"RUN rc=(\d+) verify=(\S+) mismatches=(\d+)/(\d+)", line)
        if m:
            k["run"].append("%s/%s" % (m.group(2), m.group(3)))

    def med(xs):
        xs = sorted(xs)
        if not xs:
            return float("nan")
        n = len(xs)
        return xs[n // 2] if n % 2 else 0.5 * (xs[n // 2 - 1] + xs[n // 2])

    out = ["%-4s %-4s %-14s %9s %9s %3s %s"
           % ("fx", "arm", "variant", "evt_med", "wall_med", "n", "verify")]
    for (f, arm) in sorted(data):
        k = data[(f, arm)]
        out.append("%-4d %-4s %-14s %9.3f %9.3f %3d %s"
                   % (f, arm, k["v"], med(k["evt"]), med(k["wall"]), len(k["evt"]),
                      " ".join(sorted(set(k["run"])))))
    for f in (1, 2):
        a = med(data.get((f, "A"), {}).get("evt", []))
        b = med(data.get((f, "B"), {}).get("evt", []))
        v = med(data.get((f, "V"), {}).get("evt", []))
        s = med(data.get((f, "S"), {}).get("evt", []))
        if a == a and b == b:
            out.append("fx%d: B=%.3f A=%.3f V=%.3f S=%.3f ⇒ B/A=%.2f  A−B=%+.2f"
                       % (f, b, a, v, s, b / a, a - b))
    txt_out = "\n".join(out)
    print(txt_out, flush=True)
    (ROOT / "build" / "route_v561" / "bare_table.txt").write_text(txt_out + "\n", encoding="utf-8")
    return 0


def main(argv):
    stage = argv[1] if len(argv) > 1 else "all"
    print("[run_bare] stage=%s at %s" % (stage, time.strftime("%H:%M:%S")), flush=True)
    if stage in ("precheck", "all") and not precheck():
        return 2
    if stage in ("upload", "all") and not upload():
        return 3
    if stage in ("build", "all") and not stage_build():
        print("BUILD FAILED", flush=True)
        return 4
    if stage in ("install", "all") and not stage_install():
        print("INSTALL FAILED", flush=True)
        return 5
    if stage in ("sweep", "all"):
        if not stage_sweep():
            return 6
    if stage in ("fetch", "all"):
        fetch_ab()
    if stage in ("report", "all"):
        return report()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
