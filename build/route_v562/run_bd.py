# -*- coding: utf-8 -*-
"""`blockDim` 曲线（四格）+ 「一条查询的固定段」四臂拆分 —— 全部在真机上跑。

两个探针包（**源码一字节不改**，都是别人已经写好的仪器，本脚本只负责挂上去量）：
  * `v564-bdprobe`  —— host 侧 `RDIM` 旋钮，**只降不升** ⇒ 同一内核量 B 曲线；
  * `v560-tabonly`  —— 核内按 `a.n % 4` 选四臂（HOLLOW / ENTRY / TABONLY / FULL）。

曲线口径（lead 2026-11-22 18:4x 定死）：
  * m=75 的格：B ∈ {1, 2, 12, 24, 48}；m=20 的格：B ∈ {1, 2, 5, 10, 20}；
  * 模型 `W(B) = c0 + c1*B + c2*ceil(m/B)`，拟合器 `build/_v549ab/fitbd.py`，CSV 表头 `cell,m,n,B,W`。

夹具在**本地**用 `build/_v549ab/gen_fx2.py`（多批 + fp16 + 语义定案口径）生成后上传，
半径 `r` 由本地 meta 读出写死进脚本 ⇒ 远端不依赖任何解析。

用法：python -B build/route_v562/run_bd.py gen sweep fetch report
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
D = R + "/route_bd"
VROOT = R + "/variants"
DRV = R + "/a2/driver2w"
NPUSH = R + "/bin/npu.sh"
TK = "/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64"
LOCAL_FX = ROOT / "build" / "route_bd" / "fx"

# (cell, m, K, n, D, bx, by, dtype)
CELLS = [
    ("c1", 75, 32, 1024, 3, 1, 1, "fp32"),
    ("c7", 75, 32, 1024, 3, 1, 1, "fp16"),
    ("c2", 20, 16, 1024, 2, 2, 1, "fp32"),
    ("c8", 20, 16, 1024, 2, 1, 2, "fp16"),
]
BCURVE = {"c1": [1, 2, 12, 24, 48], "c7": [1, 2, 12, 24, 48],
          "c2": [1, 2, 5, 10, 20], "c8": [1, 2, 5, 10, 20]}
ROUNDS = 3

# v560 四臂：由 n%4 选（3=HOLLOW 2=ENTRY 0=TABONLY 1=FULL），n 差 1 可忽略
# 入口臂：远端已装好的四档 `block_dim`（内核 = v373 + 进 GridScan 即 return），外加默认 48 档。
# 注意 `bd*` 的 host 把 `SetBlockDim(N)` 写死，`RDIM` 对它们无效（pass 0 即可）。
ENTRY_ARMS = [("bd1", 0), ("bd8", 0), ("bd20", 0), ("bd40", 0), ("v373-ntab", 0)]
ARM_M = [20, 75]


def fname(name):
    return LOCAL_FX / name


def gen_local():
    """本地生成夹具，返回 {(名字): r}。"""
    jobs = []
    for cell, m, k, n, dd, bx, by, dt in CELLS:
        jobs.append(("%s_%s" % (cell, dt), m, k, n, dd, bx, by, dt))
    for m in ARM_M:
        jobs.append(("arm_m%d" % m, m, 32, 1024, 3, 1, 1, "fp32"))
    radius = {}
    for name, m, k, n, dd, bx, by, dt in jobs:
        out = fname(name)
        if (out / "meta.txt").exists():
            meta = (out / "meta.txt").read_text(encoding="utf-8").split()
        else:
            out.mkdir(parents=True, exist_ok=True)
            p = subprocess.run(
                [sys.executable, "-X", "utf8", "-B",
                 str(ROOT / "build" / "_v549ab" / "gen_fx2.py"), str(out),
                 str(m), str(k), str(n), str(dd), str(bx), str(by), dt],
                capture_output=True, text=True, encoding="utf-8", errors="replace")
            print(p.stdout.strip() or p.stderr.strip()[-300:], flush=True)
            if p.returncode != 0:
                raise SystemExit("gen 失败 %s" % name)
            meta = (out / "meta.txt").read_text(encoding="utf-8").split()
        radius[name] = meta[6]
    return radius


def upload_fixtures():
    import _devlab
    for d in sorted(LOCAL_FX.iterdir()):
        if not d.is_dir():
            continue
        ra.run("bash %s/scripts/_bd_mkdir.sh %s/fx/%s" % (R, D, d.name), timeout=120)
        for f in sorted(d.iterdir()):
            if f.is_file():
                _devlab.put_bytes(f.read_bytes(), "%s/fx/%s/%s" % (D, d.name, f.name))
    r = ra.run("bash %s/scripts/_bd_lsfx.sh" % R, timeout=120)
    print((r.get("out") or "")[-1600:], flush=True)


def curve_block(radius):
    out = []
    for rnd in range(1, ROUNDS + 1):
        for cell, m, k, n, dd, bx, by, dt in CELLS:
            fx = "%s_%s" % (cell, dt)
            for b in BCURVE[cell]:
                out.append("run1 v580-bdknob %s_r%d_B%d %d %d %d %d %s $D/fx/%s %s %d"
                           % (cell, rnd, b, m, k, n, dd, radius[fx], fx, dt, b))
    return "\n".join(out)


def arm_block(radius):
    """入口臂：远端**已经装好**的 `bd1/bd8/bd20/bd40`（内核 = `v373-ntab` + 进 `RadiusGridScan` 即 return），
    内核 md5 `a50cc9e5…`，四臂只差 host 的 `SetBlockDim(1/8/20/40)`；再加 `v373-ntab` 的默认档（48）。
    ⇒ 直接读出 `W_entry(B)`，不带任何扫描/写端。"""
    out = []
    for rnd in range(1, ROUNDS + 1):
        for m in ARM_M:
            for vv, b in ENTRY_ARMS:
                out.append("run1 %s arm_m%d_%s_r%d %d 32 1024 3 %s $D/fx/arm_m%d fp32 %d"
                           % (vv, m, vv, rnd, m, radius["arm_m%d" % m], m, b))
    return "\n".join(out)


SWEEP = r"""#!/bin/bash
set +e
D=%(D)s
VROOT=%(VROOT)s
DRV=%(DRV)s
TK=%(TK)s
source %(NPUSH)s
REG=$D/raw.txt
: > $REG
npu_acquire vbd || { echo "==NPU_TIMEOUT==" ; touch $D/bd.done ; exit 9 ; }
trap 'npu_release ; touch $D/bd.done' EXIT
npu_fp
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
BASE_LP=$LD_LIBRARY_PATH

run1() {   # run1 <variant> <tag> <m> <K> <n> <Dd> <r> <dir> <dtype> <rdim>
  VV=$1 ; TAG=$2
  I=$VROOT/$VV/install
  echo "@@ tag=$TAG v=$VV" >> $REG
  env RDIM=${10} OUTBIN=$D/o_$TAG.bin \
    LD_LIBRARY_PATH=$I/vendors/customize/op_api/lib:$TK:$BASE_LP \
    ASCEND_CUSTOM_OPP_PATH=$I/vendors/customize \
    $DRV $3 $4 $5 $6 $7 20 $8 $9 > $D/tmp.txt 2>&1
  grep -E 'TIMING|RUN rc|LIB aclnn' $D/tmp.txt >> $REG
}

%(CURVE)s

%(ARMS)s
echo "===== end =====" >> $REG
"""

MK = "#!/bin/bash\nmkdir -p %s/fx \"$1\"\n"
LS = "#!/bin/bash\nls %s/fx/*/ | head -60\n"


def main(argv):
    stages = argv[1:] or ["all"]
    radius = gen_local()
    print("r:", radius, flush=True)
    if "gen" in stages or "all" in stages:
        with ra.lock.held("bd-gen"):
            ra.ensure_scripts()
            ra.put_text(MK % D, R + "/scripts/_bd_mkdir.sh")
            ra.put_text(LS % D, R + "/scripts/_bd_lsfx.sh")
            ra.run("bash %s/scripts/_bd_mkdir.sh %s/fx" % (R, D), timeout=120)
            upload_fixtures()
    if "sweep" in stages or "all" in stages:
        script = SWEEP % {"D": D, "VROOT": VROOT, "DRV": DRV, "TK": TK,
                          "NPUSH": NPUSH, "CURVE": curve_block(radius),
                          "ARMS": arm_block(radius)}
        with ra.lock.held("bd-sweep-up"):
            ra.put_text(script, R + "/scripts/_bd_sweep.sh")
            r = ra.run("bash %s/scripts/_v552_detach.sh %s %s/scripts/_bd_sweep.sh %s/bd.log"
                       % (R, D, R, D), timeout=200)
        print("launch: %s" % (r.get("out") or "")[-160:], flush=True)
        poll = ("#!/bin/bash\nif [ -f %s/bd.done ] ; then echo DONE ; else echo RUNNING ; fi\n"
                "grep -c '^@@' %s/raw.txt 2>/dev/null\n" % (D, D))
        ra.put_text(poll, R + "/scripts/_bd_poll.sh")
        t0 = time.time()
        while time.time() - t0 < 3000:
            with ra.lock.held("bd-poll"):
                rr = ra.run("bash %s/scripts/_bd_poll.sh" % R, timeout=120, echo=False)
            out = (rr.get("out") or "").strip()
            if out.startswith("DONE"):
                print("[bd] DONE (%.0fs) %s" % (time.time() - t0, out.replace("\n", " | ")),
                      flush=True)
                break
            print("[bd] %.0fs %s" % (time.time() - t0, out.replace("\n", " | ")), flush=True)
            time.sleep(20)
    if "fetch" in stages or "all" in stages:
        import _devlab
        outdir = ROOT / "build" / "route_bd"
        outdir.mkdir(parents=True, exist_ok=True)
        with ra.lock.held("bd-get"):
            n = _devlab.get(D + "/raw.txt", str(outdir / "raw.txt"))
            print("raw.txt %s B" % n, flush=True)
            try:
                _devlab.get(D + "/bd.log", str(outdir / "bd.log"))
            except Exception as exc:  # noqa: BLE001
                print("bd.log 取不到 %s" % str(exc)[:100], flush=True)
    if "report" in stages or "all" in stages:
        p = ROOT / "build" / "route_bd" / "raw.txt"
        txt = p.read_text(encoding="utf-8", errors="replace")
        cur, evt = None, {}
        for line in txt.splitlines():
            m = re.match(r"@@ tag=(\S+) v=(\S+)", line)
            if m:
                cur = m.group(1)
                continue
            m = re.search(r"TIMING n=\d+ kernel_us median=([\d.]+) min=([\d.]+)", line)
            if m and cur:
                evt.setdefault(cur, []).append((float(m.group(1)), float(m.group(2))))

        def med(xs):
            s = sorted(xs)
            return s[len(s) // 2] if len(s) % 2 else 0.5 * (s[len(s) // 2 - 1] + s[len(s) // 2])

        rows = []
        for cell, m, k, n, dd, bx, by, dt in CELLS:
            for b in BCURVE[cell]:
                ws = [evt["%s_r%d_B%d" % (cell, r, b)][0]
                      for r in range(1, ROUNDS + 1) if "%s_r%d_B%d" % (cell, r, b) in evt]
                if ws:
                    rows.append((cell, m, n, b,
                                 med([x[0] for x in ws]), min(x[1] for x in ws),
                                 [x[0] for x in ws]))
        body = ["== blockDim 曲线（%d 轮 × 20 reps；`min` 是 best-of-%d，按 ubdeep 标定" % (ROUNDS, ROUNDS),
                "   本机共享时段 µs 格是双峰的，只有 best-of-N 的 min 可跨格比）==",
                "%-3s %4s %6s %5s %8s %8s   %s"
                % ("格", "m", "n", "B", "med µs", "min µs", "三轮 median")]
        for cell, m, n, b, wm, wn, ws in rows:
            body.append("%-3s %4d %6d %5d %8.3f %8.3f   %s"
                        % (cell, m, n, b, wm, wn, " ".join("%.2f" % x for x in ws)))
        body.append("")
        body.append("== 入口臂（`v373` + 进 GridScan 即 return，block_dim 由 host 钉死）==")
        for m in ARM_M:
            for vv, _ in ENTRY_ARMS:
                vals = [evt["arm_m%d_%s_r%d" % (m, vv, r)][0]
                        for r in range(1, ROUNDS + 1)
                        if "arm_m%d_%s_r%d" % (m, vv, r) in evt]
                if vals:
                    body.append("  m=%2d %-9s med=%7.3f min=%7.3f  (%s)"
                                % (m, vv, med([x[0] for x in vals]), min(x[1] for x in vals),
                                   " ".join("%.2f" % x[0] for x in vals)))
        text = "\n".join(body)
        print(text, flush=True)
        (ROOT / "build" / "route_bd" / "bd_table.txt").write_text(text + "\n", encoding="utf-8")
        csvp = ROOT / "build" / "route_bd" / "curve.csv"
        with csvp.open("w", encoding="utf-8") as f:
            f.write("cell,m,n,B,W\n")
            for cell, m, n, b, wm, wn, ws in rows:
                f.write("%s,%d,%d,%d,%.3f\n" % (cell, m, n, b, wn))
        fit = subprocess.run([sys.executable, "-X", "utf8", "-B",
                              str(ROOT / "build" / "_v549ab" / "fitbd.py"), str(csvp)],
                             capture_output=True, text=True, encoding="utf-8",
                             errors="replace")
        print("\n== fitbd.py ==\n" + (fit.stdout or "") + (fit.stderr or "")[-500:], flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
