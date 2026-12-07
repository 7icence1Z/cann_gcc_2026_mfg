#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Fetch GitHub repos (tree + selected files) into build/gh-mine1/_raw/.

Read-only w.r.t. the rest of the project: writes only under build/gh-mine1/.
Usage:
  python -B build/gh-mine1/fetch.py tree
  python -B build/gh-mine1/fetch.py files <repoKey> <listfile>
"""
import io
import json
import os
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(ROOT, "_raw")

REPOS = {
    "JustKernel": ("wuooo339", "JustKernel", "main"),
    "3yearsZ": ("3yearsZhuang", "dev-AscendC-3yearsZ", "main"),
    "cannbot": ("justforyou16007", "cannbot-skills", "master"),
    "collab": ("hongwei-2026", "cann-ascendc-ops-collab", "main"),
}

UA = {"User-Agent": "Mozilla/5.0 dsh-gh-mine1"}


def get(url, tries=4, timeout=40):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.2 * (i + 1))
    raise RuntimeError("GET failed %s: %s" % (url, last))


def cmd_tree():
    os.makedirs(RAW, exist_ok=True)
    meta = {}
    for key, (owner, repo, br) in REPOS.items():
        j = json.loads(get("https://api.github.com/repos/%s/%s" % (owner, repo)))
        meta[key] = {
            "owner": owner,
            "repo": repo,
            "branch": j.get("default_branch"),
            "pushed_at": j.get("pushed_at"),
            "size_kb": j.get("size"),
            "desc": j.get("description"),
            "html": j.get("html_url"),
        }
        br = j.get("default_branch") or br
        t = json.loads(
            get("https://api.github.com/repos/%s/%s/git/trees/%s?recursive=1" % (owner, repo, br))
        )
        blobs = [x for x in t["tree"] if x["type"] == "blob"]
        lines = ["%d\t%s" % (x.get("size", 0), x["path"]) for x in blobs]
        p = os.path.join(RAW, "_tree_%s.tsv" % key)
        with io.open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
        meta[key]["blobs"] = len(blobs)
        meta[key]["truncated"] = t.get("truncated")
        print("%-12s %-40s branch=%s blobs=%d" % (key, owner + "/" + repo, br, len(blobs)))
    with io.open(os.path.join(RAW, "_meta.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(meta, ensure_ascii=False, indent=1))
    print("saved", os.path.join(RAW, "_meta.json"))


def cmd_files(key, listfile):
    owner, repo, br = REPOS[key]
    outdir = os.path.join(RAW, "%s_%s" % (owner, repo))
    with io.open(listfile, "r", encoding="utf-8") as f:
        paths = [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]
    ok = 0
    for rel in paths:
        dst = os.path.join(outdir, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.exists(dst) and os.path.getsize(dst) > 0:
            ok += 1
            continue
        urls = [
            "https://raw.githubusercontent.com/%s/%s/%s/%s" % (owner, repo, br, rel),
            "https://cdn.jsdelivr.net/gh/%s/%s@%s/%s" % (owner, repo, br, rel),
        ]
        data = None
        for u in urls:
            try:
                data = get(u)
                break
            except Exception as e:  # noqa: BLE001
                sys.stderr.write("  miss %s (%s)\n" % (u, e))
        if data is None:
            print("FAIL %s" % rel)
            continue
        with open(dst, "wb") as f:
            f.write(data)
        ok += 1
        print("  ok %7d  %s" % (len(data), rel))
    print("%s: %d/%d fetched -> %s" % (key, ok, len(paths), outdir))


if __name__ == "__main__":
    if sys.argv[1] == "tree":
        cmd_tree()
    elif sys.argv[1] == "files":
        cmd_files(sys.argv[2], sys.argv[3])
    else:
        raise SystemExit("usage: tree | files <key> <listfile>")
