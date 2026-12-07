# -*- coding: utf-8 -*-
"""ms_probe 驱动器：把「每块每查询成本 b」测出来（真机、复用已装好的 v574，不重编）。

    python -X utf8 -B build/ms_probe/msp.py lock            # 抢/看锁
    python -X utf8 -B build/ms_probe/msp.py up              # 上传 gen_msp.py
    python -X utf8 -B build/ms_probe/msp.py gen <tag> <m> <K> <n> <D> <r> <fp32|fp16>
    python -X utf8 -B build/ms_probe/msp.py run <fx> [reps]
    python -X utf8 -B build/ms_probe/msp.py suite [reps]     # 整套：A/B/C/D/E + 复用 fx_c4like
    python -X utf8 -B build/ms_probe/msp.py unlock

为什么不用新内核：v574 已装在 `ab/pinstall/v574`，而 `RadiusGridScan` 的
「每查询扫哪些块」完全由 (n, r, K) 决定 ⇒ **只换夹具就能把 b 测出来**，零编译风险。
"""
import hashlib
import gzip
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
REM = "/workspace/dsh/wr/ab"
REM2 = "/workspace/dsh/wr/ab_ubdeep/msp"
CHUNK = 10000
TSV = HERE / "timings.tsv"

# tag: (m, K, n, D, r, dtype)   —— r 按「期望总命中数」反算：r = sqrt(hits/(pi*n))
SUITE = [
    ("mspA", 4096, 64, 16384, 2, 0.097677, "fp32"),   # hits~491 ⇒ 每查询 ~1.05 块（= fx_c4like 同 r）
    ("mspB", 4096, 64, 16384, 2, 0.044077, "fp32"),   # hits~100 ⇒ ~5.1 块
    ("mspC", 4096, 64, 16384, 2, 0.035267, "fp32"),   # hits~64  ⇒ ~8 块（贴满 K，几乎无空槽）
    ("mspD", 4096, 64, 8192, 2, 0.062325, "fp32"),    # hits~100, n 减半 ⇒ ~2.55 块（线性校验）
    ("mspE", 4096, 64, 16384, 3, 0.044077, "fp16"),   # D=3 fp16，hits~100（c5 形 dtype 校验）
]


def put(local, rel):
    raw = pathlib.Path(local).read_bytes()
    n = 0
    for off in range(0, len(raw), CHUNK):
        r = _devlab.put_bytes(raw[off:off + CHUNK], "%s/%s.p%03d" % (REM2, rel, n))
        if "err" in r:
            raise RuntimeError("put %s failed: %s" % (rel, r["err"]))
        n += 1
    print("  %-20s %6d B / %d chunk(s)" % (rel, len(raw), n))
    return rel


def sh(cmd, timeout=300, echo=True):
    r = _devlab.sh(cmd, timeout=timeout)
    out = r.get("out", "").strip()
    if echo and out:
        print(out)
    if r.get("err") and echo:
        print("--stderr--", r["err"][:300])
    return out


def main(argv):
    op = argv[0] if argv else "suite"
    if op == "lock":
        import subprocess
        subprocess.call([sys.executable, "-X", "utf8", "-B", str(ROOT / "build/_v549ab/lock.py"), argv[1] if len(argv) > 1 else "st"])
        return 0
    if op == "unlock":
        import subprocess
        subprocess.call([sys.executable, "-X", "utf8", "-B", str(ROOT / "build/_v549ab/lock.py"), "rel"])
        return 0
    if op == "up":
        sh("mkdir -p %s" % REM2, 60, echo=False)
        put(HERE / "gen_msp.py", "gen_msp.py")
        sh("mv %s/gen_msp.py.p000 %s/gen_msp.py" % (REM2, REM2), 60)
        sh("md5sum %s/gen_msp.py" % REM2, 60)
        return 0
    if op == "genall":
        sh("mkdir -p %s" % REM2, 60, echo=False)
        put(HERE / "gen_all.sh", "gen_all.sh")
        sh("mv %s/gen_all.sh.p000 %s/gen_all.sh" % (REM2, REM2), 60)
        sh("cd %s && setsid nohup bash gen_all.sh > /tmp/genall.log 2>&1 < /dev/null & echo LAUNCHED" % REM2, 60)
        return 0
    if op == "genlog":
        sh("cat /tmp/genall.log", 60)
        return 0
    if op == "gen":
        tag = argv[1]
        out = sh("cd %s && python3 %s/gen_msp.py fx_%s %s" % (REM, REM2, tag, " ".join(argv[2:])), 900)
        for ln in out.splitlines():
            if ln.startswith("MSP "):
                d = dict(kv.split("=", 1) for kv in ln.split()[1:])
                with (HERE / "blocks.tsv").open("a", encoding="utf-8") as f:
                    f.write("%s\t%s\t%s\t%s\t%s\t%s\t%s\n" % (tag, d.get("m"), d.get("K"), d.get("n"), d.get("D"),
                                                              d.get("blocks"), d.get("empty")))
        return 0
    if op == "run":
        fx = argv[1]
        if fx.startswith("fx_"):
            fx = fx[3:]
        reps = argv[2] if len(argv) > 2 else "20"
        out = sh("bash %s/ab2.sh run5 v574 %s v574 %s" % (REM, fx, reps), 900)
        mm = re.search(r"TIMING n=(\d+) kernel_us median=([\d.]+) min=([\d.]+) mean=([\d.]+) max=([\d.]+)", out)
        ver = re.search(r"verify=(\w+) mismatches=(\d+)/(\d+)", out)
        if mm:
            with TSV.open("a", encoding="utf-8") as f:
                f.write("%s\t%s\t%s\t%s\t%s\t%s\n" % (fx, mm.group(1), mm.group(2), mm.group(3), mm.group(4),
                                                      ver.group(1) if ver else "?"))
            print("  ==> %-10s median=%s us  (%s)" % (fx, mm.group(2), ver.group(1) if ver else "?"))
        return 0
    if op == "suite":
        reps = argv[1] if len(argv) > 1 else "20"
        for (tag, m, K, n, D, r, dt) in SUITE:
            sh("cd %s && python3 %s/gen_msp.py fx_%s %d %d %d %d %s %s" % (REM, REM2, tag, m, K, n, D, r, dt), 900)
        for (tag, *_rest) in SUITE:
            main(["run", tag, reps])
        main(["run", "c4like", reps])
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
