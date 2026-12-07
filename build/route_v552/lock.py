"""Local devlab channel lock + thin remote helpers for the v552 experiment.

Protocol (from the task order, verbatim):
    acquire  build/.devlab_lock   with os.O_CREAT|os.O_EXCL   (Python, atomic)
    on failure sleep(30) and retry
    release (unlink) after the poll step

Every remote `up` / `build` / `poll` action must run with this lock held, so the
shared container is never driven by two of our agents at once.  The container's
own NPU timing lock (`/workspace/dsh/bin/npu.sh`, mkdir mutex) is taken *inside*
long-running remote scripts in addition to this one.

Usage from other scripts:
    import lock
    with lock.held("v552-survey"):
        lock.sh("ls /workspace/dsh")
"""
import contextlib
import os
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
LOCK = ROOT / "build" / ".devlab_lock"
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402


def acquire(tag="?", poll=30.0, max_wait=6 * 3600):
    t0 = time.time()
    n = 0
    while True:
        try:
            fd = os.open(str(LOCK), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            n += 1
            age = ""
            try:
                age = " age=%.0fs" % (time.time() - LOCK.stat().st_mtime)
            except OSError:
                pass
            if n == 1 or n % 10 == 0:
                print("[lock] busy%s (try=%d, waited=%.0fs) %s" % (age, n, time.time() - t0, tag),
                      flush=True)
            if time.time() - t0 > max_wait:
                raise TimeoutError("devlab lock not acquired in %ds" % max_wait)
            time.sleep(poll)
            continue
        os.write(fd, ("pid=%d tag=%s at=%s\n" % (os.getpid(), tag,
                                                 time.strftime("%Y-%m-%d %H:%M:%S"))).encode())
        os.close(fd)
        print("[lock] ACQUIRED tag=%s waited=%.0fs" % (tag, time.time() - t0), flush=True)
        return


def release():
    try:
        os.unlink(str(LOCK))
        print("[lock] released", flush=True)
    except FileNotFoundError:
        pass


@contextlib.contextmanager
def held(tag="?"):
    acquire(tag)
    try:
        yield
    finally:
        release()


def sh(cmd, timeout=900):
    res = _devlab.sh(cmd, timeout=timeout)
    return res


def run(cmd, timeout=900, echo=True):
    res = sh(cmd, timeout=timeout)
    if echo:
        if res.get("out"):
            print(res["out"], end="" if res["out"].endswith("\n") else "\n")
        if res.get("err"):
            print("----- stderr -----")
            print(res["err"], end="" if res["err"].endswith("\n") else "\n")
        print("----- rc=%s -----" % res.get("rc"))
    return res


def run_script_text(text, name, timeout=900, echo=True):
    import gzip
    import io
    remote_gz = "/workspace/dsh/scripts/%s.gz" % name
    remote = "/workspace/dsh/scripts/%s" % name
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
        gz.write(text.encode("utf-8"))
    up = _devlab.put_bytes(buf.getvalue(), remote_gz)
    if "err" in up:
        raise RuntimeError("upload failed: %s" % up["err"])
    un = _devlab.sh("gunzip -f %s" % remote_gz, timeout=60)
    if un.get("rc") != 0:
        raise RuntimeError("gunzip failed: %s" % un.get("err"))
    return run("bash %s" % remote, timeout=timeout, echo=echo)


def run_script(path, timeout=900, echo=True):
    p = pathlib.Path(path)
    return run_script_text(p.read_text(encoding="utf-8"), p.name, timeout=timeout, echo=echo)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) > 1 and sys.argv[1] == "release":
        release()
    elif len(sys.argv) > 1 and sys.argv[1] == "status":
        print("exists" if LOCK.exists() else "free")
        if LOCK.exists():
            print(LOCK.read_text(encoding="utf-8", errors="replace"))
