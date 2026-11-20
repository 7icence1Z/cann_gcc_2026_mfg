"""Probe the HiDevLab web IDE with the browser session cookie.

Reads the cookie from .secret/webide_session.txt (gitignored) and prints a
compact status line per URL: HTTP code, content-type, byte length, Set-Cookie,
and the first N chars of the body.

Usage:
    python -B build/_probe_webide.py            # default URL set
    python -B build/_probe_webide.py <url> ...  # explicit URLs
"""
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent

COOKIE_FILE = ROOT / ".secret" / "webide_session.txt"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36"
)

DEFAULT_URLS = [
    "https://hidevlab.huawei.com/web-ide-console?devEnvId=2123632912856330240",
    "https://hidevlab.huawei.com/online-develop",
    "https://online-sz01.hicomputing.huawei.com/proxy/9508/",
    "https://online-sz01.hicomputing.huawei.com/proxy/9500/",
    "https://online-sz01.hicomputing.huawei.com/proxy/9501/",
]


def load_cookie():
    if not COOKIE_FILE.exists():
        sys.exit("missing %s" % COOKIE_FILE)
    raw = COOKIE_FILE.read_text(encoding="utf-8").strip()
    if not raw:
        sys.exit("empty cookie file")
    return raw


def probe(session, url, cookie):
    headers = {
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/json,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Cookie": cookie,
    }
    try:
        r = session.get(url, headers=headers, timeout=20, allow_redirects=True)
    except Exception as exc:  # noqa: BLE001 - probe should never crash
        print("%-72s EXC %s" % (url, type(exc).__name__ + ": " + str(exc)[:120]))
        return
    body = r.text
    sc = r.headers.get("Set-Cookie")
    print("%-72s %s ct=%s len=%d" % (url, r.status_code, r.headers.get("content-type", "-")[:40], len(body)))
    if r.history:
        print("    redirects: %s" % " -> ".join(str(h.status_code) for h in r.history))
    if sc:
        print("    set-cookie: %s" % sc[:160])
    snippet = " ".join(body.split())[:400]
    print("    body: %s" % snippet)


def main(argv):
    import requests

    cookie = load_cookie()
    urls = argv or DEFAULT_URLS
    with requests.Session() as s:
        for url in urls:
            probe(s, url, cookie)


if __name__ == "__main__":
    main(sys.argv[1:])
