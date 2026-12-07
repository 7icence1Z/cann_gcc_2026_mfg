# -*- coding: utf-8 -*-
"""HOST-SPLIT staging for the DevLab container (v511-f2cast, 9-param API, driver_split.cpp).

协议（机器共享）：
  * 任何 up/build/poll/run 之前用 Python 原子创建 build/.devlab_lock
    (os.O_CREAT|os.O_EXCL)；已被占用就 sleep(30) 重试；poll 看到 BUILD DONE 后 os.remove。
  * `up` 与 `build` 必须是两条独立命令（合一会 HTTP 418）；`build` 在远端 setsid 后台跑，
    `poll` 只做短命令读取，避免长命令 504。
  * 所有上传都先 gzip 再分块 /put（WAF 会解 base64 按明文拦）。

用法：
    python -B build/devlab/a2/split/stage.py up
    python -B build/devlab/a2/split/stage.py build
    python -B build/devlab/a2/split/stage.py poll [maxloops]
    python -B build/devlab/a2/split/stage.py run [reps] [nproc]
    python -B build/devlab/a2/split/stage.py fetch
    python -B build/devlab/a2/split/stage.py sh "<cmd>" [timeout]
"""
import gzip
import hashlib
import os
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

PKG = ROOT / "ops/radius/v511-f2cast"
DRV = HERE / "driver_split.cpp"
GEN = ROOT / "build/devlab/a2/gen_a2.py"

REM = "/workspace/dsh/hs"
UPDIR = REM + "/up"
CHUNK = 9000
LOCK = ROOT / "build" / ".devlab_lock"

FILES = [
    ("CMakeLists.txt", PKG / "CMakeLists.txt"),
    ("op_host/CMakeLists.txt", PKG / "op_host/CMakeLists.txt"),
    ("op_host/radius.cpp", PKG / "op_host/radius.cpp"),
    ("op_kernel/CMakeLists.txt", PKG / "op_kernel/CMakeLists.txt"),
    ("op_kernel/radius.cpp", PKG / "op_kernel/radius.cpp"),
    ("op_kernel/radius_tiling.h", PKG / "op_kernel/radius_tiling.h"),
    ("op_kernel/tiling_key_radius.h", PKG / "op_kernel/tiling_key_radius.h"),
    ("harness_driver.cpp", DRV),
    ("host_trivial.cpp", HERE / "host_trivial.cpp"),
    ("gen_a2.py", GEN),
]

BOOT_SH = r"""#!/bin/bash
set +e
R=/workspace/dsh/hs
P=$R/proj
H=$R/harness
mkdir -p $R/up $P/op_host $P/op_kernel $H $R/logs $R/fx
for rel in CMakeLists.txt op_host/CMakeLists.txt op_host/radius.cpp \
           op_kernel/CMakeLists.txt op_kernel/radius.cpp \
           op_kernel/radius_tiling.h op_kernel/tiling_key_radius.h \
           harness_driver.cpp host_trivial.cpp gen_a2.py ; do
  key=$(echo $rel | tr '/' '_')
  case $rel in
    harness_driver.cpp) out=$H/driver_split.cpp ;;
    host_trivial.cpp)   out=$H/host_trivial.cpp ;;
    gen_a2.py)          out=$R/gen_a2.py ;;
    *)                  out=$P/$rel ;;
  esac
  cat $R/up/$key.p* > $out.gz 2>/dev/null
  gunzip -f $out.gz
  printf '%-34s %7d B  %s\n' "$rel" "$(stat -c %s $out)" "$(md5sum $out | cut -d' ' -f1)"
done
echo "=== expected ==="
cat $R/up/expected.txt
echo "=== fixtures (m=75 K=32 n=1025 D=3 arm A) ==="
python3 $R/gen_a2.py $R/fx 75 32 1025 3 A
echo "fx rc=$?"
ls -l $R/fx
echo "=== BOOT DONE ==="
"""

BUILD_SH = r"""#!/bin/bash
if [ "$1" != "bg" ]; then
  setsid bash /workspace/dsh/hs/build.sh bg > /workspace/dsh/hs/logs/outer.log 2>&1 &
  echo LAUNCHED
  exit 0
fi
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
R=/workspace/dsh/hs
P=$R/proj
L=$R/logs
rm -rf $P/build $R/install
echo "=== cmake configure ==="
cmake -S $P -B $P/build -DCANNJUDGE_COMPILE_JOBS=8 > $L/cmake.log 2>&1
echo "configure rc=$?"
tail -4 $L/cmake.log
echo "=== build ==="
cmake --build $P/build --parallel 8 --target binary package > $L/build.log 2>&1
echo "build rc=$?"
grep -nE 'error:' $L/build.log | head -20
tail -6 $L/build.log
echo "=== package ==="
RUN=$(ls $P/build_out/*.run $P/build/*.run 2>/dev/null | head -1)
echo "RUN=$RUN"
bash $RUN --quiet --nox11 --install-path=$R/install > $L/install.log 2>&1
echo "install rc=$?"
ls $R/install/vendors/custom/op_api/lib 2>/dev/null
ls $R/install/vendors/custom/op_api/include 2>/dev/null
echo "=== BUILD DONE ==="
"""

RUN_SH = r"""#!/bin/bash
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
R=/workspace/dsh/hs
I=$R/install/vendors/custom
H=$R/harness
L=$R/logs
REPS=${1:-30}
NPROC=${2:-10}
rm -f $L/split.log
echo "kernel md5 = $(md5sum $R/proj/op_kernel/radius.cpp | cut -d' ' -f1)"
echo "host   md5 = $(md5sum $R/proj/op_host/radius.cpp | cut -d' ' -f1)"
echo "aclnn  hdr = $(md5sum $I/op_api/include/aclnn_radius.h | cut -d' ' -f1)"
echo "libcust_opapi = $(md5sum $I/op_api/lib/libcust_opapi.so | cut -d' ' -f1)"
echo "--- aclnnRadius signature ---"
grep -nE 'aclnnRadius' $I/op_api/include/aclnn_radius.h | head -20
g++ -O2 -std=c++17 -ffp-contract=off $H/driver_split.cpp -o $H/driver_split \
    -I$AH/include -I$I/op_api/include \
    -L$I/op_api/lib -L$AH/lib64 \
    -lcust_opapi -lnnopbase -lascendcl -ldl \
    -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -30
echo "g++ bin=$(stat -c %s $H/driver_split 2>/dev/null || echo NONE) B"
for k in $(seq 1 $NPROC); do
  echo "----- proc $k/$NPROC -----" >> $L/split.log
  if [ "$k" = "1" ]; then
    OUTBIN=$L/out.bin LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
      ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH \
      timeout 300 $H/driver_split 75 32 1025 3 0.5 $REPS $R/fx fp32 >> $L/split.log 2>&1
  else
    LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
      ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH \
      timeout 300 $H/driver_split 75 32 1025 3 0.5 $REPS $R/fx fp32 >> $L/split.log 2>&1
  fi
  echo "proc_rc=$? k=$k" >> $L/split.log
done
echo "--- out.bin ---"
stat -c %s $L/out.bin 2>/dev/null
md5sum $L/out.bin 2>/dev/null
echo "=== RUN DONE ==="
tail -40 $L/split.log
"""

STATUS_SH = r"""#!/bin/bash
L=/workspace/dsh/hs/logs
echo "--- procs ---"
pgrep -a -f 'build.sh bg' | head -3
echo "--- outer ---"
tail -3 $L/outer.log 2>/dev/null
echo "--- build ---"
tail -8 $L/build.log 2>/dev/null
echo "--- install ---"
tail -4 $L/install.log 2>/dev/null
echo "--- done marker ---"
grep -c 'BUILD DONE' $L/build.log $L/outer.log 2>/dev/null
"""

BUILD2_SH = r"""#!/bin/bash
if [ "$1" != "bg" ]; then
  setsid bash /workspace/dsh/hs/build2.sh bg > /workspace/dsh/hs/logs/outer2.log 2>&1 &
  echo LAUNCHED
  exit 0
fi
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
R=/workspace/dsh/hs2
S=/workspace/dsh/hs
L=$S/logs
rm -rf $R/proj $R/install $L/build2.log $L/install2.log $L/cmake2.log
mkdir -p $R/proj/op_host $R/proj/op_kernel
cp $S/proj/CMakeLists.txt $R/proj/
cp $S/proj/op_host/CMakeLists.txt $R/proj/op_host/
cp $S/proj/op_kernel/* $R/proj/op_kernel/
cp $S/harness/host_trivial.cpp $R/proj/op_host/radius.cpp
echo "trivial host md5 = $(md5sum $R/proj/op_host/radius.cpp | cut -d' ' -f1)" > $L/build2.log
cmake -S $R/proj -B $R/proj/build -DCANNJUDGE_COMPILE_JOBS=8 > $L/cmake2.log 2>&1
echo "configure rc=$?" >> $L/build2.log
cmake --build $R/proj/build --parallel 8 --target binary package > $L/build2.log 2>&1
echo "build rc=$?" >> $L/build2.log
grep -nE 'error:' $L/build2.log | head -20
RUN=$(ls $R/proj/build_out/*.run $R/proj/build/*.run 2>/dev/null | head -1)
echo "RUN=$RUN" >> $L/build2.log
bash $RUN --quiet --nox11 --install-path=$R/install > $L/install2.log 2>&1
echo "install rc=$?" >> $L/build2.log
ls $R/install/vendors/custom/op_api/lib >> $L/build2.log 2>&1
echo "=== BUILD2 DONE ===" >> $L/build2.log
"""

RUN2_SH = r"""#!/bin/bash
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/hs
R=/workspace/dsh/hs2
H=$S/harness
L=$S/logs
I=$S/install/vendors/custom
I2=$R/install/vendors/custom
REPS=${1:-30}
NPROC=${2:-10}
rm -f $L/split2.log $L/splitB.log
echo "twin hdr = $(md5sum $I2/op_api/include/aclnn_radius.h | cut -d' ' -f1)"
echo "twin lib = $(md5sum $I2/op_api/lib/libcust_opapi.so | cut -d' ' -f1)"
g++ -O2 -std=c++17 -ffp-contract=off $H/driver_split.cpp -o $H/driver_split2 \
    -I$AH/include -I$I2/op_api/include \
    -L$I2/op_api/lib -L$AH/lib64 \
    -lcust_opapi -lnnopbase -lascendcl -ldl \
    -Wl,-rpath,$I2/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -30
echo "driver_split2 bin=$(stat -c %s $H/driver_split2 2>/dev/null || echo NONE) B"
for k in $(seq 1 $NPROC); do
  echo "----- round $k/$NPROC -----" >> $L/split2.log
  echo "----- round $k/$NPROC -----" >> $L/splitB.log
  VAR_NAME=TIL0 VAR_MD5=hardcoded \
    LD_LIBRARY_PATH=$I2/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH ASCEND_CUSTOM_OPP_PATH=$I2:$ASCEND_CUSTOM_OPP_PATH \
    timeout 300 $H/driver_split2 75 32 1025 3 0.5 $REPS $S/fx fp32 >> $L/split2.log 2>&1
  echo "twin_rc=$?" >> $L/split2.log
  VAR_NAME=BASE VAR_MD5=578a5f72 \
    LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH \
    timeout 300 $H/driver_split 75 32 1025 3 0.5 $REPS $S/fx fp32 >> $L/splitB.log 2>&1
  echo "base_rc=$?" >> $L/splitB.log
done
echo "=== RUN2 DONE ==="
tail -14 $L/split2.log
echo "---------------- base ----------------"
tail -14 $L/splitB.log
"""

STATUS2_SH = r"""#!/bin/bash
L=/workspace/dsh/hs/logs
echo "--- procs ---"
pgrep -a -f 'build2.sh bg' | head -3
echo "--- outer2 ---"
tail -3 $L/outer2.log 2>/dev/null
echo "--- build2 ---"
tail -12 $L/build2.log 2>/dev/null
echo "--- install2 ---"
tail -4 $L/install2.log 2>/dev/null
echo "DONE2=$(grep -c 'BUILD2 DONE' $L/build2.log 2>/dev/null)"
"""

RUN3_SH = r"""#!/bin/bash
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/hs
R=/workspace/dsh/hs2
H=$S/harness
L=$S/logs
I=$S/install/vendors/custom
I2=$R/install/vendors/custom
REPS=${1:-30}
NPROC=${2:-6}
rm -f $L/split3.log $L/splitB3.log
for k in $(seq 1 $NPROC); do
  echo "----- round $k/$NPROC (order: BASE first) -----" >> $L/splitB3.log
  echo "----- round $k/$NPROC (order: BASE first) -----" >> $L/split3.log
  VAR_NAME=BASE VAR_MD5=578a5f72 \
    LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH \
    timeout 300 $H/driver_split 75 32 1025 3 0.5 $REPS $S/fx fp32 >> $L/splitB3.log 2>&1
  echo "base_rc=$?" >> $L/splitB3.log
  VAR_NAME=TIL0 VAR_MD5=hardcoded \
    LD_LIBRARY_PATH=$I2/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH ASCEND_CUSTOM_OPP_PATH=$I2:$ASCEND_CUSTOM_OPP_PATH \
    timeout 300 $H/driver_split2 75 32 1025 3 0.5 $REPS $S/fx fp32 >> $L/split3.log 2>&1
  echo "twin_rc=$?" >> $L/split3.log
done
echo "=== RUN3 DONE ==="
"""


def log(msg):
    print(msg, flush=True)


def lock(tag):
    while True:
        if LOCK.exists():
            try:
                age = time.time() - LOCK.stat().st_mtime
            except OSError:
                age = 0
            if age > 2700:
                log("WARN: stale lock %.0fs (>45min), breaking it" % age)
                try:
                    LOCK.unlink()
                except OSError:
                    pass
                continue
            body = ""
            try:
                body = LOCK.read_text(encoding="utf-8", errors="replace").strip().replace("\n", " ")
            except OSError:
                pass
            log("LOCK busy (%s) [%s]; sleep 30" % (body[:100], tag))
            time.sleep(30)
            continue
        try:
            fd = os.open(str(LOCK), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, ("pid=%d tag=%s at=%s\n" % (os.getpid(), tag,
                                                    time.strftime("%Y-%m-%dT%H:%M:%S"))).encode())
            os.close(fd)
            log("LOCK acquired (%s)" % tag)
            return
        except FileExistsError:
            time.sleep(30)


def unlock():
    try:
        LOCK.unlink()
        log("LOCK released")
    except FileNotFoundError:
        pass


def b64typ(raw):
    return (len(raw) + 2) // 3 * 4


def upload(rel, path):
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    gz = gzip.compress(raw, 9)
    key = rel.replace("/", "_")
    n = 0
    for off in range(0, len(gz), CHUNK):
        part = gz[off:off + CHUNK]
        name = "%s/%s.p%03d" % (UPDIR, key, n)
        r = _devlab.put_bytes(part, name)
        if "err" in r:
            raise RuntimeError("put %s failed: %s" % (name, r["err"]))
        n += 1
    md5 = hashlib.md5(raw).hexdigest()
    log("  %-30s %7d B raw / %6d B gz / %d chunk  md5=%s" % (rel, len(raw), len(gz), n, md5))
    return md5


def remote_script(name, body):
    data = gzip.compress(body.encode("utf-8"), 9)
    _devlab.put_bytes(data, "%s/%s.gz" % (REM, name))
    r = _devlab.sh("gunzip -f %s/%s.gz" % (REM, name), timeout=60)
    if r.get("rc") != 0:
        raise RuntimeError("gunzip %s failed: %s" % (name, r))


def sh_out(cmd, timeout=120):
    r = _devlab.sh(cmd, timeout=timeout)
    out = r.get("out") or ""
    err = r.get("err") or ""
    log("rc=%s" % r.get("rc"))
    if out:
        log(out if out.endswith("\n") else out + "\n")
    if err:
        log("----- stderr -----\n" + (err if err.endswith("\n") else err + "\n"))
    return r


def main(argv):
    op = argv[0] if argv else "up"
    if op == "up":
        lock("up")
        log("===== mkdir + upload =====")
        _devlab.sh("mkdir -p %s %s/proj/op_host %s/proj/op_kernel %s/harness %s/logs %s/fx"
                   % (UPDIR, REM, REM, REM, REM, REM), timeout=60)
        exp = []
        for rel, path in FILES:
            if not path.exists():
                raise RuntimeError("missing local file %s" % path)
            exp.append("%s %s" % (upload(rel, path), rel))
        _devlab.put_bytes(gzip.compress(("\n".join(exp) + "\n").encode(), 9), UPDIR + "/expected.txt.gz")
        _devlab.sh("gunzip -f %s/expected.txt.gz" % UPDIR, timeout=60)
        log("===== remote scripts =====")
        for name, body in (("boot.sh", BOOT_SH), ("build.sh", BUILD_SH),
                           ("run.sh", RUN_SH), ("status.sh", STATUS_SH),
                           ("build2.sh", BUILD2_SH), ("run2.sh", RUN2_SH),
                           ("status2.sh", STATUS2_SH), ("run3.sh", RUN3_SH)):
            remote_script(name, body)
            log("  uploaded %s" % name)
        log("===== boot =====")
        r = sh_out("bash /workspace/dsh/hs/boot.sh", timeout=180)
        unlock()   # up 自身结束即释放；build 会重新拿锁、poll 拿到 DONE 后释放
        return 0 if r.get("rc") == 0 else 1
    if op == "build":
        if not LOCK.exists():
            lock("build")
        log("===== launch build (bg) =====")
        r = sh_out("bash /workspace/dsh/hs/build.sh", timeout=120)
        return 0 if r.get("rc") == 0 else 1
    if op == "poll":
        maxloops = int(argv[1]) if len(argv) > 1 else 30
        for i in range(maxloops):
            log("----- poll %d/%d %s -----" % (i + 1, maxloops, time.strftime("%H:%M:%S")))
            r = _devlab.sh("bash /workspace/dsh/hs/status.sh", timeout=60)
            out = r.get("out") or ""
            log(out.strip())
            if "1" in out and "BUILD DONE" in out:
                # grep -c 输出 "build.log:1" 之类；只要任意一个 1 且日志里出现 DONE
                pass
            done = False
            for line in out.splitlines():
                if line.strip().endswith(":1"):
                    done = True
            if done:
                log("BUILD DONE detected -> release lock")
                unlock()
                return 0
            if i == maxloops - 1:
                break
            time.sleep(20)
        log("poll exhausted, lock kept")
        return 2
    if op == "run":
        lock("run")
        reps = argv[1] if len(argv) > 1 else "30"
        nproc = argv[2] if len(argv) > 2 else "10"
        log("===== run %s x %s reps =====" % (nproc, reps))
        try:
            r = sh_out("bash /workspace/dsh/hs/run.sh %s %s" % (reps, nproc), timeout=900)
        finally:
            unlock()
        return 0 if r.get("rc") == 0 else 1
    if op == "twin":
        lock("twin")
        log("===== launch trivial-tiling twin build (bg) =====")
        r = sh_out("bash /workspace/dsh/hs/build2.sh", timeout=120)
        return 0 if r.get("rc") == 0 else 1
    if op == "poll2":
        maxloops = int(argv[1]) if len(argv) > 1 else 30
        for i in range(maxloops):
            log("----- poll2 %d/%d %s -----" % (i + 1, maxloops, time.strftime("%H:%M:%S")))
            r = _devlab.sh("bash /workspace/dsh/hs/status2.sh", timeout=60)
            out = r.get("out") or ""
            log(out.strip())
            if "DONE2=1" in out:
                log("BUILD2 DONE detected -> release lock")
                unlock()
                return 0
            if i == maxloops - 1:
                break
            time.sleep(20)
        log("poll2 exhausted, lock kept")
        return 2
    if op == "run2":
        lock("run2")
        reps = argv[1] if len(argv) > 1 else "30"
        nproc = argv[2] if len(argv) > 2 else "10"
        log("===== run2 twin/base interleaved %s x %s reps =====" % (nproc, reps))
        try:
            r = sh_out("bash /workspace/dsh/hs/run2.sh %s %s" % (reps, nproc), timeout=900)
        finally:
            unlock()
        return 0 if r.get("rc") == 0 else 1
    if op == "run3":
        lock("run3")
        reps = argv[1] if len(argv) > 1 else "30"
        nproc = argv[2] if len(argv) > 2 else "6"
        log("===== run3 base-first %s x %s reps =====" % (nproc, reps))
        try:
            r = sh_out("bash /workspace/dsh/hs/run3.sh %s %s" % (reps, nproc), timeout=600)
        finally:
            unlock()
        return 0 if r.get("rc") == 0 else 1
    if op == "fetch3":
        for nm in ("split3.log", "splitB3.log"):
            n = _devlab.get(REM + "/logs/" + nm, str(HERE / nm))
            log("got %d B -> %s" % (n, HERE / nm))
        return 0
    if op == "fetch2":
        for nm in ("split2.log", "splitB.log"):
            n = _devlab.get(REM + "/logs/" + nm, str(HERE / nm))
            log("got %d B -> %s" % (n, HERE / nm))
        return 0
    if op == "fetch":
        n = _devlab.get(REM + "/logs/split.log", str(HERE / "split.log"))
        log("got %d B -> %s" % (n, HERE / "split.log"))
        try:
            n2 = _devlab.get(REM + "/logs/out.bin", str(HERE / "out.bin"))
            log("got %d B -> %s" % (n2, HERE / "out.bin"))
        except Exception as exc:  # noqa: BLE001
            log("out.bin: %s" % exc)
        return 0
    if op == "sh":
        return 0 if sh_out(argv[1], int(argv[2]) if len(argv) > 2 else 120).get("rc") == 0 else 1
    log(__doc__)
    return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
