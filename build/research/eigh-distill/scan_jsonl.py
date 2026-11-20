#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""流式扫描 refs/算子库_JSONL数据集（逐行 json.loads，绝不整文件读入）。
输出到 build/research/eigh-distill/scan_out.txt（UTF-8），供 read 工具查看。
"""
import io, json, os, sys, collections

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
DS = os.path.join(ROOT, "refs", "算子库_JSONL数据集", "算子库_JSONL")
OUT = os.path.join(ROOT, "build", "research", "eigh-distill", "scan_out.txt")

fout = io.open(OUT, "w", encoding="utf-8", newline="\n")


def w(*a):
    fout.write(" ".join(str(x) for x in a) + "\n")


# ---------- 1. index.jsonl ----------
w("=" * 70)
w("## 1. index.jsonl 结构")
w("=" * 70)
cats = collections.Counter()
season = collections.Counter()
ops = collections.Counter()
n_rec = 0
samples = {}
with io.open(os.path.join(DS, "index.jsonl"), encoding="utf-8", newline="") as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        d = json.loads(line)
        n_rec += 1
        cats[d.get("category", "")] += 1
        season[d.get("season", "")] += 1
        o = d.get("operator", "") or ""
        if o:
            ops[o] += 1
        c = d.get("category", "")
        if c not in samples:
            samples[c] = {k: (str(v)[:120]) for k, v in d.items()}
w("记录数 =", n_rec)
w("category 分布 =", dict(cats))
w("season 分布 =", dict(season))
w("operator 分布（前 40）= ", ops.most_common(40))
for k, v in samples.items():
    w("  sample[%s] = %s" % (k, v))
w("")

# ---------- 2. code_elec.jsonl：eigh ----------
w("=" * 70)
w("## 2. code_elec.jsonl 里的 eigh")
w("=" * 70)

def probe_file(path, keys, label, want_ops=("eigh",)):
    n_all = 0
    hits = []
    if not os.path.exists(path):
        w("!! 缺文件", path)
        return
    with io.open(path, encoding="utf-8", newline="") as f:
        for ln, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            n_all += 1
            if ln == 1:
                d = json.loads(line)
                w("[%s] 首条记录 keys = %s" % (label, list(d.keys())))
            low = line.lower()
            if any(k in low for k in keys):
                d = json.loads(line)
                hits.append((ln, d))
    w("[%s] 总记录 = %d，命中 = %d" % (label, n_all, len(hits)))
    return hits


hits_elec = probe_file(os.path.join(DS, "code_elec.jsonl"), ["eigh"], "elec")
if hits_elec:
    # 结构画像
    keyset = collections.Counter()
    for ln, d in hits_elec:
        for k in d.keys():
            keyset[k] += 1
    w("  命中记录的字段覆盖 =", dict(keyset))
    # 按 id 去重（同一提交可能多行）
    byid = collections.OrderedDict()
    for ln, d in hits_elec:
        key = d.get("id") or d.get("path") or ln
        byid.setdefault(key, []).append((ln, d))
    w("  去重后提交/文件数 =", len(byid))
    rows = []
    for key, lst in byid.items():
        ln, d = lst[0]
        body = d.get("code") or d.get("content") or d.get("text") or ""
        rows.append((len(body), key, ln, d, len(lst)))
    rows.sort(reverse=True)
    w("  按代码长度排序前 25：")
    for L, key, ln, d, cnt in rows[:25]:
        w("   - key=%s line=%d 行数=%s 字节=%s 记录数=%d path=%s" % (
            key, ln, d.get("lines"), d.get("bytes"), cnt, d.get("path")))
    # 详情：每个命中的 operator/team/摘要
    w("  ---- 命中明细（前 40）----")
    for L, key, ln, d, cnt in rows[:40]:
        w("   * key=%s team=%s operator=%s lines=%s" % (key, d.get("team"), d.get("operator"), d.get("lines")))
        for k, v in d.items():
            if k in ("code", "content", "text"):
                continue
            s = str(v).replace("\n", " ")
            w("       %s = %s" % (k, s[:300]))
fout.flush()

# ---------- 3. code_cann.jsonl：radius ----------
w("")
w("=" * 70)
w("## 3. code_cann.jsonl 里的 radius")
w("=" * 70)
hits_cann = probe_file(os.path.join(DS, "code_cann.jsonl"), ["radius"], "cann")
if hits_cann:
    keyset = collections.Counter()
    for ln, d in hits_cann:
        for k in d.keys():
            keyset[k] += 1
    w("  命中记录的字段覆盖 =", dict(keyset))
    byid = collections.OrderedDict()
    for ln, d in hits_cann:
        key = d.get("id") or d.get("path") or ln
        byid.setdefault(key, []).append((ln, d))
    rows = []
    for key, lst in byid.items():
        ln, d = lst[0]
        body = d.get("code") or d.get("content") or d.get("text") or ""
        rows.append((len(body), key, ln, d, len(lst)))
    rows.sort(reverse=True)
    w("  去重后 =", len(byid), "；按长度前 30：")
    for L, key, ln, d, cnt in rows[:30]:
        w("   - key=%s line=%d 行数=%s 字节=%s 记录数=%d path=%s team=%s operator=%s" % (
            key, ln, d.get("lines"), d.get("bytes"), cnt, d.get("path"), d.get("team"), d.get("operator")))
fout.flush()
fout.close()
print("OK ->", OUT)
