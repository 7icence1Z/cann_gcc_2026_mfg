"""把 A(v373-ntab) / B(v385-onekey) 两个包装上 devlab 并解包。"""
import gzip
import io
import pathlib
import sys
import tarfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

REM = "/workspace/dsh/ab"
CHUNK = 9000
FILES = [
    "CMakeLists.txt", "NOTES.md",
    "op_host/CMakeLists.txt", "op_host/radius.cpp",
    "op_kernel/CMakeLists.txt", "op_kernel/radius.cpp",
    "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h",
]
PKGS = {"A": "v373-ntab", "B": "v385-onekey"}


def tar_of(pkg_dir):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        for f in FILES:
            p = pkg_dir / f
            if p.exists():
                tf.add(str(p), arcname=f)
    return buf.getvalue()


def main():
    _devlab.sh("mkdir -p %s/up" % REM, timeout=120)
    for tag, name in PKGS.items():
        raw = tar_of(ROOT / "ops" / "radius" / name)
        gz = gzip.compress(raw, 9)
        print("%s %s: tar %d -> gz %d B" % (tag, name, len(raw), len(gz)))
        n = 0
        for i in range(0, len(gz), CHUNK):
            _devlab.put_bytes(gz[i:i + CHUNK], "%s/up/%s.tgz.p%d" % (REM, tag, n))
            n += 1
        print("   uploaded %d chunks" % n)

    boot = """#!/bin/bash
set +e
R=%s
mkdir -p $R/A $R/B
cat $R/up/A.tgz.p* > $R/A.tgz && gunzip -f $R/A.tgz
cat $R/up/B.tgz.p* > $R/B.tgz && gunzip -f $R/B.tgz
tar -xf $R/A.tgz -C $R/A && tar -xf $R/B.tgz -C $R/B
echo "=== A ===" && md5sum $R/A/op_kernel/radius.cpp $R/A/op_host/radius.cpp $R/A/op_kernel/tiling_key_radius.h
echo "=== B ===" && md5sum $R/B/op_kernel/radius.cpp $R/B/op_host/radius.cpp $R/B/op_kernel/tiling_key_radius.h
echo "=== B SEL ===" && grep -n "SEL(DT_X" $R/B/op_kernel/tiling_key_radius.h
echo "=== B host key ===" && grep -n "DT_X = static" $R/B/op_host/radius.cpp
""" % REM
    pathlib.Path(str(ROOT / "build" / "_tmp_boot_ab.sh")).write_text(boot, encoding="utf-8", newline="\n")
    out = _devlab.sh("bash " + REM + "/boot_ab.sh", timeout=300, cwd=REM) if False else None
    # 先落文件再执行
    _devlab.put_bytes(boot.encode(), REM + "/boot_ab.sh")
    res = _devlab.sh("bash %s/boot_ab.sh" % REM, timeout=300)
    print("rc=%s" % res.get("rc"))
    print(res.get("out", ""))
    if res.get("err"):
        print("--- stderr ---")
        print(res["err"][:2000])


main()
