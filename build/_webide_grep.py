"""Fetch one JS asset from the HiDevLab CDN and grep it for proxy/token plumbing.

Usage:
    python -B build/_webide_grep.py <url> [needle ...]
"""
import re
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = ROOT / "build" / "_webide_js"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36"
)

DEFAULT_NEEDLES = [
    "/proxy/",
    "proxy",
    "token",
    "ticket",
    "devEnvId",
    "hidevlabgatewayservice",
    "openIde",
    "webIde",
    "9508",
    "iframe",
    "url",
]


def main(argv):
    if not argv:
        sys.exit(__doc__)
    url = argv[0]
    needles = argv[1:] or DEFAULT_NEEDLES
    import requests

    CACHE.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9._-]", "_", url.split("/")[-1]) or "x.js"
    dst = CACHE / name
    if dst.exists():
        body = dst.read_text(encoding="utf-8", errors="replace")
        print("=== %s (cache, %d B) ===" % (name, len(body)))
    else:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=40)
        body = r.text
        dst.write_text(body, encoding="utf-8", errors="replace")
        print("=== %s (http %d, %d B) ===" % (name, r.status_code, len(body)))

    # 1) every gateway service path literal
    paths = sorted(set(re.findall(r'["\'](/hidevlabgatewayservice[^"\']{0,140})["\']', body)))
    if paths:
        print("\n--- gateway paths (%d) ---" % len(paths))
        for p in paths:
            print("  " + p)

    # 2) every other absolute api-ish literal
    apis = sorted(set(re.findall(r'["\'](/[a-zA-Z0-9_./:-]{8,120})["\']', body)))
    apis = [a for a in apis if not a.startswith("/hidevlabgatewayservice") and not a.startswith("/assets")]
    if apis:
        print("\n--- other literals (%d) ---" % len(apis))
        for a in apis[:60]:
            print("  " + a)

    # 3) needle contexts
    for needle in needles:
        hits = [m for m in re.finditer(re.escape(needle), body)]
        if not hits:
            continue
        print("\n--- [%s] %d hits ---" % (needle, len(hits)))
        for m in hits[:12]:
            a = max(0, m.start() - 160)
            b = min(len(body), m.end() + 160)
            print("  ...%s..." % " ".join(body[a:b].split()))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
