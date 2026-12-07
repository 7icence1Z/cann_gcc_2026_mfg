# -*- coding: utf-8 -*-
"""v735 的两个探针 + 台账追加 v734。

本地 29 例的 a.n ≤ 16385 < 32768 ⇒ v735 在套件里**只走 nc=80 那一支**。
⇒ 必须两个探针：
  v735x-probe-ncby-n ：armWorth=true                      ⇒ 覆盖 nc=80 支（n 全 ≤ 32768）
  v735y-probe-nc40   ：armWorth=true + 阈值改 0（强开 40）  ⇒ 覆盖 nc=40 支
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v735-qcells-ncby-n"
ARM_OLD = ("    bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f\n"
           "                     - (float)a.n * 128.0f / (float)a.m) > 0.0f;\n")
ARM_NEW = "    bool armWorth = true;   // [探针] 强制进臂，只证语义\n"
NC_OLD = "    const int nc = (a.n > 32768) ? 40 : 80;"
NC_NEW = "    const int nc = (a.n > 0) ? 40 : 80;   // [探针] 强开 40 格支"

for tag, subs in [("v735x-probe-ncby-n", [(ARM_OLD, ARM_NEW)]),
                  ("v735y-probe-nc40", [(ARM_OLD, ARM_NEW), (NC_OLD, NC_NEW)])]:
    DST = os.path.join("ops", "radius", tag)
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    os.makedirs(DST)
    for f in ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
              "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]:
        d = os.path.join(DST, f)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(os.path.join(SRC, f), d)
    p = os.path.join(DST, "op_kernel/radius.cpp")
    t = io.open(p, encoding="utf-8", newline="").read()
    for old, new in subs:
        assert t.count(old) == 1, tag + " 锚点"
        t = t.replace(old, new)
    io.open(p, "w", encoding="utf-8", newline="").write(t)
    r = io.open(p, "rb").read()
    assert b"\r\n" not in r
    print("%-22s md5=%s  字节=%d" % (tag, hashlib.md5(r).hexdigest().upper(), len(r)))

LOG = 'build/shotlog.tsv'
sid = '6b04c2fe85ad43bbe0ff152a'
txt = io.open(LOG, encoding='utf-8', errors='replace', newline='').read()
nl = '\r\n' if '\r\n' in txt else '\n'
assert sid not in txt
if not txt.endswith(nl):
    txt += nl
row = ('2026-11-24 06:49:33', 'v734-qcells-nc40', sid,
       '9.327 / 7.170 / 69.998 / 714.664 / 317.146 / 416.741 / 9.520 / 7.943',
       '**8/8 Pass**；唯一变量 = 格数 80→40（每核恰好 1 格 ⇒ 每核只扫 1 遍全点）。'
       '**c5 371.144→317.146（−14.6%）**、c4 655.416→714.664（+9.0%，候选翻倍）⇒ 一胜一负、正交互补；'
       'c2=7.170（中等窗口）⇒ 均分 32.14。判据 2 命中（c5 ∈[300,355]）⇒ 走「按 n 自适应」',
       'v733(06:19, nc80, c2 7.293, 31.74)')
txt += '\t'.join(row) + nl
io.open(LOG, 'w', encoding='utf-8', newline='').write(txt)
print('台账追加 v734')
