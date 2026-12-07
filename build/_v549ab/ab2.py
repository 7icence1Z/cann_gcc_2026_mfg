# -*- coding: utf-8 -*-
"""多批（c2 / c8）A/B 对拍 —— driver3 + ab2.sh（9 参无 diag API）。

    python -X utf8 -B build/_v549ab/ab2.py ship <fx> [<fx> ...]   # driver3 + ab2.sh + fixture
    python -X utf8 -B build/_v549ab/ab2.py boot                  # 把 ab2.sh 从分块拼回来
    python -X utf8 -B build/_v549ab/ab2.py pack <fx>             # 拼 driver3.cpp 与 fx 目录
    python -X utf8 -B build/_v549ab/ab2.py compile3
    python -X utf8 -B build/_v549ab/ab2.py run3 <pk> <fx> [reps]
    python -X utf8 -B build/_v549ab/ab2.py md5 <rel>
"""
import gzip
import hashlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
REM = "/workspace/dsh/wr/ab"
CHUNK = 10000
FILES = ["x.bin", "y.bin", "ptrx.bin", "ptry.bin", "ref.bin", "meta.txt"]


def put(local, rel):
    raw = pathlib.Path(local).read_bytes().replace(b"\r\n", b"\n")
    gz = gzip.compress(raw, 9)
    key = (rel + ".gz").replace("/", "_")
    n = 0
    for off in range(0, len(gz), CHUNK):
        r = _devlab.put_bytes(gz[off:off + CHUNK], "%s/up/%s.p%03d" % (REM, key, n))
        if "err" in r:
            raise RuntimeError("put %s failed: %s" % (rel, r["err"]))
        n += 1
    print("  %-26s %7d B -> gz %6d B / %d chunk(s)  md5=%s"
          % (rel, len(raw), len(gz), n, hashlib.md5(raw).hexdigest()))
    return rel + ".gz"


def sh(cmd, timeout=300):
    r = _devlab.sh(cmd, timeout=timeout)
    out = r.get("out", "").strip()
    if out:
        print(out)
    if r.get("err"):
        print("--stderr--", r["err"][:400])
    return r


def main(argv):
    op = argv[0]
    if op == "ship":
        fxs = argv[1:]
        sh("mkdir -p %s/up %s" % (REM, REM), 60)
        rels = [put(HERE / "driver3.cpp", "driver3.cpp"), put(HERE / "ab2.sh", "ab2.sh")]
        for fx in fxs:
            sh("mkdir -p %s/fx_%s" % (REM, fx), 60)
            rels += [put(HERE / "fx" / fx / f, "fx_%s/%s" % (fx, f)) for f in FILES]
        print("uploaded %d 个文件；先 boot 再 pack <fx>" % len(rels))
    elif op == "boot":
        sh("cat %s/up/ab2.sh.gz.p000 > %s/ab2.sh.gz" % (REM, REM), 60)
        sh("gunzip -f %s/ab2.sh.gz" % REM, 60)
        sh("md5sum %s/ab2.sh" % REM, 60)
    elif op == "pack":
        fx = argv[1]
        for rel in ["driver3.cpp"] + ["fx_%s/%s" % (fx, f) for f in FILES]:
            sh("bash %s/ab.sh pack %s.gz" % (REM, rel), 120)
    elif op == "compile3":
        sh("test -f %s/ab2.sh || bash %s/ab.sh pack ab2.sh.gz" % (REM, REM), 60)
        sh("bash %s/ab2.sh compile3" % REM, 300)
    elif op == "run3":
        pk, fx = argv[1], argv[2]
        reps = argv[3] if len(argv) > 3 else "20"
        sh("bash %s/ab2.sh run3 %s %s %s" % (REM, pk, fx, reps), 900)
    elif op == "snap":
        sh("bash %s/ab2.sh snap %s" % (REM, argv[1]), 300)
    elif op == "snapinfo":
        sh("bash %s/ab2.sh snapinfo" % REM, 120)
    elif op == "run4":
        pk, fx, snap = argv[1], argv[2], argv[3]
        reps = argv[4] if len(argv) > 4 else "20"
        sh("bash %s/ab2.sh run4 %s %s %s %s" % (REM, pk, fx, snap, reps), 900)
    elif op == "md5":
        sh("bash %s/ab2.sh md5 %s" % (REM, argv[1]), 120)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
