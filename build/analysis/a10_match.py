# -*- coding: utf-8 -*-
"""A10: 把 3 份提交 JSON 内嵌的源码与 ops/radius/v*/ 目录按内容 md5 对齐；
并对所有 precision/time 读数做网格统计。同时建"我自己的读数表"。"""
import json, os, glob, hashlib

ROOT = r"D:\cann_gcc_2026_mfg"
OUT = os.path.join(ROOT, "build", "analysis", "a10_match.txt")
buf = []
def P(*a): buf.append(" ".join(str(x) for x in a))

def md5(s):
    if isinstance(s, str):
        s = s.encode("utf-8")
    return hashlib.md5(s).hexdigest()

# 变体目录的 4 个文件 md5（LF 归一，因为上传脚本强制 LF）
def norm(s):
    return s.replace("\r\n", "\n") if isinstance(s, str) else s

vmap = {}   # (kernel_md5) -> [vd]
vmap_full = {}
for vd in sorted(glob.glob(os.path.join(ROOT, "ops", "radius", "v*"))):
    if not os.path.isdir(vd):
        continue
    name = os.path.basename(vd)
    try:
        k = norm(open(os.path.join(vd, "op_kernel", "radius.cpp"), encoding="utf-8").read())
        h = norm(open(os.path.join(vd, "op_host", "radius.cpp"), encoding="utf-8").read())
        t = norm(open(os.path.join(vd, "op_kernel", "radius_tiling.h"), encoding="utf-8").read())
        tk = norm(open(os.path.join(vd, "op_kernel", "tiling_key_radius.h"), encoding="utf-8").read())
    except FileNotFoundError:
        continue
    key = (md5(k), md5(h), md5(t), md5(tk))
    vmap_full.setdefault(key, []).append(name)
    vmap.setdefault(md5(k), []).append(name)

P(f"变体目录数: {len(glob.glob(os.path.join(ROOT,'ops','radius','v*')))}，可解析 {sum(len(x) for x in vmap_full.values())} 个")
P(f"按 4 文件全同分组：{len(vmap_full)} 组")
dups = {k: v for k, v in vmap_full.items() if len(v) > 1}
if dups:
    P("!! 存在 4 文件逐位相同的变体组：")
    for k, v in dups.items():
        P("   ", v)
else:
    P("（无 4 文件全同的变体目录）")
P("")

P("=" * 108)
P("① 3 份提交 JSON 内嵌源码 → 匹配哪个变体目录")
P("=" * 108)
import re
for fn in sorted(glob.glob(os.path.join(ROOT, "build", "api", "p_api_submissions_*.json"))):
    if not re.match(r"^p_api_submissions_[0-9a-f]{24}\.json$", os.path.basename(fn)):
        continue
    try:
        d = json.load(open(fn, encoding="utf-8"))
    except Exception:
        continue
    if "kernel_cpp" not in d:
        continue
    k = norm(d.get("kernel_cpp") or "")
    h = norm(d.get("host_cpp") or "")
    t = norm(d.get("tiling_h") or "")
    tk = norm(d.get("tiling_key_cpp") or "")
    key = (md5(k), md5(h), md5(t), md5(tk))
    hit = vmap_full.get(key)
    hit_k = vmap.get(md5(k))
    P(f"{os.path.basename(fn)}  ID={d.get('ID')} create={d.get('create_time')} status={d.get('status')}")
    P(f"   kernel_cpp {len(k)}B md5={md5(k)}  -> 变体 {hit or hit_k or '未匹配'}")
    P(f"   host_cpp   {len(h)}B md5={md5(h)}")
    P(f"   tiling_h   {len(t)}B md5={md5(t)}")
    P(f"   total_testcase_count={d.get('total_testcase_count')} judge_revision={d.get('judge_revision')} "
      f"theory_score={d.get('theory_score')}")
    fl = d.get("files")
    P(f"   files={json.dumps(fl, ensure_ascii=False)[:300]}")
    P("")

P("=" * 108)
P("② 变体目录清单（kernel.cpp 大小 / md5）")
P("=" * 108)
for vd in sorted(glob.glob(os.path.join(ROOT, "ops", "radius", "v*"))):
    if not os.path.isdir(vd):
        continue
    p = os.path.join(vd, "op_kernel", "radius.cpp")
    if not os.path.exists(p):
        continue
    s = norm(open(p, encoding="utf-8").read())
    P(f"  {os.path.basename(vd):18s} {len(s):6d}B  {md5(s)}")

open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(buf) + "\n")
print("wrote", OUT)
