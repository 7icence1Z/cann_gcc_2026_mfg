"""goldenheist 只读探针：GET-only，串行，请求间隔 >= 0.7s。

用法：
    python build/goldenheist/probe.py            # 跑 paths.txt 里的全部路径
    python build/goldenheist/probe.py --only 1,3 # 只跑第 1、3 条

产出：
    build/goldenheist/probes.tsv     每行 path / code / ctype / bytes / server / head300
    build/goldenheist/raw/<idx>.txt  响应体原文（二进制/文本原样）
不打印、不落盘 cookie。
"""
import argparse
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request

BASE = "https://cannjudge.cn"
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DELAY = 0.7


def cookie():
    raw = os.environ.get("CANNJUDGE_AUTH", "").strip()
    if not raw:
        p = os.path.join(ROOT, ".secret", "auth.txt")
        with open(p, encoding="utf-8-sig") as f:
            raw = f.read().strip()
    if raw.lower().startswith("cookie:"):
        raw = raw.split(":", 1)[1].strip()
    if "=" not in raw:
        raw = "cannjudge_auth=" + raw
    return raw


def one(path):
    url = BASE + path
    headers = {
        "Cookie": cookie(),
        "Accept": "application/json, text/plain, */*",
        "User-Agent": "Mozilla/5.0 (goldenheist read-only probe)",
        "Referer": BASE + "/public/gcc_2026_mfg",
    }
    req = urllib.request.Request(url, headers=headers, method="GET")
    ctx = ssl.create_default_context()
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=40, context=ctx) as r:
            body = r.read()
            code = r.status
            hdr = r.headers
    except urllib.error.HTTPError as e:
        body = e.read()
        code = e.code
        hdr = e.headers
    except Exception as e:  # noqa: BLE001
        return dict(path=path, code=-1, ctype="", bytes=0, server="", head=str(e)[:300], dt=0)
    dt = time.time() - t0
    ctype = hdr.get("Content-Type", "") if hdr else ""
    server = hdr.get("Server", "") if hdr else ""
    text = body.decode("utf-8", "replace")
    return dict(path=path, code=code, ctype=ctype, bytes=len(body), server=server,
                head=text[:300].replace("\n", "\\n").replace("\t", " "), dt=round(dt, 2), body=body)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--file", default="paths.txt")
    ap.add_argument("--tag", default="")
    args = ap.parse_args()
    paths = [ln.strip() for ln in open(os.path.join(HERE, args.file), encoding="utf-8")
             if ln.strip() and not ln.startswith("#")]
    if args.only:
        keep = {int(x) for x in args.only.split(",")}
        paths = [(i + 1, p) for i, p in enumerate(paths) if (i + 1) in keep]
    else:
        paths = list(enumerate(paths, 1))
    os.makedirs(os.path.join(HERE, "raw"), exist_ok=True)
    rows = []
    for idx, path in paths:
        r = one(path)
        body = r.pop("body", b"")
        with open(os.path.join(HERE, "raw", f"{args.tag}{idx:02d}.bin"), "wb") as f:
            f.write(body)
        rows.append(r)
        print(f"[{idx:02d}] {r['code']} {r['bytes']:7d} {r['dt']:5.2f}s {path}")
        if r["code"] == 200:
            print("      " + r["head"][:220])
        time.sleep(DELAY)
    with open(os.path.join(HERE, f"probes{args.tag}.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("idx\tpath\tcode\tbytes\tctype\tserver\thead300\n")
        for i, r in enumerate(rows, 1):
            f.write(f"{i}\t{r['path']}\t{r['code']}\t{r['bytes']}\t{r['ctype']}\t{r['server']}\t{r['head']}\n")
    print("写入 build/goldenheist/probes.tsv")


if __name__ == "__main__":
    main()
