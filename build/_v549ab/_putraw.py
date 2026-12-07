# -*- coding: utf-8 -*-
"""**二进制安全**上传 + 远端 md5 全量核对。

`ab2.put()` 是给脚本用的（会把 `\\r\\n` 规整成 `\\n`），拿它传 `.bin` 会**悄悄削字节**
（`ref.bin` 里只要出现值 2573 就有 `0D 0A`；2026-11-22 `c3o950thin` 真的被削成 972799 B）。

    python -X utf8 -B build/_v549ab/_putraw.py put <fx> [...]   # 二进制安全上传若干夹具并解包
    python -X utf8 -B build/_v549ab/_putraw.py check [fx ...]   # 一条命令取全部远端 md5，与本地比
    python -X utf8 -B build/_v549ab/_putraw.py drv             # 上传 driver3.cpp/rep.sh/rep_all.sh 并解包
"""
import gzip
import hashlib
import importlib.util
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

spec = importlib.util.spec_from_file_location("ab2", HERE / "ab2.py")
ab2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab2)
R = ab2.REM
CHUNK = 10000
BINS = ["x.bin", "y.bin", "ptrx.bin", "ptry.bin", "ref.bin"]


def put_raw(local, rel):
    """按字节上传（不做任何换行规整）：gz → 分块 → 远端 cat 拼回 → gunzip -c 落地。"""
    raw = pathlib.Path(local).read_bytes()
    gz = gzip.compress(raw, 9)
    key = rel.replace("/", "_")
    n = 0
    for off in range(0, len(gz), CHUNK):
        r = _devlab.put_bytes(gz[off:off + CHUNK], "%s/upraw/%s.p%03d" % (R, key, n))
        if "err" in r:
            raise RuntimeError("put_raw %s chunk %d failed: %s" % (rel, n, r["err"]))
        n += 1
    ab2.sh("mkdir -p $(dirname %s/%s)" % (R, rel), 60)
    ab2.sh("cat %s/upraw/%s.p* > /tmp/%s.gz && gunzip -c /tmp/%s.gz > %s/%s && rm -f /tmp/%s.gz"
           % (R, key, key, key, R, rel, key), 180)
    got = remote_md5("%s/%s" % (R, rel))
    want = hashlib.md5(raw).hexdigest()
    flag = "OK " if got == want else "BAD"
    print("  %s %-34s %8d B local=%s remote=%s" % (flag, rel, len(raw), want[:12], got[:12] or "MISSING"))
    if got != want:
        raise RuntimeError("上传后 md5 不一致：%s" % rel)


def remote_md5(path):
    r = ab2.sh("md5sum %s 2>/dev/null" % path, 120)
    out = (r.get("out") or "").strip()
    return out.split()[0] if out else ""


def main(argv):
    op = argv[0]
    if op == "put":
        for fx in argv[1:]:
            for f in BINS + ["meta.txt"]:
                lp = HERE / "fx" / fx / f
                if not lp.exists():
                    print("  MISSING local", lp)
                    continue
                put_raw(lp, "fx_%s/%s" % (fx, f))
            ab2.sh("cat %s/fx_%s/meta.txt" % (R, fx), 120)
    elif op == "check":
        fxs = argv[1:] or sorted(p.name for p in (HERE / "fx").iterdir() if p.is_dir())
        args = " ".join("%s/fx_%s/%s" % (R, fx, f) for fx in fxs for f in BINS + ["meta.txt"])
        r = ab2.sh("md5sum %s 2>/dev/null" % args, 300)
        got = {}
        for line in (r.get("out") or "").splitlines():
            parts = line.split()
            if len(parts) == 2:
                got[parts[1].replace(R + "/", "")] = parts[0]
        bad = 0
        for fx in fxs:
            for f in BINS + ["meta.txt"]:
                lp = HERE / "fx" / fx / f
                rel = "fx_%s/%s" % (fx, f)
                if not lp.exists():
                    continue
                want = hashlib.md5(lp.read_bytes()).hexdigest()
                g = got.get(rel, "")
                ok = (g == want)
                bad += 0 if ok else 1
                print("  %s %-30s %-9s local=%s remote=%s" % ("OK " if ok else "BAD", fx, f,
                                                             want[:12], (g or "MISSING")[:12]))
        print("\n== %s ==" % ("全部一致" if bad == 0 else "%d 个不一致" % bad))
        return 0 if bad == 0 else 1
    elif op == "drv":
        for name in ["driver3.cpp", "rep.sh", "rep_all.sh"]:
            put_raw(HERE / name, name)
        ab2.sh("chmod +x %s/rep.sh %s/rep_all.sh" % (R, R), 120)
        ab2.sh("bash %s/ab2.sh compile3" % R, 600)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
