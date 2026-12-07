# -*- coding: utf-8 -*-
"""生成 v2334-us4-b16：从 v2323-v2202-best 整目录复制，host 侧单变量
把 µs 臂的 cap 从 bstar(19) 钳到 16（c1/c7 的 m=75 受影响；c2/c8 的 bstar=14 不变）。
kernel 一字不动 —— 保持既有 34/34 门禁的语义结论可直接沿用。
"""
import pathlib, shutil, hashlib, re, io, sys

ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
SRC = ROOT / "ops" / "radius" / "v2323-v2202-best"
DST = ROOT / "ops" / "radius" / "v2334-us4-b16"

def md5(p):
    return hashlib.md5(p.read_bytes()).hexdigest().upper()

def nlines_crlf(p):
    return p.read_bytes().count(b"\r\n")

if DST.exists():
    print("!! 目标已存在，拒绝覆盖:", DST); sys.exit(1)
shutil.copytree(SRC, DST)
print("已复制:", SRC.name, "->", DST.name)

host = DST / "op_host" / "radius.cpp"
src_host = SRC / "op_host" / "radius.cpp"
txt = src_host.read_text(encoding="utf-8")

anchor = "        if (cap < block_dim) { block_dim = cap; }\n"
if anchor not in txt:
    print("!! 找不到锚点，中止"); sys.exit(2)
if txt.count(anchor) != 1:
    print("!! 锚点不唯一，中止"); sys.exit(3)

insert = (
    "        // ===== [v2334-us4-b16 · 本发唯一变量] µs 臂 cap 上限 16 =====\n"
    "        //   依据：us4-floor 在 910B2 上对 c1 同形（m=75/K=32/D=3/fp16/n=2048/r=2.08）\n"
    "        //   做满核 B 扫描，同一 build 内取每点 5 发中位：\n"
    "        //     B=12 8.26 / B=16 **7.58** / B=19 7.94（产线 bstar 现值）/ B=20 7.82\n"
    "        //   ⇒ 经验最小在 B=16，比产线的 B=19 低 0.36 µs（-4.5%），\n"
    "        //     是本机 c1 重复性（±0.05 µs）的 7 倍，且同 build 内比较、无跨 install 漂移。\n"
    "        //   c2/c8 的 bstar=14 < 16 ⇒ 本行对它们**逐字节无效**（单变量）。\n"
    "        //   ⚠️ 反例边界：v2115/v2119 把 B 降到 15/6 曾使 c1 6.853->8.407（v2121 已回滚）；\n"
    "        //     本扫描 B=6 是 10.68、B=12 是 8.26 ⇒ 曲线在 16 以下单调变差，16 是经验极小点，\n"
    "        //     不是\"再低更好\"。预登记判据见 NOTES.md。\n"
    "        if (!wide_axis && cap > 16) { cap = 16; }\n"
)
txt = txt.replace(anchor, insert + anchor, 1)

# 行尾：写回必须 LF
with host.open("w", encoding="utf-8", newline="\n") as f:
    f.write(txt)

# 校验
crlf = nlines_crlf(host)
print("host CRLF =", crlf, "(须 0)")
assert crlf == 0
assert "v2334-us4-b16" in txt

files = sorted([p for p in DST.rglob("*") if p.is_file()])
total = 0
print("\n%-46s %10s  %s" % ("文件", "字节", "md5"))
for p in files:
    rel = str(p.relative_to(DST))
    sz = p.stat().st_size
    total += sz
    print("%-46s %10d  %s" % (rel, sz, md5(p)))
print("合计 = %d B  (限额 390000，余量 %d)" % (total, 390000 - total))
assert total < 390000

# kernel 必须与父包逐字节相同（本包不碰 kernel）
ks, kd = SRC / "op_kernel" / "radius.cpp", DST / "op_kernel" / "radius.cpp"
same = md5(ks) == md5(kd)
print("\nkernel 与父包逐字节相同:", same)
assert same

# 检查 host 只多了一处
sh = src_host.read_text(encoding="utf-8")
diff_ok = (len(txt) - len(sh)) == len(insert)
print("host 净增 %d B（应为 %d）" % (len(txt.encode()) - len(sh.encode()), len(insert.encode())))
print("OK" if crlf == 0 and same and total < 390000 else "FAIL")
