#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fetch a URL with status reporting; save body under build/solhunt/raw/<name>."""
import io
import os
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(ROOT, "build", "solhunt", "raw")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")


def fetch(url, name, accept="*/*"):
    os.makedirs(RAW, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept,
                                               "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            b = r.read()
            st, ct = r.status, r.headers.get("content-type")
    except urllib.error.HTTPError as e:
        b = e.read() if hasattr(e, "read") else b""
        st, ct = e.code, e.headers.get("content-type") if e.headers else None
    except Exception as e:  # noqa
        print("FAIL %-70s %r" % (url, e))
        return None
    p = os.path.join(RAW, name)
    with io.open(p, "wb") as f:
        f.write(b)
    print("HTTP %-3s %-9s %7d B  %s -> %s" % (st, (ct or "")[:9], len(b), url, name))
    return b


if __name__ == "__main__":
    pairs = []
    for a in sys.argv[1:]:
        url, _, name = a.partition("|")
        pairs.append((url, name or os.path.basename(url).replace("?", "_") or "out.bin"))
    for url, name in pairs:
        b = fetch(url, name)
        if b and len(b) < 4000:
            try:
                print("   ----\n" + b.decode("utf-8", "replace")[:1500] + "\n   ----")
            except Exception:
                pass
