# -*- coding: utf-8 -*-
"""GitCode downloader using contents API inline base64 (bypasses raw WAF).
Usage: gc_inline.py owner/repo [--ref main] [--only a,b] [--maxmb N]
"""
import base64, json, os, sys, time, urllib.parse, urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
      "Referer": "https://gitcode.com/"}
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "raw")
TEXT_EXT = {".md", ".txt", ".py", ".cpp", ".c", ".h", ".hpp", ".cc", ".json", ".yaml", ".yml",
            ".sh", ".toml", ".cmake", ".ini", ".cfg", ".asc", ".html", ".csv", ".js", ".ts"}
SKIP_DIR = {".git", "node_modules", "__pycache__", "third_party", "3rdparty", "tests"}


def get(url, tries=5, timeout=60):
    last = None
    for i in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (418, 429, 500, 502, 503, 504):
                time.sleep(8.0 * (i + 1))
                continue
            raise
        except Exception as e:
            last = e
            time.sleep(3.0 * (i + 1))
    raise last


def main():
    owner, repo = sys.argv[1].split("/", 1)
    ref, only, maxmb = "main", None, 12.0
    a = sys.argv[2:]
    for i, x in enumerate(a):
        if x == "--ref":
            ref = a[i + 1]
        elif x == "--only":
            only = a[i + 1].split(",")
        elif x == "--maxmb":
            maxmb = float(a[i + 1])
    dst = os.path.join(ROOT, f"gitcode__{owner}__{repo}")
    kept = total = 0
    man = []

    def walk(path):
        nonlocal kept, total
        u = f"https://gitcode.com/api/v5/repos/{owner}/{repo}/contents/{urllib.parse.quote(path)}?ref={ref}"
        items = json.loads(get(u))
        for it in items:
            if it["type"] == "dir":
                if it["name"] in SKIP_DIR:
                    continue
                walk(it["path"])
            elif it["type"] == "file":
                p = it["path"]
                ext = os.path.splitext(p)[1].lower()
                if ext and ext not in TEXT_EXT:
                    continue
                if only and not any(s in p for s in only):
                    continue
                fp = os.path.join(dst, p.replace("/", os.sep))
                os.makedirs(os.path.dirname(fp), exist_ok=True)
                if os.path.exists(fp) and os.path.getsize(fp) > 0:
                    kept += 1
                    man.append({"path": p, "cached": os.path.getsize(fp)})
                    continue
                if total > maxmb * 1_000_000:
                    man.append({"path": p, "skipped": "budget"})
                    continue
                try:
                    d = json.loads(get(f"https://gitcode.com/api/v5/repos/{owner}/{repo}/contents/"
                                       f"{urllib.parse.quote(p)}?ref={ref}"))
                    b = base64.b64decode(d["content"])
                except Exception as e:
                    man.append({"path": p, "err": str(e)[:70]})
                    print("  ERR", p, str(e)[:60])
                    continue
                with open(fp, "wb") as f:
                    f.write(b)
                kept += 1
                total += len(b)
                man.append({"path": p, "bytes": len(b)})
                print(f"  + {p} ({len(b)} B)")
                time.sleep(0.25)
            time.sleep(0.15)

    walk("")
    with open(os.path.join(dst, "_MANIFEST.json"), "w", encoding="utf-8") as f:
        json.dump({"ref": ref, "kept": kept, "bytes": total, "items": man}, f, ensure_ascii=False, indent=1)
    print(f"DONE {owner}/{repo} kept={kept} bytes={total}")


if __name__ == "__main__":
    main()
