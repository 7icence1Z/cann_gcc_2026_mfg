# -*- coding: utf-8 -*-
"""把 h1/h2/h1k 三份探针 + 远端批处理脚本推上去并后台启动。"""
import gzip
import io
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

R = "/workspace/dsh/wr/ab"
HERE = ROOT / "build" / "gridcut"
PROBES = ROOT / "build" / "_v549ab" / "probes"

GO = r'''#!/bin/bash
set +e
R=/workspace/dsh/wr/ab
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
mkdir -p $R/vsrc $R/logs_ub $R/up
for n in h1 h2 h1k; do cat $R/up/$n.cpp.gz.p* > $R/up/$n.cpp.gz; gunzip -c $R/up/$n.cpp.gz > $R/vsrc/$n.cpp; done
echo "=== staged ==="
md5sum $R/vsrc/h1.cpp $R/vsrc/h2.cpp $R/vsrc/h1k.cpp

build_one () {
  name=$1
  P=$R/gcproj_$name
  rm -rf $P
  cp -a $R/proj_qq $P
  rm -rf $P/build $P/build_out
  cp $R/vsrc/$name.cpp $P/op_kernel/radius.cpp
  cmake -S $P -B $P/build -DCANNJUDGE_COMPILE_JOBS=8 > $R/logs_ub/cm_$name.log 2>&1
  echo "$name configure rc=$?"
  cmake --build $P/build --parallel 8 --target binary package > $R/logs_ub/bd_$name.log 2>&1
  echo "$name build rc=$?"
  grep -nE 'error:' $R/logs_ub/bd_$name.log | head -8
  RUN=$(ls $P/build_out/*.run $P/build/*.run 2>/dev/null | head -1)
  IROOT=$R/pinstall/$name
  rm -rf $IROOT
  mkdir -p $IROOT
  bash $RUN --quiet --nox11 --install-path=$IROOT > $R/logs_ub/in_$name.log 2>&1
  echo "$name install rc=$?"
  md5sum $P/op_kernel/radius.cpp | cut -d' ' -f1 > $IROOT/kernel_md5.txt
  echo "=== BUILD DONE $name ==="
}
build_one h1 &
build_one h2 &
build_one h1k &
wait
echo "=== all builds joined ==="

rx () {
  pk=$1
  fx=$2
  p=${3:-3}
  I3=$R/pinstall/$pk/vendors/custom
  export LD_LIBRARY_PATH=$I3/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I3
  export RADIUS_RDIM=20
  for i in $(seq 1 $p); do
    export OUTBIN=$R/gc_${pk}_${fx}_p$i.bin
    line=$(timeout 200 $R/driver3 $R/fx_$fx 10 2>&1 | grep -m1 '^TIMING')
    echo "R $pk $fx p$i $line md5=$(md5sum $OUTBIN 2>/dev/null | cut -c1-16)"
  done
}
echo "=== BASE bd592 ==="
rx bd592 wA 3
rx bd592 wB 3
echo "=== PROBES h1 h2 wA ==="
rx h1 wA 3
rx h2 wA 3
echo "=== KNIFE h1k ==="
rx h1k wA 3
rx h1k wB 3
echo "== GCDONE =="
'''

LAUNCH = ("nohup bash /workspace/dsh/wr/ab/gc_go.sh > /workspace/dsh/wr/ab/gc_go.out 2>&1 &\n")


def put_bytes(raw, remote):
    """按 9000 B 分块 put（大 payload 会被 WAF 打回），返回分块数。"""
    CH = 9000
    n = 0
    for off in range(0, len(raw), CH):
        part = raw[off:off + CH]
        dst = remote if len(raw) <= CH else "%s.p%03d" % (remote, n)
        r = _devlab.put_bytes(part, dst)
        if "err" in r:
            raise RuntimeError("put %s: %s" % (dst, r["err"]))
        n += 1
    print("put %-28s %6d B / %d chunk(s)" % (remote.split("/")[-1], len(raw), n))
    return n


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "go":
        put_bytes(GO.encode(), R + "/gc_go.sh")
        print("chmod:", _devlab.sh("chmod +x %s/gc_go.sh" % R, 60).get("out"))
        pr = _devlab.sh("bash %s/gc_launch.sh" % R, 60)
        print("launch out=%r err=%r" % (pr.get("out"), pr.get("err")))
        return
    for n in ("h1", "h2", "h1k"):
        raw = (PROBES / (n + ".cpp")).read_bytes().replace(b"\r\n", b"\n")
        put_bytes(gzip.compress(raw, 9), "%s/up/%s.cpp.gz" % (R, n))
    put_bytes(GO.encode(), R + "/gc_go.sh")
    put_bytes(LAUNCH.encode(), R + "/gc_launch.sh")
    print("chmod:", _devlab.sh("chmod +x %s/gc_go.sh %s/gc_launch.sh" % (R, R), 60).get("out"))
    pr = _devlab.sh("bash %s/gc_launch.sh" % R, 60)
    print("launch out=%r err=%r" % (pr.get("out"), pr.get("err")))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
