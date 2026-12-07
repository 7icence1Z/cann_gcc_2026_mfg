# -*- coding: utf-8 -*-
"""Download repo text files (read-only mirror) into build/gh-mine2/raw/.
Usage: python download.py <platform:owner/repo> [--ref REF] [--maxmb N] [--only substr]
"""
import json, os, sys, time, urllib.parse, urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "raw")
TEXT_EXT = {".md", ".txt", ".py", ".cpp", ".c", ".h", ".hpp", ".cc", ".json", ".yaml", ".yml",
            ".sh", ".toml", ".cmake", ".ini", ".cfg", ".asc", ".html", ".csv", ".gitignore",
            ".clang-format", ".bat", ".ps1", ".js", ".ts", ".mjs", ".json5", ".in", ".temp", ".sql"}
SKIP_DIR = {".git", "node_modules", "__pycache__", ".venv", "dist", "build", "third_party", "3rdparty"}


def get(url, timeout=60, tries=5):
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


def gc_tree(owner, repo, ref):
    """GitCode: recursive contents listing -> [(path,size,download_url)]"""
    out = []

    def walk(path):
        u = f"https://gitcode.com/api/v5/repos/{owner}/{repo}/contents/{urllib.parse.quote(path)}"
        if ref:
            u += f"?ref={ref}"
        for it in json.loads(get(u)):
            if it["type"] == "dir":
                if it["name"] in SKIP_DIR:
                    continue
                walk(it["path"])
            elif it["type"] == "file":
                out.append((it["path"], it.get("size") or 0, it.get("download_url")))
    walk("")
    return out


def gh_tree(owner, repo, ref):
    """GitHub: try API tree, fall back to jsDelivr flat listing."""
    try:
        d = json.loads(get(f"https://api.github.com/repos/{owner}/{repo}/git/trees/{ref}?recursive=1", 30))
        if "tree" in d:
            return [(x["path"], x.get("size") or 0,
                     f"https://raw.githubusercontent.com/{owner}/{repo}/{ref}/{urllib.parse.quote(x['path'])}")
                    for x in d["tree"] if x["type"] == "blob"]
    except Exception as e:
        print("  gh api tree failed:", str(e)[:80])
    d = json.loads(get(f"https://data.jsdelivr.com/v1/packages/gh/{owner}/{repo}@{ref}?structure=flat", 40))
    return [(f["name"].lstrip("/"), f.get("size") or 0,
             f"https://cdn.jsdelivr.net/gh/{owner}/{repo}@{ref}/{urllib.parse.quote(f['name'].lstrip('/'))}")
            for f in d.get("files", [])]


def main():
    spec = sys.argv[1]
    platform, pair = spec.split(":", 1)
    owner, repo = pair.split("/", 1)
    ref = None
    maxmb = 6.0
    only = None
    a = sys.argv[2:]
    for i, x in enumerate(a):
        if x == "--ref":
            ref = a[i + 1]
        elif x == "--maxmb":
            maxmb = float(a[i + 1])
        elif x == "--only":
            only = a[i + 1]
    if ref is None:
        ref = "main" if platform == "github" and owner in ("KuaaMU",) else "main"
    files = gc_tree(owner, repo, ref) if platform == "gitcode" else gh_tree(owner, repo, ref)
    dst = os.path.join(ROOT, f"{platform}__{owner}__{repo}")
    os.makedirs(dst, exist_ok=True)
    total = 0
    kept = 0
    man = []
    for path, size, url in files:
        ext = os.path.splitext(path)[1].lower()
        name = os.path.basename(path)
        if name in ("LICENSE", "COPYING"):
            continue
        if ext not in TEXT_EXT and name not in (".gitignore",):
            continue
        if only and not any(s in path for s in only.split(",")):
            continue
        if size and size > 1_500_000:
            man.append({"path": path, "size": size, "skipped": "too_large"})
            continue
        if total > maxmb * 1_000_000:
            man.append({"path": path, "size": size, "skipped": "budget"})
            continue
        p = os.path.join(dst, path.replace("/", os.sep))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if os.path.exists(p) and os.path.getsize(p) > 0:
            kept += 1
            man.append({"path": path, "bytes": os.path.getsize(p), "cached": True})
            continue
        urls = [url]
        if "raw.githubusercontent.com" in url:
            urls.append(url.replace("https://raw.githubusercontent.com/", "https://cdn.jsdelivr.net/gh/").replace(
                "/" + ref + "/", "@" + ref + "/", 1))
        try:
            b = None
            for u in urls:
                try:
                    b = get(u, 90)
                    break
                except Exception:
                    continue
            if b is None:
                raise RuntimeError("all urls failed")
        except Exception as e:
            man.append({"path": path, "err": str(e)[:80]})
            print("  ERR", path, str(e)[:60])
            continue
        with open(p, "wb") as f:
            f.write(b)
        total += len(b)
        kept += 1
        man.append({"path": path, "bytes": len(b)})
        print(f"  + {path} ({len(b)} B)")
        time.sleep(0.12)
    with open(os.path.join(dst, "_MANIFEST.json"), "w", encoding="utf-8") as f:
        json.dump({"spec": spec, "ref": ref, "files": len(files), "kept": kept, "bytes": total, "items": man},
                  f, ensure_ascii=False, indent=1)
    print(f"DONE {spec} kept={kept} bytes={total} dst={dst}")


if __name__ == "__main__":
    main()

