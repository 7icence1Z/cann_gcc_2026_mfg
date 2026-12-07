# -*- coding: utf-8 -*-
"""v734x 探针（armWorth = true）+ 台账追加 v733。"""
import io, os, shutil, hashlib

SRC, DST = r"ops\radius\v734-qcells-nc40", r"ops\radius\v734x-probe-nc40"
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
old = ("    bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f\n"
       "                     - (float)a.n * 128.0f / (float)a.m) > 0.0f;\n")
new = "    bool armWorth = true;   // [v734x 探针] 强制进臂，只证语义\n"
assert t.count(old) == 1
io.open(p, "w", encoding="utf-8", newline="").write(t.replace(old, new))
r = io.open(p, "rb").read()
assert b"\r\n" not in r
print("v734x md5 =", hashlib.md5(r).hexdigest().upper(), " 字节 =", len(r))

LOG = 'build/shotlog.tsv'
sid = '6b04bbf685ad43bbe0f4927e'
txt = io.open(LOG, encoding='utf-8', errors='replace', newline='').read()
nl = '\r\n' if '\r\n' in txt else '\n'
assert sid not in txt
if not txt.endswith(nl):
    txt += nl
row = ('2026-11-24 06:19:33', 'v733-qcells-win-all', sid,
       '9.170 / 7.293 / 70.264 / 655.416 / 371.144 / 415.155 / 9.623 / 8.213',
       '**8/8 Pass**；唯一变量 = 查询窗口 8192→65536（每格点扫描 240→80 遍）。'
       '**c4 757.915→655.416（−13.5%）、c5 371.144（不动，符合预测「c5 只有 1 轮」）**；'
       'c2=7.293 是无窗口 ⇒ 均分 31.74 是坏窗口读数（换 v732 那发窗口约 34.0）。判据 2 命中：保留',
       '同窗对照 v732(05:49，c2 6.910，33.01)')
txt += '\t'.join(row) + nl
io.open(LOG, 'w', encoding='utf-8', newline='').write(txt)
print('台账追加 v733')
