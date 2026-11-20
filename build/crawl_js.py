# -*- coding: utf-8 -*-
"""递归抓取 http://cannjudge.cn/js/*.js 模块图, 抽取所有 /api/ 路由串与 api() 调用上下文。只读 GET。"""
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.request

BASE = "https://cannjudge.cn"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "build", "api", "js")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
CTX = ssl.create_default_context()


def cookie():
    p = os.path.join(ROOT, ".secret", "auth.txt")
    raw = os.environ.get("CANNJUDGE_AUTH", "").strip()
    if not raw and os.path.isfile(p):
        with open(p, encoding="utf-8-sig") as f:
            raw = f.read().strip()
    if raw.lower().startswith("cookie:"):
        raw = raw.split(":", 1)[1].strip()
    if "=" not in raw:
        raw = "cannjudge_auth=" + raw
    return raw


def get(path):
    url = BASE + path
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*", "Cookie": cookie()}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=40, context=CTX) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:  # noqa
        return -1, str(e).encode()


def main():
    os.makedirs(OUT, exist_ok=True)
    queue = ["/js/foundation.js", "/app.js"]
    seen = set()
    texts = {}
    while queue:
        p = queue.pop(0)
        if p in seen:
            continue
        seen.add(p)
        code, body = get(p)
        txt = body.decode("utf-8", "replace")
        if code == 200:
            rel = p.lstrip("/").replace("/", "__")
            open(os.path.join(OUT, rel), "w", encoding="utf-8", newline="\n").write(txt)
            texts[p] = txt
        print(f"[{code:>4}] {p} {len(txt)}B")
        for m in re.findall(r"""(?:from\s+|import\s*\(\s*)['"](\.{1,2}/[^'"]+)['"]""", txt):
            base = p.rsplit("/", 1)[0]
            parts = base.split("/") + m.split("/")
            stack = []
            for part in parts:
                if part in ("", "."):
                    continue
                if part == "..":
                    if stack:
                        stack.pop()
                else:
                    stack.append(part)
            q = "/" + "/".join(stack)
            if q.endswith(".js") and q not in seen:
                queue.append(q)
        # bare '/js/...' imports
        for m in re.findall(r"""['"](/js/[^'"]+\.js)['"]""", txt):
            if m not in seen:
                queue.append(m)

    routes = {}
    for p, txt in texts.items():
        for m in re.finditer(r"""api\s*\(\s*([`'"])(.*?)\1""", txt, re.S):
            routes.setdefault(m.group(2), set()).add(p)
        for m in re.finditer(r"""([`'"])(/api/[^`'"]*)\1""", txt):
            routes.setdefault(m.group(2), set()).add(p)

    print("\n=== /api/ strings ===")
    for r in sorted(routes):
        print(f"  {r:70s}  <- {', '.join(sorted(routes[r]))[:90]}")
    with open(os.path.join(OUT, "_routes.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({k: sorted(v) for k, v in routes.items()}, f, ensure_ascii=False, indent=1)
    print(f"\n{len(texts)} files -> {OUT}")


if __name__ == "__main__":
    main()
