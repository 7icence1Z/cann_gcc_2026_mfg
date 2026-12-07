# -*- coding: utf-8 -*-
"""Fetch explicit paths from a repo into raw dir. Usage: fetch_paths.py platform:owner/repo ref p1 p2 ..."""
import json, os, sys, time, urllib.parse, urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
UA = {"User-Agent": "Mozilla/5.0"}
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "raw")


def get(url, tries=5, timeout=90):
    last = None
    for i in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(12.0 * (i + 1))
                continue
            raise
        except Exception as e:
            last = e
            time.sleep(2.0 * (i + 1))
    raise last


def main():
    spec, ref = sys.argv[1], sys.argv[2]
    platform, pair = spec.split(":", 1)
    owner, repo = pair.split("/", 1)
    dst = os.path.join(ROOT, f"{platform}__{owner}__{repo}")
    for path in sys.argv[3:]:
        p = os.path.join(dst, path.replace("/", os.sep))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if platform == "gitcode":
            url = f"https://raw.gitcode.com/{owner}/{repo}/raw/{ref}/{urllib.parse.quote(path)}"
        else:
            url = f"https://raw.githubusercontent.com/{owner}/{repo}/{ref}/{urllib.parse.quote(path)}"
        try:
            b = get(url)
        except Exception as e:
            print("ERR", path, str(e)[:70])
            continue
        with open(p, "wb") as f:
            f.write(b)
        print("OK", path, len(b))
        time.sleep(0.5)


if __name__ == "__main__":
    main()
