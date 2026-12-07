# -*- coding: utf-8 -*-
"""把本地 `build/route_bd/fx/*` 推到远端，**统一 gzip 传输 + 远端解压 + md5 核对**。

为什么不直接 `put_bytes`：`ref.bin`（38 400 B）这一档会被网关回 HTTP 500（返回的是 403 页面），
同一路径的 10 240 B 文件却能过 ⇒ 与大小/字节分布有关。`route_v562` 的 `pkg.tar.gz` 通道是通的，
所以这里一律 gzip 后再传，远端 `gzip -df` 解开，再用 md5 对账。
"""
import gzip
import hashlib
import io
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

RD = "/workspace/dsh/route_bd/fx"
LOCAL = ROOT / "build" / "route_bd" / "fx"


def push(local: Path, remote: str, tries: int = 3) -> bool:
    raw = local.read_bytes()
    md5 = hashlib.md5(raw).hexdigest().upper()
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
        gz.write(raw)
    blob = buf.getvalue()
    for k in range(tries):
        _devlab.sh("rm -f %s.p* %s.gz >/dev/null 2>&1" % (remote, remote))
        try:
            _devlab.put_bytes(blob, remote + ".gz")
            r = _devlab.sh("gzip -df %s.gz && md5sum %s | cut -d' ' -f1" % (remote, remote))
        except Exception as exc:  # noqa: BLE001
            print("  try%d 异常 %s: %s" % (k + 1, local.name, str(exc)[:90]), flush=True)
            time.sleep(2)
            continue
        got = (r.get("out") or "").strip().upper()
        if got == md5:
            return True
        print("  try%d md5 不符 %s 远端=%s(%s) 本地=%s"
              % (k + 1, local.name, got[:10], (r.get("err") or "")[:40], md5[:10]), flush=True)
        time.sleep(2)
    return False


def main():
    ok = True
    for d in sorted(p for p in LOCAL.iterdir() if p.is_dir()):
        _devlab.sh("mkdir -p %s/%s" % (RD, d.name))
        bad = []
        for f in sorted(p for p in d.iterdir() if p.is_file()):
            if not push(f, "%s/%s/%s" % (RD, d.name, f.name)):
                bad.append(f.name)
                ok = False
        print("%s %s" % (d.name, "ok" if not bad else "FAIL:" + ",".join(bad)), flush=True)
    r = _devlab.sh("ls -l %s/*/ref.bin | wc -l" % RD)
    print("ref.bin 个数: %s" % (r.get("out") or "").strip(), flush=True)
    print("ALL_OK=%s" % ok, flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
