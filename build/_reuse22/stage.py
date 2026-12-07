# -*- coding: utf-8 -*-
"""stage.py —— 复用/缓存判别实验（dot H2）的本地驱动 + 共享机锁。

锁纪律（用户硬要求）：任何 up / build / poll / run 之前，用 os.open(..., O_CREAT|O_EXCL)
原子创建 build\\.devlab_lock；失败就 sleep(30) 重试；poll 结束后 os.remove。

    python -X utf8 -B build/_reuse22/stage.py gen
    python -X utf8 -B build/_reuse22/stage.py up
    python -X utf8 -B build/_reuse22/stage.py build          # 自带 lock + 轮询
    python -X utf8 -B build/_reuse22/stage.py drv
    python -X utf8 -B build/_reuse22/stage.py run <driver_r 参数...>
    python -X utf8 -B build/_reuse22/stage.py sh "<cmd>" [timeout]
    python -X utf8 -B build/_reuse22/stage.py lockstat
"""
import gzip
import hashlib
import os
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
PKG = ROOT / "ops/radius/v511-f2cast"
R = "/workspace/dsh/r22"
LOCK = ROOT / "build" / ".devlab_lock"
CHUNK = 10000

PKG_FILES = [
    "CMakeLists.txt", "op_host/CMakeLists.txt", "op_host/radius.cpp",
    "op_kernel/CMakeLists.txt", "op_kernel/radius.cpp",
    "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h",
]
FX = ["a1", "a2", "b1", "b2"]
FXFILES = ["x.bin", "y.bin", "ptrx.bin", "ptry.bin", "ref.bin", "meta.txt"]
SHAPES = {
    "a1": "75 32 1024 3 1 1 fp32",   # c1 型：单批 D=3 fp32（语义在 n<=1024… 这里 1025 见 NOTES）
    "a2": "75 32 256 3 1 1 fp32",    # 换 shape 目标（4x 小）
    "b1": "20 16 1024 2 2 2 fp32",   # c2 型：多批 D=2 fp32
    "b2": "20 16 512 2 2 2 fp32",    # 换 shape 目标
}


class Lock:
    def acquire(self, why):
        n = 0
        while True:
            try:
                fd = os.open(str(LOCK), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, ("pid=%d %s why=%s\n" % (
                    os.getpid(), time.strftime("%Y-%m-%d %H:%M:%S"), why)).encode())
                os.close(fd)
                print("[lock] acquired -> %s" % why)
                return
            except FileExistsError:
                n += 1
                if n == 1 or n % 10 == 0:
                    try:
                        holder = LOCK.read_text(encoding="utf-8", errors="replace").strip()
                    except OSError:
                        holder = "?"
                    print("[lock] busy (%s) attempt=%d, sleep 30s" % (holder, n))
                time.sleep(30)

    def release(self):
        try:
            os.remove(str(LOCK))
            print("[lock] released")
        except FileNotFoundError:
            pass


def sh(cmd, timeout=300):
    r = _devlab.sh(cmd, timeout=timeout)
    out = r.get("out", "")
    if out.strip():
        print(out.strip())
    if r.get("err"):
        print("--stderr--", r["err"][:600])
    return r


def put_gz(remote_rel, path):
    raw = pathlib.Path(path).read_bytes()
    if pathlib.Path(path).suffix in (".cpp", ".h", ".sh", ".txt"):
        raw = raw.replace(b"\r\n", b"\n")
    gz = gzip.compress(raw, 9)
    rel = remote_rel + ".gz"
    key = rel.replace("/", "_")
    n = 0
    for off in range(0, len(gz), CHUNK):
        rr = _devlab.put_bytes(gz[off:off + CHUNK], "%s/up/%s.p%03d" % (R, key, n))
        if "err" in rr:
            raise RuntimeError("put %s failed: %s" % (key, rr["err"]))
        n += 1
    print("  %-40s %8d B -> gz %6d / %d chunk(s)  md5=%s"
          % (remote_rel, len(raw), len(gz), n, hashlib.md5(raw).hexdigest()))
    return rel


def main(argv):
    op = argv[0] if argv else "lockstat"
    if op == "gen":
        (HERE / "fx").mkdir(parents=True, exist_ok=True)
        for name in FX:
            args = [sys.executable, "-X", "utf8", "-B",
                    str(ROOT / "build/_v549ab/gen_fx2.py"), str(HERE / "fx" / name)] + SHAPES[name].split()
            print("== %s : %s" % (name, " ".join(SHAPES[name].split())))
            subprocess.run(args, check=True)
        return 0

    if op == "lockstat":
        if LOCK.exists():
            age = time.time() - LOCK.stat().st_mtime
            print("LOCK HELD age=%.0fs %s" % (age, LOCK.read_text(encoding="utf-8", errors="replace").strip()))
        else:
            print("lock free")
        return 0

    lk = Lock()
    if op == "up":
        lk.acquire("upload pkg+driver+fixtures")
        try:
            sh("mkdir -p %s/up %s/harness %s/proj/op_host %s/proj/op_kernel %s/logs" % (R, R, R, R, R))
            for d in FX:
                sh("mkdir -p %s/fx/%s" % (R, d), timeout=60)
            rels = []
            for rel in PKG_FILES:
                rels.append(put_gz("proj/" + rel, PKG / rel))
            for rel, p in (("harness/driver_r.cpp", HERE / "driver_r.cpp"),
                           ("reuse.sh", HERE / "reuse.sh")):
                rels.append(put_gz(rel, p))
            for d in FX:
                for f in FXFILES:
                    rels.append(put_gz("fx/%s/%s" % (d, f), HERE / "fx" / d / f))
            # 先裸命令把 reuse.sh 解出来（否则下面的 pack 没有脚本可调）
            sh("cat %s/up/reuse.sh.gz.p000 > %s/reuse.sh.gz" % (R, R), timeout=60)
            sh("gunzip -f %s/reuse.sh.gz" % R, timeout=60)
            for rel in rels:
                sh("bash %s/reuse.sh pack %s" % (R, rel), timeout=120)
            print("uploaded %d files" % len(rels))
        finally:
            lk.release()
        return 0

    if op == "updrv":
        lk.acquire("re-upload driver_r")
        try:
            rel = put_gz("harness/driver_r.cpp", HERE / "driver_r.cpp")
            sh("bash %s/reuse.sh pack %s" % (R, rel), timeout=120)
        finally:
            lk.release()
        return 0

    if op == "all":
        # 一次拿锁跑完 build + 编译 + 全部 run：① 少抢锁 ② 计时期间机器是静的
        runs = [
            ("cold_a1", "cold 75 32 1024 3 0.097699 1 %s/fx/a1 fp32" % R),
            ("seq_a1", "seq 75 32 1024 3 0.097699 50 %s/fx/a1 fp32 1 1 256 %s/fx/a2 0.155088" % (R, R)),
            ("cold_a1b", "cold 75 32 1024 3 0.097699 1 %s/fx/a1 fp32" % R),
            ("cold_b1", "cold 20 16 1024 2 0.035262 1 %s/fx/b1 fp32 2 2" % R),
            ("seq_b1", "seq 20 16 1024 2 0.035262 50 %s/fx/b1 fp32 2 2 512 %s/fx/b2 0.049868" % (R, R)),
            ("cold_b1b", "cold 20 16 1024 2 0.035262 1 %s/fx/b1 fp32 2 2" % R),
        ]
        lk.acquire("build + drv + %d runs" % len(runs))
        try:
            rel = put_gz("harness/driver_r.cpp", HERE / "driver_r.cpp")
            sh("bash %s/reuse.sh pack %s" % (R, rel), timeout=120)
            sh("bash %s/reuse.sh build" % R, timeout=120)
            t0 = time.time()
            while True:
                time.sleep(20)
                r = _devlab.sh("bash %s/reuse.sh status" % R, timeout=90)
                out = r.get("out", "")
                if "mark=1" in out or "BUILD DONE" in out:
                    print("[build] done after %ds" % (time.time() - t0))
                    print(out.strip())
                    break
                if time.time() - t0 > 900:
                    print("POLL TIMEOUT 900s\n" + out.strip())
                    return 1
                print("[poll %3ds] %s" % (time.time() - t0, out.strip().replace("\n", " | ")[:180]))
            sh("bash %s/reuse.sh drv" % R, timeout=300)
            for tag, args in runs:
                print("\n######## RUN %s : %s" % (tag, args))
                r = sh("bash %s/reuse.sh run %s" % (R, args), timeout=900)
                (HERE / ("run_%s.txt" % tag)).write_text(r.get("out", ""), encoding="utf-8")
            print("\n[all done] files: run_*.txt")
        finally:
            lk.release()
        return 0

    if op == "proof":
        # 只重编驱动 + 重跑两条 seq（不重编算子包），拿"地址/形状切换真的生效"的证明
        runs = [
            ("proof_a1", "seq 75 32 1024 3 0.097699 50 %s/fx/a1 fp32 1 1 256 %s/fx/a2 0.155088" % (R, R)),
            ("proof_b1", "seq 20 16 1024 2 0.035262 50 %s/fx/b1 fp32 2 2 512 %s/fx/b2 0.049868" % (R, R)),
        ]
        lk.acquire("recompile driver_r + 2 proof runs")
        try:
            rel = put_gz("harness/driver_r.cpp", HERE / "driver_r.cpp")
            sh("bash %s/reuse.sh pack %s" % (R, rel), timeout=120)
            sh("bash %s/reuse.sh drv" % R, timeout=300)
            for tag, args in runs:
                print("\n######## RUN %s" % tag)
                r = sh("bash %s/reuse.sh run %s" % (R, args), timeout=900)
                (HERE / ("run_%s.txt" % tag)).write_text(r.get("out", ""), encoding="utf-8")
        finally:
            lk.release()
        return 0

    if op == "pack":
        lk.acquire("pack uploads")
        try:
            if not list((HERE / "fx").glob("a1/*.bin")):
                print("!! 本地没有 fixture，先跑 gen")
                return 2
            rels = ["proj/" + rel + ".gz" for rel in PKG_FILES]
            rels += ["harness/driver_r.cpp.gz", "reuse.sh.gz"]
            for d in FX:
                for f in FXFILES:
                    rels.append("fx/%s/%s.gz" % (d, f))
            if not pathlib.Path(str(HERE / "fx/a1/x.bin")).exists():
                print("!! 本地没有 fixture，先跑 gen")
                return 2
            sh("cat %s/up/reuse.sh.gz.p000 > %s/reuse.sh.gz" % (R, R), timeout=60)
            sh("gunzip -f %s/reuse.sh.gz" % R, timeout=60)
            for rel in rels:
                sh("bash %s/reuse.sh pack %s" % (R, rel), timeout=120)
        finally:
            lk.release()
        return 0

    if op == "build":
        lk.acquire("build+install v511 + poll")
        try:
            sh("bash %s/reuse.sh build" % R, timeout=120)
            t0 = time.time()
            while True:
                time.sleep(20)
                r = _devlab.sh("bash %s/reuse.sh status" % R, timeout=90)
                out = r.get("out", "")
                if "mark=1" in out or "BUILD DONE" in out:
                    print(out.strip())
                    break
                if time.time() - t0 > 900:
                    print("POLL TIMEOUT 900s")
                    print(out.strip())
                    return 1
                print("[poll %3ds] %s" % (time.time() - t0, out.strip().replace("\n", " | ")[:200]))
            print("=== outer tail ===")
            sh("tail -40 %s/logs/outer.log" % R, timeout=60)
        finally:
            lk.release()
        return 0

    if op == "drv":
        lk.acquire("compile driver_r")
        try:
            sh("bash %s/reuse.sh drv" % R, timeout=300)
        finally:
            lk.release()
        return 0

    if op == "run":
        lk.acquire("run driver_r %s" % " ".join(argv[1:6]))
        try:
            r = sh("bash %s/reuse.sh run %s" % (R, " ".join(argv[1:])), timeout=900)
            open(str(HERE / "last_run.txt"), "w", encoding="utf-8").write(r.get("out", ""))
        finally:
            lk.release()
        return 0

    if op == "sh":
        lk.acquire("sh")
        try:
            sh(argv[1], timeout=int(argv[2]) if len(argv) > 2 else 120)
        finally:
            lk.release()
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
