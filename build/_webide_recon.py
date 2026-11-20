"""Recon the HiDevLab console SPA: find how /proxy/<port>/ is authorized.

Steps:
  1. GET the console page with the `sessionId` cookie, extract <script src> urls.
  2. Download each JS asset, grep for the strings that reveal the proxy auth flow
     (`/proxy/`, `devEnvId`, `ticket`, `token`, `hicomputing`, `9508`, ...).
  3. Print short context windows around every hit.

Usage:
    python -B build/_webide_recon.py
"""
import io
import re
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
COOKIE_FILE = ROOT / ".secret" / "webide_session.txt"
CACHE = ROOT / "build" / "_webide_js"

CONSOLE = "https://hidevlab.huawei.com/web-ide-console?devEnvId=2123632912856330240"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36"
)

NEEDLES = [
    "/proxy/",
    "devEnvId",
    "hicomputing",
    "online-sz01",
    "ticket",
    "getToken",
    "x-auth",
    "Authorization",
    "9508",
    "9500",
    "openIde",
    "web-ide",
]


def main():
    import requests

    cookie = COOKIE_FILE.read_text(encoding="utf-8").strip()
    CACHE.mkdir(parents=True, exist_ok=True)
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Cookie": cookie, "Accept-Language": "zh-CN,zh;q=0.9"})

    r = s.get(CONSOLE, timeout=25)
    html = r.text
    print("console: %d  %d B" % (r.status_code, len(html)))

    srcs = re.findall(r'<script[^>]+src=["\']([^"\']+)["\']', html)
    srcs += re.findall(r'<link[^>]+href=["\']([^"\']+\.js)["\']', html)
    seen, urls = set(), []
    for u in srcs:
        if u.startswith("//"):
            u = "https:" + u
        elif u.startswith("/"):
            u = "https://hidevlab.huawei.com" + u
        if u in seen:
            continue
        seen.add(u)
        urls.append(u)
    print("assets in html: %d" % len(urls))
    for u in urls:
        print("   ", u)

    # follow up to a few chunks; also try the conventional main bundles
    todo = list(urls)
    fetched = 0
    while todo and fetched < 12:
        u = todo.pop(0)
        name = re.sub(r"[^A-Za-z0-9._-]", "_", u.split("/")[-1]) or "x.js"
        dst = CACHE / name
        if dst.exists():
            body = dst.read_text(encoding="utf-8", errors="replace")
        else:
            try:
                rr = s.get(u, timeout=30)
            except Exception as exc:  # noqa: BLE001
                print("  !! %s  %s" % (u, exc))
                continue
            body = rr.text
            dst.write_text(body, encoding="utf-8", errors="replace")
        fetched += 1
        print("\n=== %s  (%d B, http %s) ===" % (name, len(body), "cache"))
        hits = 0
        for needle in NEEDLES:
            for m in re.finditer(re.escape(needle), body):
                a = max(0, m.start() - 110)
                b = min(len(body), m.end() + 110)
                snippet = " ".join(body[a:b].split())
                print("  [%s] ...%s..." % (needle, snippet))
                hits += 1
                if hits >= 40:
                    break
            if hits >= 40:
                break
        if not hits:
            print("  (no hits)")
        # enqueue lazy chunk names referenced by this file
        for m in re.finditer(r'["\']([A-Za-z0-9_./-]+\.js)["\']', body):
            cu = m.group(1)
            if cu.startswith("http"):
                full = cu
            elif cu.startswith("/"):
                full = "https://hidevlab.huawei.com" + cu
            else:
                continue
            if full not in seen:
                seen.add(full)
                todo.append(full)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
