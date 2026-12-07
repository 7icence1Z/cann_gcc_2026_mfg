# -*- coding: utf-8 -*-
"""bd910 专用上传器（gzip + 分块；与 ub2.ab / ab_run.put 同一套已跑通的手法）。

  python -X utf8 -B build/bd910/push.py fx c2x2fp32 c8y2fp16 c3f16     # 夹具 -> /workspace/dsh/wr/ab/fx_<name>
  python -X utf8 -B build/bd910/push.py file build/bd910/driver4.cpp driver4.cpp
  python -X utf8 -B build/bd910/push.py sh   build/bd910/run_bd910.sh bd910/run.sh
  python -X utf8 -B build/bd910/push.py ls   /workspace/dsh/wr/ab/fx_c3f16
"""
import gzip
import hashlib
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

REM = "/workspace/dsh/wr/ab"
UP = REM + "/up"
CHUNK = 10000
FILES = ["x.bin", "y.bin", "ptrx.bin", "ptry.bin", "ref.bin", "meta.txt"]


def sh(cmd, timeout=300, echo=True):
    r = _devlab.sh(cmd, timeout=timeout)
    out = (r.get("out") or "").strip()
    if echo and out:
        print(out[:3000])
    if r.get("err") and echo:
        print("--stderr--", r["err"][:400])
    return r


def mkdir(rel):
    sh("mkdir -p %s" % rel, 60, echo=False)


def put(local, rel, key=None, tries=6):
    """上传一个文件：gzip -> up/<key>.pNNN -> 远端拼回 + gunzip。

    `rel` 不是绝对路径时，按 /workspace/dsh/wr/ab 解析（远端 shell 的 cwd 是 /workspace，
    踩过一次：`driver4.cpp` 被写到 /workspace/ 下 ⇒ 这里统一钉死）。
    """
    if not rel.startswith("/"):
        rel = REM + "/" + rel
    raw = pathlib.Path(local).read_bytes().replace(b"\r\n", b"\n")
    gz = gzip.compress(raw, 9)
    key = key or rel.replace("/", "_")
    for k in range(tries):
        try:
            for off in range(0, len(gz), CHUNK):
                r = _devlab.put_bytes(gz[off:off + CHUNK], "%s/%s.p%03d" % (UP, key, off // CHUNK))
                if "err" in r:
                    raise RuntimeError(r["err"][:200])
            break
        except Exception as exc:  # noqa: BLE001
            if k == tries - 1:
                raise
            print("  [put] retry %d: %s" % (k + 1, str(exc)[:100]), flush=True)
            time.sleep(6 + 4 * k)
    n = (len(gz) + CHUNK - 1) // CHUNK
    sh("cat %s/%s.p* > %s/%s.gz" % (UP, key, UP, key), 120, echo=False)
    sh("gunzip -f %s/%s.gz" % (UP, key), 120, echo=False)
    sh("cp %s/%s %s" % (UP, key, rel), 120, echo=False)
    print("  %-42s %8d B -> %6d B / %d chunk(s)  md5=%s"
          % (rel, len(raw), len(gz), n, hashlib.md5(raw).hexdigest()))
    return rel


def main(argv):
    op = argv[0]
    mkdir(UP + "/x")  # 保证 up 存在（本身无害）
    if op == "fx":
        for name in argv[1:]:
            d = ROOT / "build" / "bd910" / "fx" / name
            assert d.is_dir(), d
            mkdir("%s/fx_%s" % (REM, name))
            for f in FILES:
                put(d / f, "%s/fx_%s/%s" % (REM, name, f), key="bd910_fx_%s_%s" % (name, f))
    elif op == "file":
        put(argv[1], argv[2])
    elif op == "sh":
        put(argv[1], argv[2])
        sh("chmod +x %s" % argv[2], 60, echo=False)
    elif op == "ls":
        sh("ls -l %s" % argv[1])
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
