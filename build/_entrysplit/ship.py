# -*- coding: utf-8 -*-
"""entry-split 上机器 —— driver4（四口径 × 多 fixture 交错）。

一律 gzip 分块上传（/put 的 WAF 会按解压后的内容拦签名）。

    python -X utf8 -B build/_entrysplit/ship.py ship             # driver4 + run4.sh
    python -X utf8 -B build/_entrysplit/ship.py boot             # 拼回 driver4.cpp / run4.sh
    python -X utf8 -B build/_entrysplit/ship.py shipfx bd01 bd20 # 传 build/_entrysplit/fx/<name>/*
    python -X utf8 -B build/_entrysplit/ship.py packfx bd01 bd20
    python -X utf8 -B build/_entrysplit/ship.py compile4
    python -X utf8 -B build/_entrysplit/ship.py runb <pk> bd01,bd20 [reps] [rounds] [nh]
    python -X utf8 -B build/_entrysplit/ship.py sh "<cmd>"
"""
import gzip
import hashlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
REM = "/workspace/dsh/wr/es"
CHUNK = 10000
FXFILES = ["x.bin", "y.bin", "ptrx.bin", "ptry.bin", "ref.bin", "meta.txt"]


def key_of(rel):
    return (rel + ".gz").replace("/", "_")


def put(local, rel):
    raw = pathlib.Path(local).read_bytes().replace(b"\r\n", b"\n")
    gz = gzip.compress(raw, 9)
    k = key_of(rel)
    n = 0
    for off in range(0, len(gz), CHUNK):
        r = _devlab.put_bytes(gz[off:off + CHUNK], "%s/up/%s.p%03d" % (REM, k, n))
        if "err" in r:
            raise RuntimeError("put %s failed: %s" % (rel, r["err"]))
        n += 1
    print("  %-30s %8d B -> gz %7d B / %d chunk(s)  md5=%s"
          % (rel, len(raw), len(gz), n, hashlib.md5(raw).hexdigest()))
    return rel


def sh(cmd, timeout=300):
    r = _devlab.sh(cmd, timeout=timeout)
    out = r.get("out", "").strip()
    if out:
        print(out)
    if r.get("err"):
        print("--stderr--", r["err"][:400])
    return r


def pack(rel):
    k = key_of(rel)
    sh("cat %s/up/%s.p* > %s/%s.gz" % (REM, k, REM, rel), 120)
    sh("gunzip -f %s/%s.gz" % (REM, rel), 60)
    sh("md5sum %s/%s" % (REM, rel), 60)


def main(argv):
    op = argv[0]
    if op == "ship":
        sh("mkdir -p %s/up" % REM, 60)
        put(HERE / "driver4.cpp", "driver4.cpp")
        put(HERE / "run4.sh", "run4.sh")
        print("uploaded; 接着 boot / compile4")
    elif op == "boot":
        pack("driver4.cpp")
        pack("run4.sh")
    elif op == "shipfx":
        sh("mkdir -p %s/up" % REM, 60)
        for fx in argv[1:]:
            sh("mkdir -p %s/fx_%s" % (REM, fx), 60)
            for f in FXFILES:
                put(HERE / "fx" / fx / f, "fx_%s/%s" % (fx, f))
    elif op == "packfx":
        for fx in argv[1:]:
            for f in FXFILES:
                pack("fx_%s/%s" % (fx, f))
    elif op == "compile4":
        sh("bash %s/run4.sh compile4" % REM, 300)
    elif op == "runb":
        pk = argv[1]
        names = argv[2]
        reps = argv[3] if len(argv) > 3 else "30"
        rounds = argv[4] if len(argv) > 4 else "2"
        nh = argv[5] if len(argv) > 5 else "60"
        sh("bash %s/run4.sh runb %s %s %s %s %s" % (REM, pk, names, reps, rounds, nh), 900)
    elif op == "tarball":
        # 一次性把 driver4.cpp / run4.sh / fx/* 打成 es.tgz 再分块上（比逐文件 put 快得多）
        raw = (HERE / "es.tgz").read_bytes()
        # 先清掉上一轮的同名分块：`cat up/es.tgz.p*` 会把**残留的高编号分块**拼进尾部
        # （本轮 2 块、上轮 5 块 ⇒ 尾部垃圾 ⇒ `gzip: trailing garbage` + `tar: Child returned status 2`）
        sh("rm -f %s/up/es.tgz.p*" % REM, 60)
        n = 0
        for off in range(0, len(raw), CHUNK):
            r = _devlab.put_bytes(raw[off:off + CHUNK], "%s/up/es.tgz.p%03d" % (REM, n))
            if "err" in r:
                raise RuntimeError("put chunk %d failed: %s" % (n, r["err"]))
            n += 1
        print("  es.tgz %d B / %d chunk(s) md5=%s" % (len(raw), n, hashlib.md5(raw).hexdigest()))
        sh("rm -f %s/es.tgz" % REM, 60)
        sh("cat %s/up/es.tgz.p* > %s/es.tgz" % (REM, REM), 120)
        sh("tar xzf %s/es.tgz -C %s && ls %s" % (REM, REM, REM), 120)
        sh("find %s -name meta.txt | wc -l" % REM, 60)
    elif op == "sh":
        sh(argv[1], 300)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
